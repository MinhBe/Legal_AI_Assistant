"use client";

/* Hook mic cho workspace Khách (UI-003b3).
   - Dùng LiveMic qua data layer, không mount wizard VoiceIntake, không dùng Web Speech API.
   - Preview opt-in: không đọc token, không thêm query token, không giữ bản ghi audio.
   - Partial chỉ để HIỂN THỊ TẠM (thay thế, không cộng dồn); chỉ final mới nối vào bản nháp,
     giữ chữ có trước. Rời Chat/Tra cứu lúc chưa có final thì chữ tạm không bị giữ lại.
   - Bấm dừng: chốt `final` trước `done` rồi mới đóng kết nối; không tự gửi chat.
   - Chặn gửi khi đang ghi/chốt; trong khoảng đó câu mẫu/gợi ý cũng không được đổi bản nháp
     (xem `draftAfterFill`), hết phiên hoặc báo lỗi thì chọn lại được. unmount hay đổi vai đóng
     kết nối, dừng mọi track (kể cả khi quyền micro trả về muộn) và hủy callback của phiên đã hết.
   - Mọi nhánh lỗi/timeout trả về trạng thái dùng được, có lối thử lại.

   Luật phiên nằm trong `MicController` (thuần, không React) để test được bằng transport giả
   (frontend/tests/customer-mic.cjs); phần React bên dưới chỉ giữ state cho render. */

import { useCallback, useEffect, useRef, useState } from "react";
import { LiveMic, type SttEvent } from "@/lib/voice/mic";

export type MicStatus = "idle" | "requesting" | "ready" | "listening" | "finalizing" | "error";

/** Thời gian tối đa chờ server chốt câu cuối trước khi tự đóng. */
const FINALIZE_TIMEOUT_MS = 6000;

export interface UseCustomerMicReturn {
  status: MicStatus;
  errorText: string | null;
  /** Chữ tạm của câu đang nói: chỉ để hiển thị, KHÔNG ghi vào bản nháp. */
  partial: string;
  /** Bắt đầu ghi âm; `baseText` là bản nháp đang có (giữ nguyên chữ đã viết). */
  start: (baseText?: string) => Promise<boolean>;
  /** Dừng ghi âm: chốt final rồi đóng kết nối. */
  stop: () => Promise<void>;
  /** Đóng kết nối, dọn dẹp (unmount hoặc rời Chat/Tra cứu). */
  close: () => void;
  /** Thử lại sau lỗi. */
  retry: (baseText?: string) => Promise<boolean>;
  /** Đang ghi/chốt: chặn gửi chat. */
  blocksSend: boolean;
}

interface UseCustomerMicOptions {
  /** Chỉ gọi khi có final đã chốt: nối vào bản nháp (giữ chữ có trước). */
  onDraftChange: (next: string) => void;
  /** Chế độ preview: anonymous, không token, không giữ bản ghi audio. */
  preview?: boolean;
}

/* Thông báo lỗi tiếng Việt, luôn có lối thử lại. */
function friendlyError(err: unknown): string {
  const msg = err instanceof Error ? err.message : "";
  if (/permission|denied|NotAllowed/i.test(msg)) return "Bạn chưa cho phép dùng micro";
  if (/timeout|không phản hồi|kết nối/i.test(msg)) return "Máy chủ chép lời không phản hồi";
  if (/Đã hủy/.test(msg)) return "Đã hủy ghi âm";
  return "Không mở được micro hoặc máy chủ chép lời";
}

/* Ghép các phần câu, bỏ khoảng trắng thừa ở mối nối, giữ nguyên xuống dòng của bản nháp cũ. */
export function joinTranscript(parts: string[]): string {
  return parts
    .map((p) => p.trim())
    .filter(Boolean)
    .join(" ");
}

/**
 * Phiên mic đang giữ bản nháp: đang xin quyền/mở kết nối, đang nghe hoặc đang chốt.
 * Trong khoảng này bản nháp thuộc về bản chép lời (không nhận câu mẫu, không gửi chat).
 */
export function micHoldsDraft(status: MicStatus): boolean {
  return (
    status === "requesting" ||
    status === "ready" ||
    status === "listening" ||
    status === "finalizing"
  );
}

