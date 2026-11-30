/* Adapter tài liệu của workspace Khách (UI-003b5).

Hai đường nghiệp vụ có thật, đi qua apiFetch với `anonymous: true` (chỉ X-Client-Id,
không Authorization, không cookie phiên):
- Soạn từ mẫu: GET danh sách mẫu `status=locked` → GET chi tiết → chọn đúng phiên bản
  khớp `locked_version` và `locked: true` → POST generate `{ values, version }`.
- Rà hợp đồng: POST `/api/contract/review` với `{ text, as_of }`.

Không có fetch riêng, không đọc/ghi storage, không React. Mọi giá trị trả về hoặc là dữ
liệu thật của máy chủ, hoặc là lỗi tiếng Việt — không bao giờ tự sinh văn bản/kết luận
khi máy chủ im lặng, lỗi, hay trả `ok: false`. Tên mẫu, nội dung và căn cứ là văn bản
thuần để lớp hiển thị render như text.
*/

import { apiFetch } from "@/lib/api";

export type TemplateFieldType = "text" | "date" | "money" | "number" | "long_text";

export type TemplateField = {
  name: string;
  label: string;
  type: TemplateFieldType;
  required: boolean;
};

/** Mục trong danh sách mẫu: chỉ tên + phiên bản đã khóa, không lộ metadata nội bộ. */
export type LockedTemplateSummary = {
  id: string;
  name: string;
  version: number;
};

/** Mẫu đã mở: chỉ tên và các trường của phiên bản đã khóa. */
export type LockedTemplate = {
  id: string;
  name: string;
  version: number;
  fields: TemplateField[];
};

/** Căn cứ nguyên dạng từ máy chủ, kèm `label` đã chuẩn hóa để hiển thị. */
export type DocumentBasis = Record<string, unknown> & { label: string };

export type GeneratedDraft = {
  text: string;
  version: number;
  basis: DocumentBasis[];
  asOf: string | null;
};

export type ReviewFinding = {
  rule: string;
  severity: "high" | "medium" | "low";
  clause: number | null;
  message: string;
  suggestion: string;
  quote: string;
  basis: DocumentBasis[];
};

export type ReviewVerdict = "ok" | "review" | "risky";

export type ReviewResult = {
  verdict: ReviewVerdict;
  counts: Record<string, number>;
  findings: ReviewFinding[];
  note: string;
  asOf: string;
};

/* Quyết định duy nhất cho nút "Soạn từ mẫu": chỉ soạn khi đã mở được một mẫu đã khóa,
   không có lần tải mẫu nào đang chờ (danh sách hoặc chi tiết) và không có lần soạn nào
   đang chạy. Component dùng đúng hàm này cho cả `disabled` của nút lẫn cửa chặn trước khi
   gọi `generateFromTemplate`, nên trong lúc "Tải lại mẫu" còn chờ thì không có POST —
   kể cả khi nút bị kích hoạt bằng bàn phím. Hàm thuần (không React, không DOM) để test
   Node khoá được hành vi hồi quy. */
export function canGenerateFromTemplate(state: {
  hasTemplate: boolean;
  listLoading: boolean;
  detailLoading: boolean;
  generating: boolean;
}): boolean {
  return (
    state.hasTemplate && !state.listLoading && !state.detailLoading && !state.generating
  );
}

export type DocumentsResult<T> =
  | { status: "ok"; data: T }
  | { status: "error"; message: string; retryable: boolean; fieldErrors?: string[] }
  | { status: "cancelled" };

/* Thông báo tiếng Việt; không chứa nguyên văn lỗi nội bộ của máy chủ. */
const MESSAGES = {
  network: "Không kết nối được máy chủ. Bạn thử lại.",
  server: "Máy chủ chưa sẵn sàng. Bạn thử lại.",
  denied: "Máy chủ từ chối yêu cầu này. Bạn thử lại sau.",
  quota: "Bạn đã dùng hết lượt gọi hôm nay. Bạn quay lại sau.",
  badResponse: "Máy chủ trả về dữ liệu chưa đúng. Bạn thử lại.",
  noLockedVersion: "Mẫu này chưa có phiên bản đã khóa để soạn.",
  generateRejected: "Chưa soạn được từ mẫu. Kiểm tra các trường được báo.",
  tooShort: "Cần ít nhất 20 ký tự để rà soát.",
  tooLong: "Vượt quá 60.000 ký tự; hãy rút bớt văn bản.",
} as const;

