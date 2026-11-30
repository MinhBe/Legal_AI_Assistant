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

/** Hạn chờ đọc thân lỗi, chỉ áp cho đường khách công khai (xem readErrorDetail). */
const ERROR_BODY_GRACE_MS = 3000;

/** Đọc `detail` của phản hồi lỗi. Hai đường đọc khác nhau có chủ đích:
    - mặc định (`anonymous` tắt): giữ nguyên cách cũ — chờ trọn thân lỗi, không cắt hạn, nên
      người dùng đăng nhập vẫn thấy đúng lý do máy chủ trả về dù thân lỗi tới muộn;
    - khách công khai (`anonymous` bật): thân lỗi chậm/hỏng/abort chỉ trả "" sau hạn chờ,
      để không mất mã HTTP đã nhận (401/403/429 phải phân biệt được với "quá lâu"). */
function readErrorDetail(
  res: Response,
  signal: AbortSignal | undefined,
  anonymous: boolean,
): Promise<string> {
  if (!anonymous) {
    return res.json().then(
      (json: any) => (typeof json?.detail === "string" ? json.detail : ""),
      () => "",  // không phải JSON: vẫn giữ mã HTTP
    );
  }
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
    const detail = await readErrorDetail(res, signal, opts.anonymous === true);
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