/** Bản nháp sau khi bấm câu mẫu/gợi ý: phiên mic đang giữ thì giữ nguyên bản nháp hiện có. */
export function draftAfterFill(status: MicStatus, current: string, picked: string): string {
  return micHoldsDraft(status) ? current : picked;
}

/* Bản nháp sau khi chốt = chữ có trước + các final đã chốt. Không bao giờ chứa partial. */
export function draftWithFinals(base: string, finals: string): string {
  return joinTranscript([base, finals]);
}

/* Phần transport tối thiểu mà controller cần; `LiveMic` thoả interface này. */
export interface MicTransport {
  start(): Promise<void>;
  stop(): Promise<Blob | null>;
  waitForDone(timeoutMs: number): Promise<void>;
  close(): void;
}

export interface MicControllerDeps {
  /** Tạo một phiên mic mới; `onEvent` là kênh sự kiện của đúng phiên đó. */
  create: (onEvent: (event: SttEvent) => void) => MicTransport;
  onStatus: (status: MicStatus) => void;
  onError: (text: string | null) => void;
  onPartial: (text: string) => void;
  onDraftChange: (next: string) => void;
}

/* Máy trạng thái mic của một workspace: tách khỏi React để test được toàn bộ luật chép lời. */
export class MicController {
  private transport: MicTransport | null = null;
  private session = 0;
  private statusValue: MicStatus = "idle";
  private base = "";
  private finals = "";
  /* Phiên nào còn đang mở kết nối; phiên cũ đang chờ timeout không được giữ nút «Thử lại». */
  private startingSession: number | null = null;

  constructor(
    private deps: MicControllerDeps,
    private finalizeTimeoutMs: number = FINALIZE_TIMEOUT_MS,
  ) {}

  get status(): MicStatus {
    return this.statusValue;
  }

  /** Đang ghi/chốt thì không được gửi câu hỏi (và câu mẫu không được đổi bản nháp). */
  get blocksSend(): boolean {
    return micHoldsDraft(this.statusValue);
  }

  private setStatus(next: MicStatus): void {
    if (this.statusValue === next) return;
    this.statusValue = next;
    this.deps.onStatus(next);
  }

  /** Ghi bản nháp từ base + final; phiên đã bị thay thế thì bỏ qua (không đè bản nháp mới). */
  private writeDraft(session: number): void {
    if (session !== this.session) return;
    this.deps.onDraftChange(draftWithFinals(this.base, this.finals));
  }

  /** Dọn phiên hiện tại: tăng số phiên (bỏ callback cũ), đóng transport, xoá chữ tạm. */
  private reset(): void {
    this.session += 1;
    const transport = this.transport;
    this.transport = null;
    transport?.close();
    this.base = "";
    this.finals = "";
    this.deps.onPartial("");
  }

  /** Chốt phiên: nối final đã có vào bản nháp rồi mới đóng kết nối. */
  private settle(session: number): void {
    if (session !== this.session) return;
    this.writeDraft(session);
    this.reset();
    this.setStatus("idle");
  }

  private handle(session: number, event: SttEvent): void {
    // Phiên đã hết (đóng/reset/lỗi): bỏ mọi callback cũ.
    if (session !== this.session) return;
    switch (event.type) {
      case "loading":
        this.setStatus("requesting");
        break;
      case "ready":
        this.setStatus("listening");
        break;
      case "partial":
        // Thay thế, không cộng dồn; chỉ để hiển thị tạm.
        this.deps.onPartial((event.text || "").trim());
        break;
      case "final": {
        const unit = (event.text || "").trim();
        if (unit) this.finals = joinTranscript([this.finals, unit]);
        this.deps.onPartial("");
        this.writeDraft(session);
        break;
      }
      case "done":
        this.settle(session);
        break;
      case "error":
        // Giữ những gì đã chốt, tắt micro để không còn track chạy tiếp.
        this.writeDraft(session);
        this.reset();
        this.deps.onError(event.text || "Lỗi chép lời");
        this.setStatus("error");
        break;
    }
  }

