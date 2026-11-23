/* Adapter hỏi đáp công khai cho workspace Khách (UI-003b1).

Một điểm gọi Chat/RAG có trích dẫn qua SSE sẵn có, dùng lại streamChat (mà streamChat
đi qua apiFetch) — không có fetch/parser SSE thứ hai, không React, không storage lịch sử,
không side effect lúc import: mọi thứ nằm trong runCustomerChat.

Khách công khai không mang phiên đăng nhập sản xuất: gửi kèm X-Client-Id, credentials
'omit', tuyệt đối không thêm Authorization. Máy chủ ngủ/5xx/quá chậm trước khi có chữ thì
đường lui trung thực là phát lại bản ghi /demo/<id>.json của đúng câu mẫu đã hỏi; ngoài
câu mẫu, hoặc khi bị từ chối/hạn mức/hủy, chỉ trả lỗi tiếng Việt để người dùng thử lại.

Vai Khách: chỉ câu trả lời, bước, trích dẫn, khung thời gian. Các event khác (record,
facts, calc, reading, risk, hints, verifier…) nằm ngoài lát này nên bị bỏ qua.
*/

import { API_BASE } from "@/lib/api";
import type { Citation, TimeFrame } from "@/lib/chat/types";
import { ChatStreamError, streamChat } from "@/lib/sse";

/** Chờ tối đa ngần này tới token nội dung đầu tiên trước khi coi là máy chủ không trả lời. */
export const FIRST_TOKEN_TIMEOUT_MS = 8000;

/** Câu trả lời đang dựng, báo dần cho UI qua onSnapshot. */
export type CustomerChatSnapshot = {
  answer: string;
  step: string | null;
  citations: Citation[];
  timeframe: TimeFrame | null;
};

/** Một lượt đã có trong phiên (cùng dạng backend nhận ở `history`). */
export type CustomerChatTurn = { role: "user" | "assistant"; content: string };

/** Ngữ cảnh phiên: lịch sử hiển thị và thread ID của lượt trước (nếu đã có). */
export type CustomerChatContext = {
  history?: CustomerChatTurn[];
  threadId?: string | null;
};

/* Chỉ kết quả `live` mang thread ID dùng cho lượt tiếp theo; bản ghi và lỗi thì không. */
export type CustomerChatResult =
  | { status: "live"; threadId: string | null; snapshot: CustomerChatSnapshot }
  | { status: "recording"; caseId: string; snapshot: CustomerChatSnapshot }
  | { status: "error"; message: string; retryable: boolean; snapshot: CustomerChatSnapshot }
  | { status: "cancelled" };

export type RunCustomerChatOptions = CustomerChatContext & {
  question: string;
  signal?: AbortSignal;
  onSnapshot?: (snapshot: CustomerChatSnapshot) => void;
  /** Rút ngắn ngưỡng chờ token đầu tiên; chỉ dùng cho test. */
  firstTokenTimeoutMs?: number;
};

/* Thông báo tiếng Việt, không bao giờ chứa nguyên văn lỗi nội bộ của máy chủ. */
const MESSAGES = {
  empty: "Bạn hãy nhập câu hỏi trước khi gửi.",
  server: "Máy chủ chưa sẵn sàng trả lời. Bạn thử lại, hoặc chọn một câu hỏi mẫu để xem câu trả lời đã ghi sẵn.",
  timeout: "Máy chủ phản hồi quá lâu. Bạn thử lại, hoặc chọn một câu hỏi mẫu để xem câu trả lời đã ghi sẵn.",
  noContent: "Máy chủ không trả về nội dung. Bạn thử lại, hoặc chọn một câu hỏi mẫu để xem câu trả lời đã ghi sẵn.",
  partial: "Câu trả lời bị ngắt giữa chừng. Bạn thử lại để nhận câu trả lời đầy đủ.",
  denied: "Máy chủ từ chối yêu cầu này. Bạn thử lại sau, hoặc chọn một câu hỏi mẫu.",
  quota: "Bạn đã dùng hết lượt hỏi hôm nay. Bạn quay lại sau, hoặc chọn một câu hỏi mẫu.",
  recording: "Bản ghi câu trả lời mẫu chưa sẵn sàng. Bạn thử lại sau.",
} as const;

