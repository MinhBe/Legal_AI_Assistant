// Đọc SSE từ một POST request bằng fetch + ReadableStream.
// Mỗi sự kiện: dòng "event: <type>" và "data: <json>", ngăn nhau bằng dòng trống.

import { apiFetch, type ApiOptions } from "@/lib/api";

export type SSEHandler = (event: string, data: any) => void;

/** Lời gọi chat hỏng trước khi có luồng: giữ mã HTTP để bên gọi phân loại lỗi. */
export class ChatStreamError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ChatStreamError";
    this.status = status;
  }
}

/** Chờ tối đa ngần này để đọc {"detail": ...} của phản hồi lỗi trước khi bỏ qua phần thân. */
const ERROR_BODY_GRACE_MS = 3000;

/** Đọc `detail` của phản hồi lỗi; body chậm/hỏng/abort thì trả "" để không mất mã HTTP. */
function readErrorDetail(res: Response, signal?: AbortSignal): Promise<string> {
  return new Promise((resolve) => {
    if (signal?.aborted) return resolve("");
    let timer: ReturnType<typeof setTimeout> | null = null;
    let done = false;
    const finish = (detail: string) => {
      if (done) return;
      done = true;
      if (timer) clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
      resolve(detail);
    };
    const onAbort = () => finish("");
    timer = setTimeout(() => finish(""), ERROR_BODY_GRACE_MS);
    signal?.addEventListener("abort", onAbort, { once: true });
    res.json().then(
      (json: any) => finish(typeof json?.detail === "string" ? json.detail : ""),
      () => finish(""),
    );
  });
}

export async function streamChat(
  apiBase: string,
  body: Record<string, unknown>,
  onEvent: SSEHandler,
  signal?: AbortSignal,
  opts: ApiOptions = {},
): Promise<void> {
  const res = await apiFetch(`${apiBase}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  }, opts);
  if (!res.ok || !res.body) {
    // 429/401: máy chủ trả {"detail": ...} — chuyển nguyên văn để chat hiện đúng lý do.
    // Không để việc chờ thân lỗi che mất mã HTTP đã nhận: hết thời gian chờ thì vẫn ném lỗi mang status.
    const detail = await readErrorDetail(res, signal);
    throw new ChatStreamError(detail || `Chat request failed: ${res.status}`, res.status);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);

      let event = "message";
      const dataLines: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (dataLines.length) {
        const raw = dataLines.join("\n");
        // chỉ bắt lỗi JSON: lỗi ném từ onEvent (vd. /demo dừng luồng) phải đi ra ngoài
        let data: unknown;
        try { data = JSON.parse(raw); } catch { data = raw; }
        onEvent(event, data);
      }
    }
  }
}