  async start(baseText = ""): Promise<boolean> {
    // Chỉ chặn khi chính phiên hiện tại còn đang mở; phiên cũ (lỗi/đóng trước `open`)
    // không được giữ nút «Thử lại» tới hết timeout của nó.
    if (this.startingSession === this.session) return false;
    if (
      this.statusValue === "ready" ||
      this.statusValue === "listening" ||
      this.statusValue === "finalizing"
    ) {
      return false;
    }

    this.reset();
    const session = this.session;
    this.base = baseText;
    this.deps.onError(null);
    this.setStatus("requesting");
    this.startingSession = session;

    const transport = this.deps.create((event) => this.handle(session, event));
    this.transport = transport;
    try {
      await transport.start();
    } catch (err) {
      // Chỉ dọn transport của chính phiên này; phiên đã bị thay thế thì không đổi trạng thái.
      transport.close();
      if (session !== this.session) return false;
      if (this.transport === transport) this.transport = null;
      this.base = "";
      this.finals = "";
      this.deps.onPartial("");
      this.deps.onError(friendlyError(err));
      this.setStatus("error");
      return false;
    } finally {
      if (this.startingSession === session) this.startingSession = null;
    }
    return session === this.session;
  }

  async stop(): Promise<void> {
    const session = this.session;
    const transport = this.transport;
    if (!transport) {
      this.setStatus("idle");
      return;
    }
    if (this.statusValue === "finalizing") return;

    this.setStatus("finalizing");
    this.deps.onPartial("");
    try {
      await transport.stop(); // dừng track + gửi lệnh chốt
      await transport.waitForDone(this.finalizeTimeoutMs); // chờ `final` rồi `done`
    } catch {
      /* lỗi dừng: vẫn chốt phần đã có */
    }
    // Rời trang/reset trong lúc chờ `done`: phiên đã chết, không được ghi đè bản nháp.
    if (session !== this.session) return;
    // Server không gửi `done` (lỗi/timeout): vẫn nối những gì đã chốt được.
    this.settle(session);
  }

  retry(baseText = ""): Promise<boolean> {
    if (this.statusValue !== "error") return Promise.resolve(false);
    return this.start(baseText);
  }

  /** Đóng hẳn: huỷ phiên hiện tại, dừng track, trả trạng thái dùng được. */
  close(): void {
    this.reset();
    this.deps.onError(null);
    this.setStatus("idle");
  }
}

export function useCustomerMic({
  onDraftChange,
  preview = false,
}: UseCustomerMicOptions): UseCustomerMicReturn {
  const [status, setStatus] = useState<MicStatus>("idle");
  const [errorText, setErrorText] = useState<string | null>(null);
  const [partial, setPartial] = useState("");

  const mountedRef = useRef(true);
  /* Bản mới nhất của callback cha, không cần tạo lại controller mỗi lần render. */
  const draftRef = useRef(onDraftChange);
  useEffect(() => {
    draftRef.current = onDraftChange;
  }, [onDraftChange]);

  const controllerRef = useRef<MicController | null>(null);
  if (controllerRef.current === null) {
    // `preview` chỉ đổi theo route nên chốt ngay khi tạo; không gửi state ra ngoài controller.
    controllerRef.current = new MicController({
      create: (onEvent) => new LiveMic(onEvent, preview),
      onStatus: (next) => {
        if (mountedRef.current) setStatus(next);
      },
      onError: (text) => {
        if (mountedRef.current) setErrorText(text);
      },
      onPartial: (text) => {
        if (mountedRef.current) setPartial(text);
      },
      onDraftChange: (next) => {
        // Chỉ bản nháp thật (final) mới đi ra ngoài; phiên cũ đã bị controller chặn từ trước.
        if (mountedRef.current) draftRef.current(next);
      },
    });
  }

  const start = useCallback((baseText = "") => {
    return controllerRef.current!.start(baseText);
  }, []);
  const stop = useCallback(() => {
    return controllerRef.current!.stop();
  }, []);
  const close = useCallback(() => {
    controllerRef.current!.close();
  }, []);
  const retry = useCallback((baseText = "") => {
    return controllerRef.current!.retry(baseText);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      // Rời Chat/Tra cứu (hoặc reset/unmount): đóng kết nối, dừng track, huỷ callback.
      mountedRef.current = false;
      controllerRef.current?.close();
    };
  }, []);

  const blocksSend = micHoldsDraft(status);

  return { status, errorText, partial, start, stop, close, retry, blocksSend };
}