/** Máy chủ báo chưa có nhà cung cấp LLM: giống cách /demo nhận ra, nhưng chưa tính là nội dung. */
const NO_LLM = /Chưa cấu hình nhà cung cấp LLM|Mọi nhà cung cấp đều lỗi/;

type DemoSample = { id: string; question: string };
type RecordedEvent = { event: string; data: any };

function emptySnapshot(): CustomerChatSnapshot {
  return { answer: "", step: null, citations: [], timeframe: null };
}

/** Câu mẫu khớp chính xác (sau trim) với lib/demo/cases.json — điều kiện duy nhất để phát lại. */
async function matchSample(question: string): Promise<DemoSample | null> {
  try {
    const { default: cases } = await import("@/lib/demo/cases.json");
    const key = question.trim();
    return (cases as DemoSample[]).find((c) => c.question.trim() === key) ?? null;
  } catch {
    return null;  // danh sách câu mẫu hỏng: coi như ngoài danh sách, không phát lại
  }
}

/** Bản ghi là tệp tĩnh trong /public nên không đi qua API_BASE của backend. */
async function loadRecording(caseId: string): Promise<RecordedEvent[] | null> {
  try {
    const res = await fetch(`/demo/${caseId}.json`, { credentials: "omit" });
    if (!res.ok) return null;
    const data = await res.json();
    return Array.isArray(data?.events) ? (data.events as RecordedEvent[]) : null;
  } catch {
    return null;
  }
}

function hasContent(events: RecordedEvent[]): boolean {
  return events.some(
    (e) => e.event === "token" && typeof e.data?.text === "string" && e.data.text.trim() !== "",
  );
}

