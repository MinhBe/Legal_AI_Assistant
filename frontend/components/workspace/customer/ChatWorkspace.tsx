"use client";

/* Workspace Khách — Chat và Tra cứu pháp luật (V5.5, UI-003b2).
   - Cùng một instance cho hai mục `chat` và `research`: chung bản nháp (do cha giữ,
     sống qua lần đổi mục/vai trong phiên) và chung hội thoại/pipeline luật.
   - Không lưu tin nhắn vào localStorage; không mang phiên đăng nhập (adapter dùng
     X-Client-Id, credentials omit).
   - Gửi có chủ đích bằng CTA hoặc Enter; Shift+Enter xuống dòng; IME đang soạn thì
     không gửi. Không gửi rỗng/trùng khi đang chờ.
   - Gọi `runCustomerChat`, hiện "Đang chờ máy chủ" trước nội dung đầu, cập nhật câu
     trả lời + trích dẫn (CitationList) + khung thời gian (TimeFrameBox) từ dữ liệu server.
   - Bản ghi có nhãn "Bản ghi sẵn"; lỗi có "Thử lại" và lối điền câu mẫu.
   - Chỉ lượt live thành công vào history/thread của lượt thật kế tiếp; thử lại thay thế
     đúng tin nhắn lỗi, không nhân đôi lượt.
   - Rời màn chat/tra cứu (unmount) hoặc reset thì hủy request; chat ↔ tra cứu thì không.
   - Không hiển thị record ID thô hay link review. */

import { useCallback, useEffect, useRef, useState } from "react";

import { CitationList, TimeFrameBox } from "@/components/chat/AnswerParts";
import ComposerAttachments, {
  ATTACHMENTS_NOT_INTEGRATED,
  ATTACHMENTS_REMOVE_HINT,
  hasFilePayload,
  useComposerAttachments,
} from "@/components/workspace/customer/ComposerAttachments";
import {
  runCustomerChat,
  type CustomerChatSnapshot,
  type CustomerChatTurn,
} from "@/lib/data/customerChat";
import demoCases from "@/lib/demo/cases.json";
import { draftAfterFill, useCustomerMic } from "@/lib/data/useCustomerMic";

export interface ChatWorkspaceProps {
  mode: "chat" | "research";
  /** Bản nháp do trang giữ để còn nguyên khi đổi mục/vai rồi quay lại. */
  draft: string;
  onDraftChange: (next: string) => void;
}

type DemoCase = { id: string; title: string; question: string };

const DEMO_CASES = demoCases as DemoCase[];

const HELP_TEXT =
  "Nhấn Enter để gửi, Shift+Enter để xuống dòng. Đây là demo gọi máy chủ thật — đừng nhập dữ liệu cá nhân.";
/* Nói rõ khi bật micro: âm thanh đi tới máy chủ và không nên nói thông tin cá nhân. */
const MIC_PRIVACY_TEXT =
  " Âm thanh được gửi tới máy chủ LawVN để chép lời; đừng nói thông tin cá nhân.";
const WAITING_TEXT = "Đang chờ máy chủ";
/* Tệp chỉ nằm cục bộ: adapter chưa gửi tệp, nên chặn lượt thay vì gửi câu hỏi như đã đọc tệp. */
const ATTACHMENTS_SEND_BLOCKED = `${ATTACHMENTS_NOT_INTEGRATED} ${ATTACHMENTS_REMOVE_HINT}`;
const ATTACHMENTS_SEND_STOPPED = "Đã chặn gửi vì còn tệp đính kèm.";

