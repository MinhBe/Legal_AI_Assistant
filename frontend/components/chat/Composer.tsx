import { useEffect, useRef, useState } from "react";

import SendReview, { detectSpans, type Span } from "@/components/chat/SendReview";
import { IconSend } from "@/components/chat/icons";
import { emit } from "@/components/help/Coach";
import VoiceIntake from "@/components/voice/VoiceIntake";
import { VERCEL_DEMO } from "@/lib/api";
import { lastAnswerUsedUploads, setUseUploads } from "@/lib/chat/useChat";
import { estimateTokens } from "@/lib/chat/storage";
import { LiveMic, type SttEvent } from "@/lib/voice/mic";

/* Ô hỏi kiểu ChatGPT: 🎙 cạnh nút Gửi đọc thẳng vào ô (chèn tại con trỏ; dừng, gõ tay, nói tiếp),
   chữ tạm màu xám ngay dưới ô; bấm Gửi mới làm mờ (chỉ khi có đoạn nhạy cảm). 📎: tệp ghi âm/video. */
export default function Composer({ value, placeholder, onChange, onSubmit, onSend, busy }: {
  value: string;
  placeholder: string;
  onChange: (v: string) => void;
  onSubmit?: () => void;
  onSend?: (text: string) => void;
  busy: boolean;
}) {
  const words = value.trim().split(/\s+/).filter(Boolean).length;
  const [useUploads, setLocalUseUploads] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [dropped, setDropped] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [dictating, setDictating] = useState(false);
  const [finishing, setFinishing] = useState(false);  // đã bấm dừng, đang chờ đoạn cuối
  const [partial, setPartial] = useState("");
  const [micError, setMicError] = useState("");
  const [micNotice, setMicNotice] = useState("");
  const [fileNotice, setFileNotice] = useState("");
  const [review, setReview] = useState<{ text: string; spans: Span[] } | null>(null);
  const [checking, setChecking] = useState(false);
  const ta = useRef<HTMLTextAreaElement>(null);
  const mic = useRef<LiveMic | null>(null);
  const micGen = useRef(0);  // số phiên hiện hành; callback mang số khác thì bị bỏ
  const finishTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const valueRef = useRef(value);
  valueRef.current = value;
  const cursor = useRef<number | null>(null);

  const send = (text: string) => {
    if (onSend) onSend(text);
    else { onChange(text); onSubmit?.(); }
  };

  /** chèn câu đã chốt vào đúng chỗ con trỏ (nhớ vị trí lúc bấm micro / lúc gõ) */
  const insertFinal = (t: string) => {
    if (!t) return;
    const v = valueRef.current;
    const at = Math.min(cursor.current ?? v.length, v.length);
    const before = v.slice(0, at), after = v.slice(at);
    const sep = before && !/\s$/.test(before) ? " " : "";
    const next = before + sep + t + (after && !/^\s/.test(after) ? " " : "") + after;
    cursor.current = (before + sep + t).length;
    // nhiều đoạn final trong cùng một sự kiện: cập nhật ngay bản nháp để đoạn sau không ghi đè
    valueRef.current = next;
    onChange(next);
  };

  /** Chỉ callback của phiên hiện hành mới được đổi nội dung hoặc trạng thái mic. */
  const onEvent = (gen: number, e: SttEvent) => {
    if (gen !== micGen.current) return;
    if (e.type === "loading") setPartial("Đang khởi động micro (lần đầu khoảng 30 giây)");
    if (e.type === "ready") setPartial("");
    if (e.type === "partial") setPartial(e.text || "");
    if (e.type === "final") { setPartial(""); insertFinal(e.text || ""); }
    if (e.type === "done" || e.type === "error") {
      // phiên này kết thúc: dọn phiên, mở lại gửi tay; không tự gửi
      if (finishTimer.current) { clearTimeout(finishTimer.current); finishTimer.current = null; }
      if (VERCEL_DEMO) mic.current = null;
      setPartial("");
      setFinishing(false);
      setDictating(false);
      if (e.type === "error") setMicError(e.text || "Lỗi chép lời");
    }
  };

  // rời trang (ví dụ bấm Graph) lúc đang nghe: dọn phiên demo, không để nhận dạng chạy tiếp
  // mà người dùng không còn nút dừng; nhánh micro WebSocket ngoài demo giữ nguyên
  useEffect(() => () => {
    if (!VERCEL_DEMO) return;
    if (finishTimer.current) clearTimeout(finishTimer.current);
    finishTimer.current = null;
    micGen.current += 1;  // callback đến sau khi tháo bị bỏ
    const m = mic.current;
    mic.current = null;
    m?.close();
  }, []);

  const toggleMic = async () => {
    setMicError("");
    setMicNotice("");
    if (finishing) return;  // đang chờ đoạn cuối: chưa cho bật lại mic
    if (dictating) {
      setDictating(false);
      const stopping = mic.current;
      if (!VERCEL_DEMO) {
        mic.current = null;
        await stopping?.stop();
        setTimeout(() => {
          stopping?.close();
          if (!mic.current) setPartial("");
        }, 4000);
        return;
      }
      // Bản online: «Đang hoàn tất giọng nói» — vẫn nhận final của phiên này tới end/lỗi
      setFinishing(true);
      const gen = micGen.current;
      if (finishTimer.current) clearTimeout(finishTimer.current);
      finishTimer.current = setTimeout(() => {
        finishTimer.current = null;
        if (gen !== micGen.current) return;
        // quá 2 giây chưa kết thúc: bỏ phiên, không chèn kết quả đến sau đó
        micGen.current += 1;
        mic.current = null;
        stopping?.close();
        setFinishing(false);
        setPartial("");
        setMicNotice("Đã dừng micro nhưng chưa nhận hết đoạn cuối — hãy kiểm tra lại câu hỏi, gõ bổ sung nếu thiếu rồi bấm Gửi.");
      }, 2000);
      await stopping?.stop();
      return;
    }
    cursor.current = ta.current?.selectionStart ?? valueRef.current.length;
    const gen = ++micGen.current;
    try {
      const m = new LiveMic((e) => onEvent(gen, e));
      mic.current = m;
      await m.start();
      if (gen !== micGen.current) return;  // phiên đã bị bỏ trong lúc chờ
      setDictating(true);
      emit("dictation-started");
    } catch {
      if (gen === micGen.current) mic.current = null;
      // bản online đã báo lỗi qua SttEvent (chưa hỗ trợ / chưa cho quyền micro)
      if (!VERCEL_DEMO) setMicError("Không mở được micro hoặc máy chủ chép lời");
    }
  };

  const submit = async () => {
    const text = value.trim();
    // đang hoàn tất giọng nói: chặn gửi (đoạn cuối có thể còn tới), vẫn cho gõ
    if (!text || busy || checking || finishing) return;
    setFileNotice("");
    setMicNotice("");
    if (dictating) {
      await toggleMic();
      if (VERCEL_DEMO) return;  // đợi end/lỗi rồi người dùng bấm Gửi lại, không tự gửi
    }
    if (VERCEL_DEMO) {
      // bản online không rà soát hồ sơ: chỉ nhận câu hỏi luật công khai/hư cấu
      send(text);
      return;
    }
    setChecking(true);
    const spans = await detectSpans(text);
    setChecking(false);
    if (spans.length) { setReview({ text, spans }); emit("review-shown"); }
    else send(text);
  };

  return (
    <div className={`composer-wrap ${drag ? "drag" : ""}`}
      onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDrag(true); } }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        if (!e.dataTransfer.files.length) return;
        e.preventDefault(); setDrag(false);
        if (VERCEL_DEMO) {
          // bản online: không nhận tệp/hồ sơ, cũng không để trình duyệt mở tệp vừa kéo
          setFileNotice("Bản online không nhận tệp ghi âm hay hồ sơ — hãy gõ câu hỏi luật công khai hoặc hư cấu.");
          return;
        }
        setDropped(Array.from(e.dataTransfer.files)); setVoiceOpen(true);
      }}>
      {!VERCEL_DEMO && (
        <VoiceIntake open={voiceOpen} initialFiles={dropped}
          onClose={() => { setVoiceOpen(false); setDropped([]); }}
          onUseText={(t) => onChange(t)} />
      )}
      {review && (
        <SendReview text={review.text} spans={review.spans} onCancel={() => setReview(null)}
          onSend={(t) => { setReview(null); send(t); }} />
      )}
      <div className="composer">
        {!VERCEL_DEMO && (
          <div className="composer-tools">
            <button className="tool-btn" data-tour="attach" onClick={() => setVoiceOpen(true)}
              aria-label="Đính kèm ghi âm hoặc video" title="Đính kèm tệp ghi âm / video (hoặc kéo thả vào đây)">📎</button>
          </div>
        )}
        <div className="box" data-tour="composer">
          <textarea
            ref={ta}
            value={value}
            placeholder={finishing ? "Đang hoàn tất giọng nói… hãy gõ nếu muốn bổ sung" : dictating ? "Đang nghe… nói tiếp hoặc bấm micro để dừng và gõ tay" : placeholder}
            onChange={(e) => { onChange(e.target.value); cursor.current = e.target.selectionStart; }}
            onSelect={(e) => { cursor.current = (e.target as HTMLTextAreaElement).selectionStart; }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void submit();
              }
            }}
            rows={1}
          />
          {(finishing || partial) && (
            <div className="dictation-partial" aria-live="polite">
              {finishing ? "Đang hoàn tất giọng nói…" : `${partial}…`}
            </div>
          )}
          {micError && <div className="dictation-error">{micError}</div>}
          {micNotice && <div className="dictation-error">{micNotice}</div>}
          {fileNotice && <div className="dictation-error">{fileNotice}</div>}
          {value.trim().length > 0 && !partial && (
            <div className="token-counter">
              {words} từ · ~{estimateTokens(value)} token
            </div>
          )}
        </div>
        <button className={`mic-btn ${dictating ? "on" : ""}`} data-tour="mic" onClick={toggleMic}
          disabled={finishing}
          aria-pressed={dictating} aria-label={dictating ? "Dừng đọc" : "Đọc bằng giọng nói"}
          title={finishing ? "Đang hoàn tất giọng nói" : dictating ? "Dừng (bạn có thể gõ tay rồi bấm lại để nói tiếp)" : "Nói, chữ chạy vào ô"}>
          {dictating ? "■" : "🎙"}
        </button>
        <button className="send" onClick={() => void submit()} disabled={busy || checking || finishing} aria-label="Gửi">
          <IconSend />
        </button>
      </div>
      {!VERCEL_DEMO && (
        <div className="use-uploads">
          <label>
            <input
              type="checkbox"
              checked={useUploads}
              onChange={(e) => {
                setLocalUseUploads(e.target.checked);
                setUseUploads(e.target.checked);
              }}
            />
            Dùng tài liệu đã duyệt (chỉ xử lý trong máy)
          </label>
          {lastAnswerUsedUploads() && (
            <span className="use-uploads-chip">Có dùng tài liệu tải lên — xử lý trong máy</span>
          )}
        </div>
      )}
      <div className="hint">
        {VERCEL_DEMO
          ? "Bản online chỉ nhận câu hỏi luật công khai hoặc hư cấu — không nhập dữ liệu hồ sơ thật. Micro điền chữ bằng nhận dạng của trình duyệt (có thể gửi âm thanh tới dịch vụ của trình duyệt) hoặc bạn gõ tay; thông tin mang tính tham khảo, luôn đối chiếu văn bản gốc được trích dẫn."
          : "Thông tin mang tính tham khảo, luôn đối chiếu văn bản gốc được trích dẫn."}
      </div>
    </div>
  );
}