const FIELD_TYPES: TemplateFieldType[] = ["text", "date", "money", "number", "long_text"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function isAbort(error: unknown): boolean {
  return !!error && typeof error === "object" && (error as { name?: string }).name === "AbortError";
}

/** Lỗi HTTP đã phân loại; 4xx có `detail` tiếng Việt thì giữ, còn lại thông báo chung. */
async function httpError(
  res: Response,
  fallback: string,
): Promise<{ status: "error"; message: string; retryable: boolean }> {
  if (res.status === 401 || res.status === 403) {
    return { status: "error", message: MESSAGES.denied, retryable: true };
  }
  if (res.status === 429) {
    return { status: "error", message: MESSAGES.quota, retryable: true };
  }
  if (res.status === 400 || res.status === 422) {
    try {
      const body: unknown = await res.json();
      const detail = isRecord(body) ? asString(body.detail) : "";
      if (detail.trim()) {
        return { status: "error", message: detail.slice(0, 240), retryable: false };
      }
    } catch {
      /* thân lỗi không đọc được: dùng thông báo chung */
    }
    return { status: "error", message: fallback, retryable: false };
  }
  return {
    status: "error",
    message: res.status >= 500 ? MESSAGES.server : fallback,
    retryable: res.status >= 500,
  };
}

/** Đọc JSON; thân rỗng/hỏng trả null để bên gọi báo lỗi thay vì đoán. */
async function readJson(res: Response): Promise<unknown> {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

/** Một trường của phiên bản khóa: chỉ name/label/type/required, không metadata nội bộ. */
function parseField(raw: unknown): TemplateField | null {
  if (!isRecord(raw)) return null;
  const name = asString(raw.name).trim();
  if (!name) return null;
  const label = asString(raw.label).trim() || name;
  const rawType = asString(raw.type);
  const type = (FIELD_TYPES as string[]).includes(rawType)
    ? (rawType as TemplateFieldType)
    : "text";
  return { name, label, type, required: raw.required === true };
}

/** Căn cứ nguyên dạng + nhãn hiển thị; không thêm kết luận nào. */
function parseBasis(raw: unknown): DocumentBasis[] {
  if (!Array.isArray(raw)) return [];
  const out: DocumentBasis[] = [];
  for (const item of raw) {
    if (!isRecord(item)) continue;
    const label =
      asString(item.display).trim() ||
      asString(item.label).trim() ||
      asString(item.node_id).trim() ||
      asString(item.doc_id).trim();
    if (!label) continue;
    out.push({ ...item, label });
  }
  return out;
}

/** GET danh sách mẫu đã khóa; chỉ trả mục `status: "locked"` có `locked_version`. */
export async function listLockedTemplates(
  signal?: AbortSignal,
): Promise<DocumentsResult<LockedTemplateSummary[]>> {
  let res: Response;
  try {
    res = await apiFetch(
      "/api/docgen/templates?status=locked",
      { signal },
      { anonymous: true },
    );
  } catch (error) {
    if (isAbort(error)) return { status: "cancelled" };
    return { status: "error", message: MESSAGES.network, retryable: true };
  }
  if (!res.ok) return httpError(res, MESSAGES.badResponse);

  const body = await readJson(res);
  if (!isRecord(body) || !Array.isArray(body.templates)) {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  const templates: LockedTemplateSummary[] = [];
  for (const raw of body.templates) {
    if (!isRecord(raw)) continue;
    if (asString(raw.status) !== "locked") continue;
    if (typeof raw.locked_version !== "number" || !Number.isInteger(raw.locked_version)) continue;
    const id = asString(raw.id).trim();
    const name = asString(raw.name).trim();
    if (!id || !name) continue;
    templates.push({ id, name, version: raw.locked_version });
  }
  return { status: "ok", data: templates };
}

/** GET chi tiết mẫu; chỉ nhận phiên bản khớp `locked_version` và `locked: true`. */
export async function loadLockedTemplate(
  templateId: string,
  signal?: AbortSignal,
): Promise<DocumentsResult<LockedTemplate>> {
  let res: Response;
  try {
    res = await apiFetch(
      `/api/docgen/templates/${encodeURIComponent(templateId)}`,
      { signal },
      { anonymous: true },
    );
  } catch (error) {
    if (isAbort(error)) return { status: "cancelled" };
    return { status: "error", message: MESSAGES.network, retryable: true };
  }
  if (!res.ok) return httpError(res, MESSAGES.badResponse);

  const body = await readJson(res);
  if (!isRecord(body) || !Array.isArray(body.versions)) {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  const lockedVersion = body.locked_version;
  if (typeof lockedVersion !== "number" || !Number.isInteger(lockedVersion)) {
    return { status: "error", message: MESSAGES.noLockedVersion, retryable: false };
  }
  const version = body.versions.find(
    (raw): raw is Record<string, unknown> =>
      isRecord(raw) && raw.version === lockedVersion && raw.locked === true,
  );
  if (!version || !Array.isArray(version.fields)) {
    return { status: "error", message: MESSAGES.noLockedVersion, retryable: false };
  }
  const fields: TemplateField[] = [];
  for (const raw of version.fields) {
    const field = parseField(raw);
    if (field) fields.push(field);
  }
  return {
    status: "ok",
    data: {
      id: templateId,
      name: asString(body.name).trim() || templateId,
      version: lockedVersion,
      fields,
    },
  };
}

/** POST generate từ đúng phiên bản khóa; `ok: false` chỉ trả lỗi trường, không trả text. */
export async function generateFromTemplate(
  input: { templateId: string; version: number; values: Record<string, string> },
  signal?: AbortSignal,
): Promise<DocumentsResult<GeneratedDraft>> {
  let res: Response;
  try {
    res = await apiFetch(
      `/api/docgen/templates/${encodeURIComponent(input.templateId)}/generate`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values: input.values, version: input.version }),
        signal,
      },
      { anonymous: true },
    );
  } catch (error) {
    if (isAbort(error)) return { status: "cancelled" };
    return { status: "error", message: MESSAGES.network, retryable: true };
  }
  if (!res.ok) return httpError(res, MESSAGES.server);

  const body = await readJson(res);
  if (!isRecord(body) || typeof body.ok !== "boolean") {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  const fieldErrors = Array.isArray(body.errors)
    ? body.errors.filter((e): e is string => typeof e === "string" && e.trim() !== "")
    : [];
  if (body.ok === false) {
    return {
      status: "error",
      message: MESSAGES.generateRejected,
      retryable: false,
      fieldErrors,
    };
  }
  const text = asString(body.text);
  if (!text.trim()) {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  return {
    status: "ok",
    data: {
      text,
      version: typeof body.version === "number" ? body.version : input.version,
      basis: parseBasis(body.basis),
      asOf: asString(body.as_of) || null,
    },
  };
}

function parseSeverity(value: unknown): ReviewFinding["severity"] {
  return value === "high" || value === "medium" || value === "low" ? value : "low";
}

/** Rà văn bản trong editor; `asOf` là ngày người dùng chọn (yyyy-mm-dd) hoặc null. */
export async function reviewContract(
  input: { text: string; asOf: string | null },
  signal?: AbortSignal,
): Promise<DocumentsResult<ReviewResult>> {
  const text = input.text;
  if (text.trim().length < 20) {
    return { status: "error", message: MESSAGES.tooShort, retryable: false };
  }
  if (text.length > 60_000) {
    return { status: "error", message: MESSAGES.tooLong, retryable: false };
  }

  let res: Response;
  try {
    res = await apiFetch(
      "/api/contract/review",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, as_of: input.asOf || null }),
        signal,
      },
      { anonymous: true },
    );
  } catch (error) {
    if (isAbort(error)) return { status: "cancelled" };
    return { status: "error", message: MESSAGES.network, retryable: true };
  }
  if (!res.ok) return httpError(res, MESSAGES.badResponse);

  const body = await readJson(res);
  if (!isRecord(body)) {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  const verdict = body.verdict;
  if (verdict !== "ok" && verdict !== "review" && verdict !== "risky") {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  if (!Array.isArray(body.findings)) {
    return { status: "error", message: MESSAGES.badResponse, retryable: true };
  }
  const findings: ReviewFinding[] = [];
  for (const raw of body.findings) {
    if (!isRecord(raw)) continue;
    findings.push({
      rule: asString(raw.rule),
      severity: parseSeverity(raw.severity),
      clause: typeof raw.clause === "number" ? raw.clause : null,
      message: asString(raw.message),
      suggestion: asString(raw.suggestion),
      quote: asString(raw.quote),
      basis: parseBasis(raw.basis),
    });
  }
  const counts: Record<string, number> = {};
  if (isRecord(body.counts)) {
    for (const [key, value] of Object.entries(body.counts)) {
      if (typeof value === "number") counts[key] = value;
    }
  }
  return {
    status: "ok",
    data: {
      verdict,
      counts,
      findings,
      note: asString(body.note),
      asOf: asString(body.as_of),
    },
  };
}