/* Icon hình học đơn giản: nhận danh sách `path` để giữ markup nhẹ như HTML chuẩn. */
const ICONS = {
  chat: ["M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l2-3.5A7.5 7.5 0 1 1 20 11.5Z", "M8 11h8"],
  file: [
    "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z",
    "M14 2v6h6M8 12h8M8 16h8",
  ],
  scale: ["M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z"],
  pen: ["m15 5 4 4M4 20l4.4-.8L20 7.6 16.4 4 4.8 15.6 4 20Z"],
  search: ["M4 11a7 7 0 1 0 14 0 7 7 0 0 0-14 0", "m16 16 5 5"],
  calc: [
    "M5 2h14a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Z",
    "M8 6h8M8 11h2M14 11h2M8 15h2M14 15h2M8 19h2M14 19h2",
  ],
  scaleLarge: ["M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z"],
  chevLeft: ["m15 18-6-6 6-6"],
  chevRight: ["m9 18 6-6-6-6"],
  paperclip: [
    "m20 11.5-8.5 8.5a5 5 0 0 1-7-7l9-9a3.4 3.4 0 1 1 4.8 4.8L9 18a1.7 1.7 0 0 1-2.4-2.4l8.5-8.5",
  ],
  ellipsis: ["M5 12h.01M12 12h.01M19 12h.01"],
  mic: [
    "M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z",
    "M5 11a7 7 0 0 0 14 0",
    "M12 18v4M8 22h8",
  ],
  arrowUp: ["M12 20V4m-7 7 7-7 7 7"],
  refresh: ["M20 7v5h-5M4 17v-5h5M5 10a8 8 0 0 1 14-3l1 5M4 12l1 5a8 8 0 0 0 14-3"],
} as const;

/* Sáu gợi ý đúng thứ tự/microcopy V5.5 (bản vi). */
const SUGGESTIONS = [
  { text: "Thời gian thử việc tối đa là bao lâu?", icon: ICONS.chat },
  { text: "Kiểm tra hợp đồng lao động", icon: ICONS.file },
  { text: "Quyền lợi khi nghỉ việc", icon: ICONS.scale },
  { text: "Soạn đơn xin nghỉ việc", icon: ICONS.pen },
  { text: "Tìm quy định đang có hiệu lực", icon: ICONS.search },
  { text: "Tính số ngày giữa hai mốc", icon: ICONS.calc },
];

