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

/** Sau khi đóng luồng thật, chờ thêm ngần này để luồng kịp báo lỗi mang mã HTTP. */
const ABORT_GRACE_MS = 250;

/** Câu trả lời đang dựng, báo dần cho UI qua onSnapshot. */
export type CustomerChatSnapshot = {
  /* Nguồn của nội dung: 'live' từ máy chủ, 'recording' từ bản ghi câu mẫu. */
  source: "live" | "recording";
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
  return { source: "live", answer: "", step: null, citations: [], timeframe: null };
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

/** Chỉ giữ event đúng dạng {event: string, data}; phần tử hỏng/xuống dòng lạc bị loại. */
function normalizeEvents(raw: unknown): RecordedEvent[] | null {
  if (!Array.isArray(raw)) return null;
  return raw.filter(
    (e): e is RecordedEvent =>
      !!e && typeof e === "object" && typeof (e as RecordedEvent).event === "string",
  );
}

/** Bản ghi là tệp tĩnh trong /public nên không đi qua API_BASE của backend.
    Tải có signal + hạn chờ: hủy giữa chừng hay tệp treo đều trả null, không treo bên gọi. */
async function loadRecording(
  caseId: string,
  signal?: AbortSignal,
  timeoutMs = FIRST_TOKEN_TIMEOUT_MS,
): Promise<RecordedEvent[] | null> {
  if (signal?.aborted) return null;
  const ctrl = new AbortController();
  const onAbort = () => ctrl.abort();
  signal?.addEventListener("abort", onAbort, { once: true });
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`/demo/${caseId}.json`, { credentials: "omit", signal: ctrl.signal });
    if (!res.ok) return null;
    return normalizeEvents((await res.json())?.events);
  } catch {
    return null;  // thiếu/hỏng/bị hủy/quá hạn: bên gọi trả lỗi tiếng Việt, không treo
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

/** Bản ghi chỉ dùng được khi có token nội dung (không trắng, không phải thông báo no-LLM)
    trước `done`, và không có `error` trước `done` — cùng điều kiện thành công với luồng live.
    Bản ghi có token rồi lỗi, hoặc thiếu `done`, đều là bản ghi hỏng: bên gọi trả lỗi. */
function isReplayable(events: RecordedEvent[]): boolean {
  let content = false;
  let done = false;
  for (const e of events) {
    if (e.event === "error" && !done) return false;  // error trước done: bản ghi hỏng
    if (e.event === "token" && !done) {
      const text = typeof e.data?.text === "string" ? e.data.text : "";
      if (text.trim() !== "" && !NO_LLM.test(text)) content = true;
    } else if (e.event === "done") {
      done = true;
    }
  }
  return content && done;  // content chỉ tính trước done: done phải tới sau nội dung
}

/** Gửi một câu hỏi của khách công khai; trả kết quả đã phân loại cho UI. */
export async function runCustomerChat(opts: RunCustomerChatOptions): Promise<CustomerChatResult> {
  const question = opts.question.trim();
  const timeoutMs = opts.firstTokenTimeoutMs ?? FIRST_TOKEN_TIMEOUT_MS;

  let snapshot = emptySnapshot();
  let threadId: string | null = opts.threadId ?? null;
  let gotContent = false;
  let sawDone = false;
  let noLlm = false;
  let streamError = false;
  let cancelled = false;
  let timedOut = false;
  let quiet = false;  // true khi không đẩy snapshot nữa (đang chờ xử lý, đã hủy, đã xong)
  let acceptLive = true;  // false khi đã bỏ lần gọi thật: không nhận event muộn nữa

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
      // token chỉ có khoảng trắng không phải nội dung: giữ để nối đúng định dạng nhưng
      // không tắt hạn chờ token đầu và không chặn đường lui bản ghi
      if (text.trim() !== "") gotContent = true;
      snapshot = { ...snapshot, answer: snapshot.answer + text };
    } else if (event === "citation") {
      if (data && typeof data === "object") {
        snapshot = { ...snapshot, citations: [...snapshot.citations, data as Citation] };
      }
    } else if (event === "timeframe") {
      if (data && typeof data === "object") snapshot = { ...snapshot, timeframe: data as TimeFrame };
    } else if (event === "done") {
      sawDone = true;
      snapshot = { ...snapshot, step: null };
    } else if (event === "error") {
      // không hiện nguyên văn lỗi nội bộ; chỉ ghi nhận để chọn nhánh lỗi.
      // error sau done không phá kết quả đã hoàn tất.
      if (!sawDone) streamError = true;
      return;
    }
    emit();
  };

  /* Phát lại bản ghi: bỏ snapshot dở của lần gọi thật, đánh dấu recording ngay snapshot đầu.
     Bản ghi thiếu/hỏng thì trả null để bên gọi trả lỗi, không treo. */
  async function replay(caseId: string): Promise<CustomerChatResult | null> {
    acceptLive = false;  // event muộn của lần gọi thật không được trộn vào bản ghi
    const events = await loadRecording(caseId, opts.signal, timeoutMs);
    if (cancelled || opts.signal?.aborted) return { status: "cancelled" };
    if (!events || !isReplayable(events)) return null;
    snapshot = { ...emptySnapshot(), source: "recording" };
    gotContent = false;
    sawDone = false;
    streamError = false;
    quiet = false;
    emit();  // snapshot đầu của bản ghi đã mang dấu recording, không còn dở dang của lần thật
    for (const ev of events) {
      if (cancelled || opts.signal?.aborted) return { status: "cancelled" };
      consume(ev.event, ev.data);
    }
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
  let graceTimer: ReturnType<typeof setTimeout> | null = null;

  /* Hết hạn chờ token đầu: đóng luồng thật. Luồng không tự đóng trong một nhịp ngắn
     (máy chủ treo hẳn) thì coi như mất phản hồi — nhưng luồng nào kịp báo lỗi mang mã
     HTTP thì mã đó vẫn được giữ, nên 401/403/429 không bị biến thành "quá lâu". */
  const timeout = new Promise<"timeout">((resolve) => {
    timer = setTimeout(() => {
      timedOut = true;
      ctrl.abort();
      graceTimer = setTimeout(() => resolve("timeout"), ABORT_GRACE_MS);
    }, timeoutMs);
  });

  let settleAborted: (() => void) | null = null;
  const aborted = new Promise<"aborted">((resolve) => { settleAborted = () => resolve("aborted"); });

  const onAbort = () => {
    cancelled = true;
    quiet = true;  // hủy thì không đẩy snapshot nữa
    acceptLive = false;
    ctrl.abort();
    settleAborted?.();  // trả cancelled ngay, không chờ hết hạn chờ token đầu
  };
  opts.signal?.addEventListener("abort", onAbort, { once: true });

  const stream = streamChat(API_BASE, body, (event, data) => {
    if (!acceptLive) return;  // hủy trước / đã chuyển sang bản ghi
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
    try {
      await Promise.race([stream, timeout, aborted]);
    } catch (e) {
      failure = e;
    } finally {
      if (timer) clearTimeout(timer);
      timer = null;
      quiet = true;  // chỉ bản ghi (nếu có) mới đẩy snapshot tiếp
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

    // luồng đóng mà chưa có `done`: đã có chữ thì đó là câu trả lời bị cắt, không phải kết quả
    if (failure || streamError || timedOut || (gotContent && !sawDone)) {
      // đã có chữ: giữ phần đã nhận, không trộn bản ghi vào
      if (gotContent) {
        return { status: "error", message: MESSAGES.partial, retryable: true, snapshot };
      }
      // Chỉ lỗi đủ điều kiện mới phát lại: không có phản hồi HTTP (offline), 5xx, quá chậm,
      // no-LLM. 4xx khác (400/422…) và event error của máy chủ thì không.
      const replayable = !streamError && (status === 0 || status >= 500);
      if (replayable && sample) {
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
  } finally {
    if (timer) clearTimeout(timer);
    if (graceTimer) clearTimeout(graceTimer);
    opts.signal?.removeEventListener("abort", onAbort);
  }
}
