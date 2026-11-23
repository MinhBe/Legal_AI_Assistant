/* Micro -> PCM int16 16 kHz mono -> WebSocket /api/stt/live (voice intake).

Âm thanh chỉ đi tới máy chủ của LawVN, không dùng Web Speech API của trình duyệt (cách đó gửi
âm thanh tới Google). Token đăng nhập đi qua ?token= vì WebSocket không gắn được header.

Chế độ `preview` (opt-in, dùng cho workspace Khách ở /ui-preview): KHÔNG đọc token, không thêm
query/hash, không giữ bản ghi audio trong trình duyệt; URL lấy từ NEXT_PUBLIC_PREVIEW_STT_URL nếu
có cấu hình, ngược lại dùng base hiện có (anonymous). Đường mặc định của VoiceIntake không đổi.
*/
import { API_BASE, getToken } from "@/lib/api";

export type SttEvent = { type: "partial" | "final" | "done" | "error" | "loading" | "ready"; text?: string; start?: number; end?: number };

/* Chờ `open` tối đa chừng này; lỗi/đóng trước `open` thì kết thúc sớm hơn nhiều. */
const OPEN_TIMEOUT_MS = 8000;

const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.acc = 0; this.out = []; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.acc += 1;
      if (this.acc >= this.ratio) { this.acc -= this.ratio;
        const s = Math.max(-1, Math.min(1, ch[i])); this.out.push(s < 0 ? s * 0x8000 : s * 0x7fff); }
    }
    if (this.out.length >= 1600) { this.port.postMessage(Int16Array.from(this.out).buffer); this.out = []; }
    return true;
  }
}
registerProcessor("pcm16", Pcm16);`;

/* URL WebSocket của /api/stt/live.
   - Mặc định (VoiceIntake): base hiện có, kèm ?token= nếu đã đăng nhập.
   - preview: không đọc token, không giữ query/hash của URL cấu hình. */
function wsUrl(preview = false): string {
  if (preview) {
    const configured = process.env.NEXT_PUBLIC_PREVIEW_STT_URL;
    if (configured) {
      try {
        const u = new URL(configured);
        // Cấu hình chỉ là URL đầy đủ của /api/stt/live; bỏ query/hash để không lộ token/mã phiên.
        u.search = "";
        u.hash = "";
        return u.toString();
      } catch {
        /* cấu hình hỏng: rơi về base anonymous bên dưới */
      }
    }
    const base = API_BASE || window.location.origin;
    const u = new URL("/api/stt/live", base);
    u.protocol = u.protocol === "https:" ? "wss:" : "ws:";
    return u.toString();
  }
  const base = API_BASE || window.location.origin;
  const u = new URL("/api/stt/live", base);
  u.protocol = u.protocol === "https:" ? "wss:" : "ws:";
  const t = getToken();
  if (t) u.searchParams.set("token", t);
  return u.toString();
}

export class LiveMic {
  private ctx?: AudioContext;
  private stream?: MediaStream;
  private ws?: WebSocket;
  private node?: AudioWorkletNode;
  private chunks: Blob[] = [];
  private rec?: MediaRecorder;
  private preview: boolean;
  /* Phiên đã đóng/hủy: bỏ mọi callback cũ và giải phóng cả stream về muộn. */
  private closed = false;
  private done = false;
  private onDone?: () => void;

  constructor(private onEvent: (e: SttEvent) => void, preview?: boolean) {
    this.preview = preview ?? false;
  }

  /* Mọi sự kiện đi qua đây: phiên đã đóng thì không phát nữa. */
  private emit(e: SttEvent) {
    if (this.closed) return;
    if (e.type === "done") this.finishDone();
    this.onEvent(e);
  }

  private finishDone() {
    if (this.done) return;
    this.done = true;
    const cb = this.onDone;
    this.onDone = undefined;
    cb?.();
  }

  /** Chờ server chốt xong (`done`) — hoặc socket đóng, hoặc hết thời gian. */
  waitForDone(timeoutMs = 6000): Promise<void> {
    if (this.done) return Promise.resolve();
    return new Promise<void>((ok) => {
      const timer = setTimeout(() => {
        this.onDone = undefined;
        ok();
      }, timeoutMs);
      this.onDone = () => {
        clearTimeout(timer);
        ok();
      };
    });
  }

  /* Chờ `open`. Lỗi hoặc server đóng trước `open` thì kết thúc ngay: nơi xử lý dọn socket +
     track và người dùng bấm «Thử lại» mở phiên mới, không phải chờ hết timeout 8 giây. */
  private awaitOpen(ws: WebSocket): Promise<void> {
    if (ws.readyState === WebSocket.OPEN) return Promise.resolve();
    return new Promise<void>((ok, fail) => {
      let timer: ReturnType<typeof setTimeout> | undefined;
      const settle = (message?: string) => {
        if (timer) clearTimeout(timer);
        ws.onopen = null;
        ws.onerror = null;
        ws.onclose = null;
        if (message) fail(new Error(message));
        else ok();
      };
      timer = setTimeout(() => settle("Máy chủ chép lời không phản hồi"), OPEN_TIMEOUT_MS);
      ws.onopen = () => settle();
      ws.onerror = () => settle("Không mở được kết nối chép lời");
      ws.onclose = () => settle("Máy chủ chép lời đóng kết nối trước khi sẵn sàng");
    });
  }

  async start(): Promise<void> {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    if (this.closed) {
      // Người dùng đã hủy khi hộp xin quyền còn mở: trả micro lại ngay.
      stream.getTracks().forEach((t) => t.stop());
      throw new Error("Đã hủy ghi âm");
    }
    this.stream = stream;
    const ws = new WebSocket(wsUrl(this.preview));
    this.ws = ws;
    ws.binaryType = "arraybuffer";
    try {
      await this.awaitOpen(ws);
    } catch (err) {
      // Hỏng trước `open`: dọn socket + track của phiên này ngay, không để phiên cũ giữ micro.
      this.close();
      throw err;
    }
    if (this.closed) throw new Error("Đã hủy ghi âm");
    // Đã mở: gắn kênh sự kiện của phiên (server đóng giữa chừng chỉ kết thúc `done`).
    ws.onmessage = (m) => { try { this.emit(JSON.parse(m.data) as SttEvent); } catch { /* bỏ tin hỏng */ } };
    ws.onerror = () => this.emit({ type: "error", text: "Mất kết nối chép lời" });
    ws.onclose = () => this.finishDone();
    const ctx = new AudioContext();
    this.ctx = ctx;
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    await ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    if (this.closed) throw new Error("Đã hủy ghi âm");
    const src = ctx.createMediaStreamSource(stream);
    this.node = new AudioWorkletNode(ctx, "pcm16");
    this.node.port.onmessage = (m) => { if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(m.data); };
    src.connect(this.node);
    // Preview: không giữ bản ghi audio
    if (!this.preview) {
      this.chunks = [];
      if (typeof MediaRecorder !== "undefined") {
        this.rec = new MediaRecorder(stream);
        this.rec.ondataavailable = (e) => { if (e.data.size) this.chunks.push(e.data); };
        this.rec.start(1000);
      }
    }
  }

  /** Dừng micro, chốt câu cuối; trả bản ghi (webm) nằm trong trình duyệt. */
  async stop(): Promise<Blob | null> {
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close().catch(() => undefined);
    // Lệnh chốt: server trả `final` rồi `done` trên cùng kết nối (chờ bằng waitForDone).
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send("stop");
    const done = new Promise<Blob | null>((ok) => {
      if (!this.rec) return ok(null);
      this.rec.onstop = () => ok(this.chunks.length ? new Blob(this.chunks, { type: this.rec!.mimeType }) : null);
      this.rec.stop();
    });
    return done;
  }

  /** Đóng hẳn: dừng mọi track, đóng audio + socket, bỏ callback của phiên này. */
  close() {
    this.closed = true;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = undefined;
    if (this.rec && this.rec.state !== "inactive") {
      try { this.rec.stop(); } catch { /* đã dừng */ }
    }
    this.rec = undefined;
    this.node?.disconnect();
    this.node = undefined;
    const ctx = this.ctx;
    this.ctx = undefined;
    if (ctx) void ctx.close().catch(() => undefined);
    const ws = this.ws;
    this.ws = undefined;
    try { ws?.close(); } catch { /* đã đóng */ }
    this.finishDone();
  }
}