function Icon({ paths, size = 20 }: { paths: readonly string[]; size?: number }) {
  return (
    <svg
      className="v55-icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.85"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths.map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}

type AssistantStatus = "waiting" | "streaming" | "live" | "recording" | "error";

type FeedMessage =
  | { kind: "user"; id: number; text: string }
  | {
      kind: "assistant";
      id: number;
      question: string;
      status: AssistantStatus;
      snapshot: CustomerChatSnapshot;
      errorMessage?: string;
      retryable?: boolean;
    };

/* Giá trị hiển thị trong ô nhập: bản nháp thật + chữ tạm (nếu đang nghe). */
function withPartial(draft: string, partial: string): string {
  if (!partial) return draft;
  return draft && !/\s$/.test(draft) ? `${draft} ${partial}` : `${draft}${partial}`;
}

function emptySnapshot(): CustomerChatSnapshot {
  return { source: "live", answer: "", step: null, citations: [], timeframe: null };
}

export default function ChatWorkspace({ mode, draft, onDraftChange }: ChatWorkspaceProps) {
  const [messages, setMessages] = useState<FeedMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  /* Lịch sử/thread chỉ đẩy vào lượt thật kế tiếp; giữ trong ref vì không render. */
  const historyRef = useRef<CustomerChatTurn[]>([]);
  const threadRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);
  const idRef = useRef(0);

  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const viewRef = useRef<HTMLDivElement | null>(null);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const pausedRef = useRef(false);
  /* Con trỏ/focus còn trong carousel thì hết hạn giờ cũng không được bật lại cuộn. */
  const hoveringRef = useRef(false);
  const focusWithinRef = useRef(false);
  const composingRef = useRef(false);
  const resumeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const nextId = () => {
    idRef.current += 1;
    return idRef.current;
  };

  /* Mic đi qua tuyến ASR có sẵn (LiveMic) — không mount wizard VoiceIntake.
     /ui-preview chạy chế độ preview: không đọc token, không giữ bản ghi audio.
     `partial` chỉ để hiện tạm trong ô nhập; bản nháp thật chỉ nhận `final`. */
  const isPreview = typeof window !== "undefined" && window.location.pathname.startsWith("/ui-preview");
  const {
    status: micStatus,
    errorText: micError,
    partial: micPartial,
    start: startMic,
    stop: stopMic,
    close: closeMic,
    retry: retryMic,
    blocksSend: micBlocksSend,
  } = useCustomerMic({ preview: isPreview, onDraftChange });

  /* Tệp đính kèm của composer Khách: chọn qua nút đính kèm và kéo-thả dùng cùng
     bộ lọc/giới hạn 8 tệp. Tệp chỉ sống trong phiên composer và không đi vào payload. */
  const {
    items: attachmentItems,
    add: addAttachments,
    remove: removeAttachment,
    notice: attachmentsNotice,
    setNotice: setAttachmentsNotice,
  } = useComposerAttachments();
  const attachInputRef = useRef<HTMLInputElement | null>(null);
  const [dragOver, setDragOver] = useState(false);

  /* Kéo tệp vào composer: phải chặn mặc định của trình duyệt, nếu không thả tệp sẽ
     mở tệp ngoài app. `dragleave` bỏ qua khi con trỏ chỉ đi qua phần tử con. */
  const handleDragOver = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    if (!hasFilePayload(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setDragOver(true);
  }, []);

  const handleDragLeave = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    const next = event.relatedTarget;
    if (next instanceof Node && event.currentTarget.contains(next)) return;
    setDragOver(false);
  }, []);

  /* Chỉ chặn mặc định khi payload là tệp: kéo chữ vào ô nhập vẫn do trình duyệt chèn. */
  const handleDrop = useCallback(
    (event: React.DragEvent<HTMLDivElement>) => {
      if (!hasFilePayload(event.dataTransfer)) return;
      event.preventDefault();
      setDragOver(false);
      addAttachments(event.dataTransfer?.files ?? null);
    },
    [addAttachments],
  );

  /* Cao dần theo nội dung như `resizeInput` của HTML (34 → 165px). */
  const resizeInput = useCallback(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "34px";
    el.style.height = `${Math.min(el.scrollHeight, 165)}px`;
  }, []);

  useEffect(() => {
    resizeInput();
  }, [draft, micPartial, resizeInput]);

  /* Cuộn cuối feed khi có tin mới (chỉ cuộn vùng chat, không cuộn cả trang). */
  useEffect(() => {
    const el = viewRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  /* Carousel tự dịch khi không có tin, tab đang hiện, chưa bị tương tác,
     và người dùng không bật giảm chuyển động. */
  useEffect(() => {
    if (messages.length > 0) return;
    const viewport = viewportRef.current;
    const track = trackRef.current;
    if (!viewport || !track) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let last = 0;
    // trình duyệt làm tròn scrollLeft về số nguyên: giữ vị trí lẻ riêng để carousel không đứng yên
    let pos = viewport.scrollLeft;
    const tick = (ts: number) => {
      if (!pausedRef.current && !document.hidden) {
        const dt = Math.min(32, ts - (last || ts));
        if (Math.abs(viewport.scrollLeft - pos) > 1) pos = viewport.scrollLeft; // người dùng vừa vuốt
        pos += dt * 0.025;
        const end = track.scrollWidth / 2;
        if (pos >= end) pos -= end;
        viewport.scrollLeft = pos;
      }
      last = ts;
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);

    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    };
  }, [messages.length]);

  /* Hủy request khi rời màn chat/tra cứu hoặc reset (unmount).
     Chuyển Chat ↔ Tra cứu không unmount nên không hủy. */
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      if (resumeTimerRef.current) clearTimeout(resumeTimerRef.current);
      closeMic();
    };
  }, [closeMic]);

  /* Dừng hẳn cuộn tự động và bỏ mọi hẹn giờ đang chờ. */
  const pauseCarousel = useCallback(() => {
    pausedRef.current = true;
    if (resumeTimerRef.current) {
      clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
  }, []);

  /* Chỉ bật lại khi con trỏ và focus đều đã rời carousel. `delay > 0` giữ carousel
     đứng yên thêm một nhịp (sau khi bấm mũi tên/vuốt), nhưng hết hạn mà người dùng
     vẫn hover hoặc focus bên trong thì tiếp tục dừng. */
  const resumeCarousel = useCallback((delay = 0) => {
    if (resumeTimerRef.current) {
      clearTimeout(resumeTimerRef.current);
      resumeTimerRef.current = null;
    }
    const release = () => {
      if (!hoveringRef.current && !focusWithinRef.current) pausedRef.current = false;
    };
    if (delay <= 0) {
      release();
      return;
    }
    resumeTimerRef.current = setTimeout(() => {
      resumeTimerRef.current = null;
      release();
    }, delay);
  }, []);

  const scrollCarousel = useCallback(
    (direction: "prev" | "next") => {
      const viewport = viewportRef.current;
      if (!viewport) return;
      pauseCarousel();
      viewport.scrollBy({ left: direction === "prev" ? -300 : 300, behavior: "smooth" });
      resumeCarousel(4500);
    },
    [pauseCarousel, resumeCarousel],
  );

  const focusInput = useCallback(() => {
    inputRef.current?.focus();
  }, []);

  /* Gợi ý/câu mẫu chỉ điền câu hỏi và đưa focus vào composer, không tự gửi.
     Mic đang xin quyền/nghe/chốt thì bản nháp thuộc về bản chép lời: câu mẫu không được đổi nó
     (mở lại khi hết phiên hoặc báo lỗi). */
  const fillDraft = useCallback(
    (question: string) => {
      const next = draftAfterFill(micStatus, draft, question);
      if (next === draft) return;
      setNotice(null);
      onDraftChange(next);
      focusInput();
    },
    [draft, focusInput, micStatus, onDraftChange],
  );

  const notIntegrated = useCallback((label: string) => {
    setNotice(`Chưa tích hợp: ${label} trong bản demo này.`);
  }, []);

  /* Mọi đường phát lượt (Enter, CTA, "Thử lại") đều phải dừng khi composer còn tệp:
     adapter chưa gửi tệp nên không được gửi như đã đọc tệp. Trả true = đã chặn. */
  const blockedByAttachments = useCallback(() => {
    if (attachmentItems.length === 0) return false;
    setAttachmentsNotice(ATTACHMENTS_SEND_STOPPED);
    return true;
  }, [attachmentItems.length, setAttachmentsNotice]);

  /* Một lượt gọi adapter. `replaceId`: id tin nhắn lỗi cần hồi sinh tại chỗ khi thử
     lại — không thêm lượt người dùng mới (không nhân đôi lượt) và phản hồi mới nằm
     đúng chỗ tin lỗi cũ, ngay dưới câu hỏi gốc. */
  const run = useCallback(async (question: string, replaceId?: number) => {
    if (busyRef.current) return;
    // Chốt chặn cuối ở đúng chỗ phát request: còn tệp thì không POST, dù gọi từ đâu.
    if (blockedByAttachments()) return;
    busyRef.current = true;
    setBusy(true);
    setNotice(null);

    const controller = new AbortController();
    abortRef.current = controller;

    const assistantId = replaceId ?? nextId();
    const pending: FeedMessage = {
      kind: "assistant",
      id: assistantId,
      question,
      status: "waiting",
      snapshot: emptySnapshot(),
    };
    setMessages((prev) => {
      if (replaceId) {
        // Thử lại: thay đúng tin lỗi tại chỗ, không nối xuống cuối feed.
        return prev.map((m) => (m.id === replaceId ? pending : m));
      }
      return [...prev, { kind: "user", id: nextId(), text: question }, pending];
    });

    try {
      const result = await runCustomerChat({
        question,
        history: historyRef.current,
        threadId: threadRef.current,
        signal: controller.signal,
        onSnapshot: (snapshot) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.kind === "assistant" && m.id === assistantId
                ? {
                    ...m,
                    snapshot,
                    status: snapshot.answer || snapshot.step ? "streaming" : m.status,
                  }
                : m,
            ),
          );
        },
      });

      if (result.status === "cancelled") {
        setMessages((prev) => prev.filter((m) => m.id !== assistantId));
        return;
      }

      if (result.status === "live") {
        historyRef.current = [
          ...historyRef.current,
          { role: "user", content: question },
          { role: "assistant", content: result.snapshot.answer },
        ];
        threadRef.current = result.threadId;
        setMessages((prev) =>
          prev.map((m) =>
            m.kind === "assistant" && m.id === assistantId
              ? { ...m, status: "live", snapshot: result.snapshot }
              : m,
          ),
        );
        return;
      }

      if (result.status === "recording") {
        setMessages((prev) =>
          prev.map((m) =>
            m.kind === "assistant" && m.id === assistantId
              ? { ...m, status: "recording", snapshot: result.snapshot }
              : m,
          ),
        );
        return;
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.kind === "assistant" && m.id === assistantId
            ? {
                ...m,
                status: "error",
                snapshot: result.snapshot,
                errorMessage: result.message,
                retryable: result.retryable,
              }
            : m,
        ),
      );
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      busyRef.current = false;
      setBusy(false);
    }
  }, [blockedByAttachments]);

  const submit = useCallback(() => {
    const question = draft.trim();
    if (!question || busyRef.current || micBlocksSend) return;
    // Đang có tệp: chặn cả Enter lẫn CTA và nêu cách gỡ.
    if (blockedByAttachments()) return;
    onDraftChange("");
    void run(question);
    focusInput();
  }, [
    blockedByAttachments,
    draft,
    focusInput,
    micBlocksSend,
    onDraftChange,
    run,
  ]);

  const retry = useCallback(
    (message: Extract<FeedMessage, { kind: "assistant" }>) => {
      // Mic đang ghi/chốt cũng chặn "Thử lại" như nút Gửi: không gửi câu hỏi giữa phiên.
      if (busyRef.current || micBlocksSend) return;
      // "Thử lại" cũng là một lượt gửi: còn tệp trong composer thì không được POST.
      if (blockedByAttachments()) return;
      void run(message.question, message.id);
    },
    [blockedByAttachments, micBlocksSend, run],
  );

  /* Mic chỉ xin quyền/kết nối sau khi bấm; bấm lần nữa để dừng và chốt câu. */
  const micListening = micStatus === "listening" || micStatus === "ready";
  const handleMicClick = useCallback(async () => {
    if (micStatus === "listening" || micStatus === "ready") {
      await stopMic();
      return;
    }
    if (micStatus === "error") {
      await retryMic(draft);
      return;
    }
    if (micStatus === "requesting" || micStatus === "finalizing") return;
    setNotice(null);
    await startMic(draft); // giữ nguyên chữ đã có trong ô nhập
  }, [micStatus, draft, startMic, stopMic, retryMic]);

  const handleKeyDown = useCallback(
    (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (event.key !== "Enter" || event.shiftKey) return;
      // IME đang soạn (tiếng Việt/Trung/Nhật): Enter là để chốt chữ, không phải gửi.
      if (composingRef.current || event.nativeEvent.isComposing) return;
      event.preventDefault();
      submit();
    },
    [submit],
  );

  const placeholder =
    mode === "research"
      ? "Nhập vấn đề hoặc quy định cần tra cứu..."
      : "Nhập câu hỏi hoặc yêu cầu của bạn...";

  const renderAssistant = (msg: Extract<FeedMessage, { kind: "assistant" }>) => {
    const { snapshot, status } = msg;
    const stepText = status === "waiting" ? WAITING_TEXT : snapshot.step;
    return (
      <div className="v55-message v55-system" key={msg.id}>
        <div className="v55-assistant-title">Trợ lý pháp luật</div>
        {stepText && <div className="v55-step">{stepText}</div>}
        {snapshot.answer && <div className="v55-answer">{snapshot.answer}</div>}
        {snapshot.citations.length > 0 && <CitationList citations={snapshot.citations} />}
        {snapshot.timeframe && <TimeFrameBox tf={snapshot.timeframe} />}
        {status === "recording" && <div className="v55-recording-badge">Bản ghi sẵn</div>}
        {status === "error" && (
          <div className="v55-error" role="alert">
            <p>{msg.errorMessage}</p>
            <div className="v55-error-actions">
              {msg.retryable && (
                <button
                  type="button"
                  className="v55-btn"
                  onClick={() => retry(msg)}
                  disabled={busy || micBlocksSend}
                >
                  <Icon paths={ICONS.refresh} size={16} /> Thử lại
                </button>
              )}
              <span className="v55-error-label">hoặc điền câu mẫu:</span>
              {DEMO_CASES.map((c) => (
                <button
                  type="button"
                  key={c.id}
                  className="v55-btn"
                  onClick={() => fillDraft(c.question)}
                >
                  {c.title}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="v55-chat-workspace" data-mode={mode}>
      <div className="v55-chat-shell">
        <div className="v55-chat-view" ref={viewRef}>
          {messages.length === 0 ? (
            <section className="v55-chat-intro">
              <div className="v55-hero-logo">
                <Icon paths={ICONS.scaleLarge} size={57} />
              </div>
              <h1 className="v55-hero-heading">
                Xin chào!
                <br />
                Tôi là trợ lý pháp luật
              </h1>
              <p className="v55-hero-sub">
                Đặt câu hỏi, tra cứu quy định, kiểm tra hợp đồng
                <br />
                hoặc soạn thảo văn bản nhanh chóng, chính xác.
              </p>

              <div
                className="v55-suggestion-area"
                onMouseEnter={() => {
                  hoveringRef.current = true;
                  pauseCarousel();
                }}
                onMouseLeave={() => {
                  hoveringRef.current = false;
                  resumeCarousel();
                }}
                onFocus={() => {
                  focusWithinRef.current = true;
                  pauseCarousel();
                }}
                onBlur={(event) => {
                  const next = event.relatedTarget;
                  // Focus chỉ di chuyển giữa các nút trong carousel thì vẫn coi là đang focus.
                  if (next instanceof Node && event.currentTarget.contains(next)) return;
                  focusWithinRef.current = false;
                  resumeCarousel();
                }}
                onTouchStart={() => {
                  hoveringRef.current = true;
                  pauseCarousel();
                }}
                onTouchEnd={() => {
                  hoveringRef.current = false;
                  resumeCarousel(1500);
                }}
              >
                <button
                  type="button"
                  className="v55-carousel-arrow"
                  onClick={() => scrollCarousel("prev")}
                  aria-label="Gợi ý trước"
                >
                  <Icon paths={ICONS.chevLeft} size={18} />
                </button>
                <div className="v55-suggestion-viewport" ref={viewportRef}>
                  <div className="v55-suggestion-track" ref={trackRef}>
                    {[...SUGGESTIONS, ...SUGGESTIONS].map((s, i) => (
                      <button
                        type="button"
                        // Nửa sau là bản sao để cuộn vòng; chỉ số gốc giữ trong data-suggestion.
                        key={i}
                        className="v55-suggestion"
                        data-suggestion={i % SUGGESTIONS.length}
                        onClick={() => fillDraft(s.text)}
                      >
                        <span className="v55-suggestion-icon">
                          <Icon paths={s.icon} size={21} />
                        </span>
                        <span>{s.text}</span>
                      </button>
                    ))}
                  </div>
                </div>
                <button
                  type="button"
                  className="v55-carousel-arrow"
                  onClick={() => scrollCarousel("next")}
                  aria-label="Gợi ý tiếp theo"
                >
                  <Icon paths={ICONS.chevRight} size={18} />
                </button>
              </div>

              {/* Lối điền câu mẫu có bản ghi: chỉ điền, không tự gửi. */}
              <div className="v55-samples">
                <span className="v55-samples-label">Câu mẫu có bản ghi sẵn:</span>
                {DEMO_CASES.map((c) => (
                  <button
                    type="button"
                    key={c.id}
                    className="v55-sample-chip"
                    onClick={() => fillDraft(c.question)}
                  >
                    {c.title}
                  </button>
                ))}
                <span className="v55-samples-note">
                  Bấm Gửi để xem câu trả lời đã ghi khi máy chủ ngủ.
                </span>
              </div>
            </section>
          ) : (
            <div className="v55-chat-feed" aria-live="polite">
              {messages.map((m) =>
                m.kind === "user" ? (
                  <div className="v55-message v55-user" key={m.id}>
                    {m.text}
                  </div>
                ) : (
                  renderAssistant(m)
                ),
              )}
            </div>
          )}
        </div>

        <div className="v55-composer-container">
          <div
            className={`v55-composer${dragOver ? " v55-dragover" : ""}`}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            {/* Tệp đính kèm cục bộ (UI-003b4): pill/tên/icon/xóa + audio phát tại chỗ;
                không upload, không ASR, không chèn tên tệp vào payload. */}
            <ComposerAttachments
              items={attachmentItems}
              onRemove={removeAttachment}
              onFiles={addAttachments}
              inputRef={attachInputRef}
            />
            {/* Chữ tạm của câu đang nói chỉ hiện trong ô nhập, không ghi vào bản nháp:
                rời màn giữa chừng thì bản nháp vẫn sạch. */}
            <textarea
              ref={inputRef}
              value={withPartial(draft, micPartial)}
              onChange={(e) => onDraftChange(e.target.value)}
              onKeyDown={handleKeyDown}
              onCompositionStart={() => {
                composingRef.current = true;
              }}
              onCompositionEnd={() => {
                composingRef.current = false;
              }}
              rows={1}
              placeholder={placeholder}
              aria-label="Nội dung câu hỏi"
              /* Như bản chuẩn: trong lúc ghi âm ô nhập chỉ đọc, tránh đè lên bản chép lời. */
              readOnly={micStatus === "requesting" || micStatus === "listening" || micStatus === "ready" || micStatus === "finalizing"}
            />
            <div className="v55-composer-footer">
              <div className="v55-composer-actions">
                <button
                  type="button"
                  className="v55-composer-btn"
                  title="Đính kèm tệp"
                  aria-label="Đính kèm tệp"
                  onClick={() => attachInputRef.current?.click()}
                >
                  <Icon paths={ICONS.paperclip} size={21} />
                </button>
                <button
                  type="button"
                  className="v55-composer-btn"
                  title="Công cụ"
                  aria-label="Công cụ"
                  onClick={() => notIntegrated("menu công cụ")}
                >
                  <Icon paths={ICONS.ellipsis} size={21} />
                </button>
              </div>
              <div className="v55-composer-actions">
                <button
                  type="button"
                  className={`v55-composer-btn v55-mic-btn${micStatus === "listening" || micStatus === "ready" ? " v55-mic-active" : ""}${micStatus === "error" ? " v55-mic-error" : ""}`}
                  title={micListening ? "Đang nghe, bấm để dừng" : micStatus === "error" ? "Lỗi chép lời, bấm để thử lại" : "Nói để nhập văn bản"}
                  aria-label={micListening ? "Đang nghe, bấm để dừng" : micStatus === "error" ? "Lỗi chép lời, bấm để thử lại" : "Nói để nhập văn bản"}
                  aria-pressed={micListening}
                  onClick={handleMicClick}
                  disabled={micStatus === "requesting" || micStatus === "finalizing"}
                >
                  <Icon paths={ICONS.mic} size={21} />
                </button>
                <button
                  type="button"
                  className="v55-send-btn"
                  title="Gửi"
                  aria-label="Gửi"
                  onClick={submit}
                  disabled={busy || draft.trim() === "" || micBlocksSend}
                >
                  <Icon paths={ICONS.arrowUp} size={20} />
                </button>
              </div>
            </div>
          </div>
          <p className="v55-composer-help">
            {HELP_TEXT}
            {attachmentItems.length > 0 && (
              <span className="v55-composer-notice v55-attachments-notice" role="status">
                {ATTACHMENTS_SEND_BLOCKED}
              </span>
            )}
            {/* Lý do tệp bị bỏ/thêm quá giới hạn (dùng chung cho picker và kéo-thả). */}
            {attachmentsNotice && (
              <span className="v55-composer-notice v55-attachments-notice" role="status">
                {attachmentsNotice}
              </span>
            )}
            {notice && (
              <span className="v55-composer-notice" role="status">
                {notice}
              </span>
            )}
            {(micStatus === "requesting" || micStatus === "ready" || micStatus === "listening" || micStatus === "finalizing") && (
              <span className="v55-composer-notice v55-mic-status" role="status">
                {micStatus === "requesting" && "Đang kết nối chép lời..."}
                {micStatus === "ready" && "Sẵn sàng, hãy nói..."}
                {micStatus === "listening" && "Đang nghe... bấm micro để dừng"}
                {micStatus === "finalizing" && "Đang chốt văn bản..."}
                {MIC_PRIVACY_TEXT}
              </span>
            )}
            {micStatus === "error" && (
              <span className="v55-composer-notice v55-mic-status v55-mic-error-text" role="alert">
                {micError || "Lỗi chép lời"} — bấm micro để thử lại
              </span>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}