/** Gửi một câu hỏi của khách công khai; trả kết quả đã phân loại cho UI. */
export async function runCustomerChat(opts: RunCustomerChatOptions): Promise<CustomerChatResult> {
  const question = opts.question.trim();
  const timeoutMs = opts.firstTokenTimeoutMs ?? FIRST_TOKEN_TIMEOUT_MS;

  let snapshot = emptySnapshot();
  let threadId: string | null = opts.threadId ?? null;
  let gotContent = false;
  let noLlm = false;
  let streamError = false;
  let cancelled = false;
  let timedOut = false;
  let quiet = false;  // true khi đã ngừng đẩy snapshot (xong, hoặc đã hủy)

  const emit = () => {
    if (quiet || cancelled) return;
    opts.onSnapshot?.({ ...snapshot, citations: [...snapshot.citations] });
  };

  /* Gộp một event SSE vào snapshot. Event ngoài vai trò Khách thì bỏ qua. */
  const consume = (event: string, data: any) => {
    if (event === "start") {
      if (typeof data?.thread_id === "string" && data.thread_id) threadId = data.thread_id;
    } else if (event === "step") {
      if (typeof data?.label === "string") snapshot = { ...snapshot, step: data.label };
    } else if (event === "token") {
      const text = typeof data?.text === "string" ? data.text : "";
      if (!text) return;
      // chưa có LLM: chưa tính là nội dung, để còn đường lui bản ghi
      if (!gotContent && NO_LLM.test(text)) {
        noLlm = true;
        return;
      }
      gotContent = true;
      snapshot = { ...snapshot, answer: snapshot.answer + text };
    } else if (event === "citation") {
      snapshot = { ...snapshot, citations: [...snapshot.citations, data as Citation] };
    } else if (event === "timeframe") {
      snapshot = { ...snapshot, timeframe: data as TimeFrame };
    } else if (event === "done") {
      snapshot = { ...snapshot, step: null };
    } else if (event === "error") {
      // không hiện nguyên văn lỗi nội bộ; chỉ ghi nhận để chọn nhánh lỗi
      streamError = true;
      return;
    }
    emit();
  };

  /* Phát lại bản ghi: bỏ snapshot dở của lần gọi thật, đánh dấu recording từ đầu.
     Bản ghi thiếu/hỏng thì trả null để bên gọi trả lỗi, không treo. */
  async function replay(caseId: string): Promise<CustomerChatResult | null> {
    const events = await loadRecording(caseId);
    if (!events || !hasContent(events)) return null;
    snapshot = emptySnapshot();
    gotContent = false;
    streamError = false;
    quiet = false;
    emit();  // UI thấy ngay câu trả lời trống của bản ghi, không còn dở dang của lần thật
    for (const ev of events) consume(ev.event, ev.data);
    quiet = true;
    return { status: "recording", caseId, snapshot };
  }

  if (!question) return { status: "error", message: MESSAGES.empty, retryable: false, snapshot };
  if (opts.signal?.aborted) return { status: "cancelled" };

  const sample = await matchSample(question);
  if (opts.signal?.aborted) return { status: "cancelled" };

  // persona không gửi; use_uploads luôn false; mode 'law'; cờ demo giữ nguyên cơ chế backend
  const body: Record<string, unknown> = {
    message: question,
    thread_id: opts.threadId ?? null,
    history: opts.history ?? [],
    mode: "law",
    use_uploads: false,
  };
  if (sample) body.demo = true;

  const ctrl = new AbortController();
  let timer: ReturnType<typeof setTimeout> | null = null;
  let rejectRace: ((reason: unknown) => void) | null = null;

  const race = new Promise<never>((_, reject) => {
    rejectRace = reject;
    timer = setTimeout(() => {
      timedOut = true;
      ctrl.abort();  // đóng luồng thật để không đọc tiếp
      reject(new Error("first-token-timeout"));
    }, timeoutMs);
  });

  const onAbort = () => {
    cancelled = true;
    quiet = true;  // hủy thì không đẩy snapshot nữa
    ctrl.abort();
    rejectRace?.(new Error("cancelled"));
  };
  opts.signal?.addEventListener("abort", onAbort, { once: true });

  const stream = streamChat(API_BASE, body, (event, data) => {
    consume(event, data);
    if (gotContent && timer) {
      clearTimeout(timer);  // đã có chữ: hết hạn chờ token đầu
      timer = null;
    }
    if (noLlm) {
      ctrl.abort();
      throw new ChatStreamError("no-llm", 0);
    }
  }, ctrl.signal, { anonymous: true });
  stream.catch(() => { /* nhánh thua của race không được thành unhandled rejection */ });

  let failure: unknown = null;
  try {
    await Promise.race([stream, race]);
  } catch (e) {
    failure = e;
  } finally {
    if (timer) clearTimeout(timer);
    timer = null;
    opts.signal?.removeEventListener("abort", onAbort);
    quiet = true;
  }

  if (cancelled) return { status: "cancelled" };

  const status = failure instanceof ChatStreamError ? failure.status : 0;
  // từ chối / hạn mức: không bao giờ phát lại bản ghi
  if (status === 401 || status === 403) {
    return { status: "error", message: MESSAGES.denied, retryable: true, snapshot };
  }
  if (status === 429) {
    return { status: "error", message: MESSAGES.quota, retryable: true, snapshot };
  }
  if (failure || streamError) {
    // đã có chữ: giữ phần đã nhận, không trộn bản ghi vào
    if (gotContent) {
      return { status: "error", message: MESSAGES.partial, retryable: true, snapshot };
    }
    // offline / 5xx / quá chậm / no-LLM trước khi có chữ: chỉ phát lại câu mẫu khớp chính xác
    if (sample) {
      const replayed = await replay(sample.id);
      if (replayed) return replayed;
      return { status: "error", message: MESSAGES.recording, retryable: true, snapshot };
    }
    return {
      status: "error",
      message: timedOut ? MESSAGES.timeout : MESSAGES.server,
      retryable: true,
      snapshot,
    };
  }
  if (!gotContent) {
    return { status: "error", message: MESSAGES.noContent, retryable: true, snapshot };
  }
  return { status: "live", threadId, snapshot };
}
