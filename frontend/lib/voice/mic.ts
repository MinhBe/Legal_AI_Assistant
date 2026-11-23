/* Micro -> PCM int16 16 kHz mono -> WebSocket /api/stt/live (voice intake).

Mặc định âm thanh chỉ đi tới máy chủ của LawVN, không dùng Web Speech API của trình duyệt (cách đó gửi
âm thanh tới Google). Token đăng nhập đi qua ?token= vì WebSocket không gắn được header.

Bản online (VERCEL_DEMO, xem docs/vercel-deploy-plan.md §6): KHÔNG mở micro, WebSocket hay
MediaRecorder. Chỉ dùng nhận dạng giọng nói có sẵn của trình duyệt (SpeechRecognition) để điền chữ;
trình duyệt có thể gửi âm thanh tới dịch vụ của họ. Chỉ nhập câu hỏi luật công khai/hư cấu, không
nhập dữ liệu hồ sơ thật. Không có nhận dạng hoặc bị từ chối quyền thì báo và để người dùng gõ tay,
không fallback sang backend.
*/
import { API_BASE, VERCEL_DEMO, getToken } from "@/lib/api";

export type SttEvent = { type: "partial" | "final" | "done" | "error" | "loading" | "ready"; text?: string; start?: number; end?: number };

/* Kiểu tối thiểu của Web Speech API; TypeScript DOM chưa khai báo sẵn. */
type SpeechResult = { isFinal: boolean; 0?: { transcript?: string } };
type SpeechResults = { length: number; [i: number]: SpeechResult };
type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: SpeechResults }) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};
type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

/** Nhận dạng có sẵn của trình duyệt (Chrome/Edge/Safari mới); không phải chuẩn bắt buộc. */
function speechCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const DEMO_MIC_UNSUPPORTED = "Chưa hỗ trợ trên bản online — hãy gõ tay câu hỏi.";
const DEMO_MIC_DENIED = "Chưa hỗ trợ trên bản online: trình duyệt chưa cho phép micro — hãy gõ tay câu hỏi.";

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

function wsUrl(): string {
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
  private recog?: SpeechRecognitionLike;

  constructor(private onEvent: (e: SttEvent) => void) {}

  async start(): Promise<void> {
    if (VERCEL_DEMO) return this.startBrowser();
    await this.startBackend();
  }

  /** Bản online: rẽ nhánh trước getUserMedia/WebSocket/MediaRecorder, chỉ điền chữ bằng trình duyệt. */
  private startBrowser(): void {
    const Ctor = speechCtor();
    if (!Ctor) {
      this.onEvent({ type: "error", text: DEMO_MIC_UNSUPPORTED });
      throw new Error("demo-mic-unsupported");
    }
    const recog = new Ctor();
    recog.lang = "vi-VN";
    recog.continuous = true;
    recog.interimResults = true;
    const seen = new Set<number>();  // mỗi đoạn final chỉ chèn một lần
    recog.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        const text = res?.[0]?.transcript ?? "";
        if (res.isFinal) {
          if (seen.has(i)) continue;
          seen.add(i);
          if (text.trim()) this.onEvent({ type: "final", text: text.trim() });
        } else {
          interim += text;
        }
      }
      this.onEvent({ type: "partial", text: interim.trim() });
    };
    recog.onerror = (e) => {
      this.recog = undefined;
      const denied = e.error === "not-allowed" || e.error === "service-not-allowed";
      this.onEvent({ type: "error", text: denied ? DEMO_MIC_DENIED : DEMO_MIC_UNSUPPORTED });
    };
    recog.onend = () => {
      this.recog = undefined;
      this.onEvent({ type: "done" });
    };
    this.recog = recog;
    this.onEvent({ type: "ready" });
    try {
      recog.start();
    } catch {
      this.recog = undefined;
      this.onEvent({ type: "error", text: DEMO_MIC_UNSUPPORTED });
      throw new Error("demo-mic-start-failed");  // giao diện không được hiện "Đang nghe"
    }
  }

  private async startBackend(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.ws = new WebSocket(wsUrl());
    this.ws.binaryType = "arraybuffer";
    this.ws.onmessage = (m) => { try { this.onEvent(JSON.parse(m.data)); } catch { /* bỏ tin hỏng */ } };
    this.ws.onerror = () => this.onEvent({ type: "error", text: "Mất kết nối chép lời" });
    await new Promise<void>((ok, fail) => { this.ws!.onopen = () => ok(); setTimeout(() => fail(new Error("timeout")), 8000); });
    this.ctx = new AudioContext();
    const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
    await this.ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "pcm16");
    this.node.port.onmessage = (m) => { if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(m.data); };
    src.connect(this.node);
    // giữ bản ghi gốc trong trình duyệt để khách nghe lại / đính kèm nếu muốn
    this.chunks = [];
    if (typeof MediaRecorder !== "undefined") {
      this.rec = new MediaRecorder(this.stream);
      this.rec.ondataavailable = (e) => { if (e.data.size) this.chunks.push(e.data); };
      this.rec.start(1000);
    }
  }

  /** Dừng micro, chốt câu cuối; trả bản ghi (webm) nằm trong trình duyệt. Bản online trả null. */
  async stop(): Promise<Blob | null> {
    if (VERCEL_DEMO) {
      this.recog?.stop();
      this.recog = undefined;
      return null;
    }
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close().catch(() => undefined);
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send("stop");
    const done = new Promise<Blob | null>((ok) => {
      if (!this.rec) return ok(null);
      this.rec.onstop = () => ok(this.chunks.length ? new Blob(this.chunks, { type: this.rec!.mimeType }) : null);
      this.rec.stop();
    });
    return done;
  }

  close() {
    if (VERCEL_DEMO) {
      // bỏ callback trước khi dừng: giao diện có thể đã tháo (rời trang lúc đang nghe)
      const recog = this.recog;
      this.recog = undefined;
      if (recog) {
        recog.onresult = null;
        recog.onerror = null;
        recog.onend = null;
        try { recog.abort(); } catch { /* đã đóng */ }
      }
      return;
    }
    try { this.ws?.close(); } catch { /* đã đóng */ }
  }
}
