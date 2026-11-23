"use client";

/* Workspace Khách — Soạn văn bản & Kiểm tra hợp đồng (V5.5, UI-003b5).
   - Bố cục tài liệu của HTML chuẩn: `.doc-layout` hai cột, toolbar TXT nhập/xuất,
     editor văn bản thuần và tab Văn bản/Trợ lý ở màn hẹp.
   - Bản nháp do trang giữ theo từng chế độ (`draft`/`contract`) nên đổi mục/vai rồi
     quay lại vẫn còn; reset của shell xóa. Không ghi nội dung vào storage.
   - Không gọi API lúc mount/đổi vai/nhập/xuất TXT. Chỉ gọi khi bấm "Chọn mẫu",
     "Soạn từ mẫu" hoặc "Rà soát hợp đồng"; request cũ bị hủy khi đổi chế độ/rời màn.
   - Mọi chữ từ máy chủ (tên mẫu, bản soạn, phát hiện, căn cứ) render như text.
   - Gợi ý câu chữ bằng LLM: "Chưa tích hợp", không gọi endpoint cần quyền escalate. */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type ReactNode,
} from "react";

import {
  canGenerateFromTemplate,
  generateFromTemplate,
  listLockedTemplates,
  loadLockedTemplate,
  reviewContract,
  type DocumentBasis,
  type LockedTemplate,
  type LockedTemplateSummary,
  type ReviewResult,
  type TemplateField,
} from "@/lib/data/customerDocuments";

const ICONS = {
  paperclip: [
    "m20 11.5-8.5 8.5a5 5 0 0 1-7-7l9-9a3.4 3.4 0 1 1 4.8 4.8L9 18a1.7 1.7 0 0 1-2.4-2.4l8.5-8.5",
  ],
  download: ["M12 3v12m-5-5 5 5 5-5", "M4 19h16"],
  refresh: ["M20 7v5h-5M4 17v-5h5M5 10a8 8 0 0 1 14-3l1 5M4 12l1 5a8 8 0 0 0 14-3"],
} as const;

function Icon({ paths }: { paths: readonly string[] }) {
  return (
    <svg
      className="v55-doc-icon"
      width={17}
      height={17}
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

type DocMode = "draft" | "contract";
type DocTab = "document" | "assistant";

export interface CustomerDocumentsProps {
  mode: DocMode;
  /** Bản nháp của đúng chế độ, do trang giữ trong phiên. */
  draft: string;
  onDraftChange: (next: string) => void;
}

/* Khung tài liệu dùng chung cho hai chế độ: đúng bố cục V5.5 và chỉ nhận slot nội dung. */
function DocumentFrame({
  mode,
  tab,
  onTabChange,
  sidebar,
  draft,
  onDraftChange,
  onImport,
  onExport,
  onReset,
  result,
}: {
  mode: DocMode;
  tab: DocTab;
  onTabChange: (next: DocTab) => void;
  sidebar: ReactNode;
  draft: string;
  onDraftChange: (next: string) => void;
  onImport: (file: File) => void;
  onExport: () => void;
  onReset: () => void;
  result: ReactNode;
}) {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const isReview = mode === "contract";

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) onImport(file);
    event.target.value = ""; // chọn lại đúng tệp vẫn kích hoạt
  };

  return (
    <div className="v55-doc-content">
      <div className="v55-doc-wrap">
        <div className="v55-doc-page-head">
          <div>
            <h1>{isReview ? "Kiểm tra hợp đồng" : "Soạn văn bản"}</h1>
            <p>
              {isReview
                ? "Mở tài liệu để kiểm tra, ghi chú và chỉnh sửa bản nháp."
                : "Soạn trực tiếp, chỉnh sửa nội dung và xuất bản nháp."}
            </p>
          </div>
          <span className="v55-doc-tag">Văn bản đang làm việc</span>
        </div>

        <div className="v55-doc-tabbar" role="tablist" aria-label="Khung tài liệu">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "document"}
            className={`v55-ghost-button${tab === "document" ? " active" : ""}`}
            onClick={() => onTabChange("document")}
          >
            Văn bản
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "assistant"}
            className={`v55-ghost-button${tab === "assistant" ? " active" : ""}`}
            onClick={() => onTabChange("assistant")}
          >
            Trợ lý
          </button>
        </div>

        <div className="v55-doc-layout">
          <aside
            className={`v55-doc-sidebar${tab === "assistant" ? " v55-doc-mobile-visible" : ""}`}
          >
            {sidebar}
          </aside>

          <section
            className={`v55-doc-preview${tab === "assistant" ? " v55-doc-mobile-hidden" : ""}`}
          >
            <div className="v55-doc-actions">
              <input
                ref={fileRef}
                className="v55-doc-file-input"
                type="file"
                accept=".txt,.md,text/plain"
                onChange={handleFile}
                aria-hidden="true"
                tabIndex={-1}
              />
              <button
                type="button"
                className="v55-ghost-button"
                onClick={() => fileRef.current?.click()}
              >
                <Icon paths={ICONS.paperclip} /> Mở tệp TXT
              </button>
              <button type="button" className="v55-ghost-button" onClick={onExport}>
                <Icon paths={ICONS.download} /> Xuất TXT
              </button>
              <button type="button" className="v55-ghost-button" onClick={onReset}>
                <Icon paths={ICONS.refresh} /> Khôi phục
              </button>
            </div>

            <textarea
              className="v55-doc-editor"
              value={draft}
              onChange={(event) => onDraftChange(event.target.value)}
              spellCheck
              aria-label="Trình soạn thảo tài liệu"
              placeholder="Nhập nội dung hoặc mở tệp TXT để bắt đầu…"
            />

            {result}
          </section>
        </div>
      </div>
    </div>
  );
}

/* Đọc tệp TXT phía trình duyệt: chỉ chữ thuần, không gọi máy chủ. */
async function readTextFile(file: File): Promise<string | null> {
  try {
    return await file.text();
  } catch {
    return null;
  }
}

/* Tải tệp .txt về máy từ đúng nội dung editor; không gọi máy chủ. */
function downloadText(text: string) {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "van-ban-lawvn.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function BasisList({ items }: { items: DocumentBasis[] }) {
  if (items.length === 0) return null;
  return (
    <ul className="v55-doc-basis">
      {items.map((item, index) => (
        <li key={`${item.label}-${index}`}>{item.label}</li>
      ))}
    </ul>
  );
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: TemplateField;
  value: string;
  onChange: (next: string) => void;
}) {
  const id = `v55-doc-field-${field.name}`;
  const common = {
    id,
    value,
    required: field.required,
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      onChange(event.target.value),
  };
  return (
    <div className="v55-doc-field">
      <label htmlFor={id}>
        {field.label}
        {field.required ? " *" : ""}
      </label>
      {field.type === "long_text" ? (
        <textarea {...common} rows={4} />
      ) : (
        <input
          {...common}
          type={field.type === "date" ? "date" : "text"}
          inputMode={
            field.type === "money" || field.type === "number" ? "decimal" : undefined
          }
        />
      )}
    </div>
  );
}

function DraftPane({
  draft,
  onDraftChange,
}: {
  draft: string;
  onDraftChange: (next: string) => void;
}) {
  const [tab, setTab] = useState<DocTab>("document");
  const [summaries, setSummaries] = useState<LockedTemplateSummary[] | null>(null);
  const [listState, setListState] = useState<"idle" | "loading">("idle");
  const [listError, setListError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [template, setTemplate] = useState<LockedTemplate | null>(null);
  const [detailState, setDetailState] = useState<"idle" | "loading">("idle");
  const [detailError, setDetailError] = useState<string | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [genState, setGenState] = useState<"idle" | "loading">("idle");
  const [genError, setGenError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<string[]>([]);
  const [basis, setBasis] = useState<DocumentBasis[]>([]);
  const [generatedVersion, setGeneratedVersion] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);

  /* Một nguồn quyết định duy nhất cho nút "Soạn từ mẫu": chỉ soạn khi đã mở được mẫu đã
     khóa và không có lần tải mẫu nào đang chờ. Nút dùng giá trị này cho `disabled`, hàm
     soạn chặn bằng chính nó — nên trong lúc "Tải lại mẫu" còn chờ thì không có POST,
     kể cả khi nút bị kích hoạt bằng bàn phím. */
  const canGenerate = canGenerateFromTemplate({
    hasTemplate: template !== null,
    listLoading: listState === "loading",
    detailLoading: detailState === "loading",
    generating: genState === "loading",
  });

  /* Rời màn/đổi chế độ: hủy request đang chờ; kết quả muộn bị bỏ qua. */
  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  /* Hủy mọi việc đang chờ: trả cả ba nút (tải danh sách, mở mẫu, soạn) về trạng thái
     nghỉ ngay, để không nút nào kẹt ở "Đang…" khi người dùng đổi/tải lại mẫu giữa
     chừng. Request mới gọi hàm này trước rồi mới bật lại trạng thái tải của nó. */
  const cancelPending = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    busyRef.current = false;
    setGenState("idle");
    setListState("idle");
    setDetailState("idle");
  }, []);

  /* Chỉ hủy bản soạn đang chờ (nếu có): dùng khi người dùng vừa xóa bản nháp hoặc
     vừa mở tệp, để phản hồi soạn về sau không điền lại nội dung họ vừa thay. */
  const cancelGenerate = useCallback(() => {
    if (!busyRef.current) return;
    abortRef.current?.abort();
    abortRef.current = null;
    busyRef.current = false;
    setGenState("idle");
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    cancelPending();
    const controller = new AbortController();
    abortRef.current = controller;
    setDetailState("loading");
    setDetailError(null);
    setTemplate(null);
    setValues({});
    setBasis([]);
    setFieldErrors([]);
    setGeneratedVersion(null);
    const result = await loadLockedTemplate(id, controller.signal);
    if (result.status === "cancelled") {
      // Chỉ mở lại trạng thái nghỉ nếu không có yêu cầu mới hơn đang chờ.
      if (abortRef.current === controller) setDetailState("idle");
      return;
    }
    setDetailState("idle");
    if (result.status === "error") {
      setDetailError(result.message);
      return;
    }
    setTemplate(result.data);
    setValues(
      Object.fromEntries(result.data.fields.map((field) => [field.name, ""])),
    );
  }, [cancelPending]);

  const loadTemplates = useCallback(async () => {
    cancelPending();
    const controller = new AbortController();
    abortRef.current = controller;
    setListState("loading");
    setListError(null);
    setNotice(null);
    const result = await listLockedTemplates(controller.signal);
    if (result.status === "cancelled") {
      if (abortRef.current === controller) setListState("idle");
      return;
    }
    setListState("idle");
    if (result.status === "error") {
      setListError(result.message);
      return;
    }
    setSummaries(result.data);
    if (result.data.length === 0) {
      setSelectedId("");
      setTemplate(null);
      return;
    }
    setSelectedId(result.data[0].id);
    await loadDetail(result.data[0].id);
  }, [cancelPending, loadDetail]);

  const generate = useCallback(async () => {
    // Chặn một cửa duy nhất: đang tải mẫu (danh sách/chi tiết), đang soạn, hoặc chưa có
    // mẫu. Nút cũng disabled theo đúng `canGenerate`, nên không có POST khi "Tải lại
    // mẫu" còn chờ — kể cả khi kích hoạt bằng bàn phím.
    if (!template || !canGenerate || busyRef.current) return;
    busyRef.current = true;
    // Không hủy lời gọi tải mẫu nào ở đây: `canGenerate` đã bảo đảm chúng đã xong. Chỉ
    // `cancelPending` được hủy request, và nó luôn trả cả ba trạng thái về nghỉ nên
    // không nút nào kẹt ở "Đang…" (lỗi Reviewer nêu ở UI-003b5 vòng 2).
    const controller = new AbortController();
    abortRef.current = controller;
    setGenState("loading");
    setGenError(null);
    setFieldErrors([]);
    const result = await generateFromTemplate(
      { templateId: template.id, version: template.version, values },
      controller.signal,
    );
    busyRef.current = false;
    if (result.status === "cancelled") {
      // Bị hủy (đổi mẫu/rời màn): nút phải trở lại bấm được, không giữ "Đang soạn…".
      setGenState("idle");
      return;
    }
    setGenState("idle");
    if (result.status === "error") {
      // ok:false / lỗi máy chủ: chỉ báo, không ghi đè bản nháp như đã soạn xong.
      setGenError(result.message);
      setFieldErrors(result.fieldErrors ?? []);
      return;
    }
    onDraftChange(result.data.text);
    setBasis(result.data.basis);
    setGeneratedVersion(result.data.version);
  }, [canGenerate, onDraftChange, template, values]);

  const importFile = useCallback(
    async (file: File) => {
      const content = await readTextFile(file);
      if (content === null) {
        setNotice("Không đọc được tệp TXT này. Bạn thử tệp khác.");
        return;
      }
      if (!content.trim()) {
        setNotice("Tệp không có nội dung để nhập.");
        return;
      }
      // Tệp người dùng vừa mở thắng phản hồi soạn còn chờ.
      cancelGenerate();
      onDraftChange(content);
      setBasis([]);
      setFieldErrors([]);
      setGenError(null);
      setGeneratedVersion(null);
      setNotice(`Đã mở ${file.name} vào trình soạn thảo.`);
    },
    [cancelGenerate, onDraftChange],
  );

  const exportFile = useCallback(() => {
    if (!draft.trim()) {
      setNotice("Chưa có nội dung để xuất.");
      return;
    }
    downloadText(draft);
    setNotice("Đã xuất bản nháp thành tệp TXT.");
  }, [draft]);

  const resetDoc = useCallback(() => {
    if (!window.confirm("Khôi phục bản nháp trống?")) return;
    // Hủy bản soạn đang chờ: phản hồi về sau không được điền lại bản vừa xóa.
    cancelGenerate();
    onDraftChange("");
    setBasis([]);
    setFieldErrors([]);
    setGenError(null);
    setGeneratedVersion(null);
    setNotice(null);
  }, [cancelGenerate, onDraftChange]);

  const suggest = useCallback(() => {
    setNotice("Chưa tích hợp: gợi ý câu chữ bằng AI trong bản demo này.");
  }, []);

  const sidebar = (
    <>
      <div className="v55-doc-card">
        <h2>Soạn văn bản</h2>
        <p className="v55-doc-hint">
          Chọn một mẫu đã khóa, điền các trường rồi soạn. Chỉ dùng dữ liệu giả lập cho
          bản demo; bản nháp chỉ nằm trong phiên này.
        </p>
        <button
          type="button"
          className="v55-action-button"
          onClick={() => void loadTemplates()}
          disabled={listState === "loading"}
        >
          {listState === "loading"
            ? "Đang tải mẫu…"
            : summaries
              ? "Tải lại mẫu"
              : "Chọn mẫu"}
        </button>

        {listError && (
          <div className="v55-doc-error" role="alert">
            <p>{listError}</p>
            <button
              type="button"
              className="v55-ghost-button"
              onClick={() => void loadTemplates()}
            >
              Thử lại
            </button>
          </div>
        )}

        {summaries && summaries.length === 0 && (
          <p className="v55-doc-muted">Chưa có mẫu đã khóa để soạn.</p>
        )}

        {summaries && summaries.length > 0 && (
          <div className="v55-doc-field">
            <label htmlFor="v55-doc-template">Mẫu đã khóa</label>
            <select
              id="v55-doc-template"
              value={selectedId}
              disabled={detailState === "loading"}
              onChange={(event) => {
                setSelectedId(event.target.value);
                void loadDetail(event.target.value);
              }}
            >
              {summaries.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        )}

        {detailState === "loading" && <p className="v55-doc-muted">Đang mở mẫu…</p>}

        {detailError && (
          <div className="v55-doc-error" role="alert">
            <p>{detailError}</p>
            {selectedId && (
              <button
                type="button"
                className="v55-ghost-button"
                onClick={() => void loadDetail(selectedId)}
              >
                Thử lại
              </button>
            )}
          </div>
        )}

        {template && (
          <>
            <p className="v55-doc-muted">
              {template.name} · phiên bản {template.version} đã khóa
            </p>
            {template.fields.length === 0 && (
              <p className="v55-doc-muted">Mẫu không có trường cần điền.</p>
            )}
            {template.fields.map((field) => (
              <FieldInput
                key={field.name}
                field={field}
                value={values[field.name] ?? ""}
                onChange={(next) =>
                  setValues((prev) => ({ ...prev, [field.name]: next }))
                }
              />
            ))}
            <button
              type="button"
              className="v55-action-button"
              onClick={() => void generate()}
              disabled={!canGenerate}
            >
              {genState === "loading" ? "Đang soạn…" : "Soạn từ mẫu"}
            </button>

            {genError && (
              <div className="v55-doc-error" role="alert">
                <p>{genError}</p>
                <button
                  type="button"
                  className="v55-ghost-button"
                  onClick={() => void generate()}
                >
                  Thử lại
                </button>
              </div>
            )}
            {fieldErrors.length > 0 && (
              <ul className="v55-doc-errors">
                {fieldErrors.map((message, index) => (
                  <li key={`${message}-${index}`}>{message}</li>
                ))}
              </ul>
            )}
          </>
        )}

        <button type="button" className="v55-ghost-button" onClick={suggest}>
          Gợi ý câu chữ · Chưa tích hợp
        </button>
      </div>

      <div className="v55-doc-notice">
        Bản demo dùng nội dung giả lập: chỉ nhập dữ liệu mẫu vào các trường, không nhập
        thông tin hay hợp đồng thật. Mẫu và kết quả do máy chủ thử nghiệm trả về; bản
        nháp cần được kiểm tra trước khi dùng.
      </div>

      {notice && (
        <p className="v55-doc-notice" role="status">
          {notice}
        </p>
      )}
    </>
  );

  const result = (
    <>
      {generatedVersion !== null && (
        <div className="v55-doc-result" aria-live="polite">
          <h2>Bản nháp từ mẫu</h2>
          <p className="v55-doc-muted">
            Soạn từ phiên bản {generatedVersion} đã khóa. Nội dung là bản nháp, cần
            kiểm tra trước khi dùng.
          </p>
          {basis.length > 0 ? (
            <>
              <h3>Căn cứ</h3>
              <BasisList items={basis} />
            </>
          ) : (
            <p className="v55-doc-muted">Máy chủ không trả về căn cứ cho mẫu này.</p>
          )}
        </div>
      )}
    </>
  );

  return (
    <DocumentFrame
      mode="draft"
      tab={tab}
      onTabChange={setTab}
      sidebar={sidebar}
      draft={draft}
      onDraftChange={onDraftChange}
      onImport={(file) => void importFile(file)}
      onExport={exportFile}
      onReset={resetDoc}
      result={result}
    />
  );
}

const VERDICT_LABEL: Record<ReviewResult["verdict"], string> = {
  ok: "Không thấy vấn đề",
  review: "Cần sửa vài điểm",
  risky: "Có điều khoản trái luật",
};

const SEVERITY_LABEL = {
  high: "Trái luật",
  medium: "Cần sửa",
  low: "Lưu ý",
} as const;

const MIN_REVIEW_CHARS = 20;
const MAX_REVIEW_CHARS = 60_000;

/** Kết quả rà soát gắn với đúng văn bản và ngày đã gửi, để phát hiện kết quả cũ. */
type ReviewSnapshot = {
  data: ReviewResult;
  text: string;
  asOf: string | null;
};

function formatAsOf(value: string): string {
  const parts = value.split("-");
  return parts.length === 3 ? parts.reverse().join("/") : value;
}

function ContractPane({
  draft,
  onDraftChange,
}: {
  draft: string;
  onDraftChange: (next: string) => void;
}) {
  const [tab, setTab] = useState<DocTab>("document");
  const [asOf, setAsOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReviewSnapshot | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const busyRef = useRef(false);

  /* Rời màn/đổi chế độ: hủy request và bỏ kết quả muộn. */
  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  const chars = draft.length;
  const enoughText = draft.trim().length >= MIN_REVIEW_CHARS;
  const tooLong = chars > MAX_REVIEW_CHARS;
  const canReview = enoughText && !tooLong && !busy;

  const runReview = useCallback(async () => {
    if (busyRef.current) return; // chặn gửi trùng
    if (draft.trim().length < MIN_REVIEW_CHARS || draft.length > MAX_REVIEW_CHARS) return;
    // Chụp lại đúng văn bản/ngày đang gửi: kết quả về sau chỉ thuộc bản chụp này.
    const sentText = draft;
    const sentAsOf = asOf || null;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const outcome = await reviewContract({ text: sentText, asOf: sentAsOf }, controller.signal);
    busyRef.current = false;
    setBusy(false);
    if (outcome.status === "cancelled") return;
    if (outcome.status === "error") {
      setError(outcome.message);
      return;
    }
    setResult({ data: outcome.data, text: sentText, asOf: sentAsOf });
  }, [asOf, draft]);

  const importFile = useCallback(
    async (file: File) => {
      const content = await readTextFile(file);
      if (content === null) {
        setNotice("Không đọc được tệp TXT này. Bạn thử tệp khác.");
        return;
      }
      if (!content.trim()) {
        setNotice("Tệp không có nội dung để nhập.");
        return;
      }
      onDraftChange(content);
      setResult(null);
      setError(null);
      setNotice(`Đã mở ${file.name} vào trình soạn thảo.`);
    },
    [onDraftChange],
  );

  const exportFile = useCallback(() => {
    if (!draft.trim()) {
      setNotice("Chưa có nội dung để xuất.");
      return;
    }
    downloadText(draft);
    setNotice("Đã xuất văn bản thành tệp TXT.");
  }, [draft]);

  const resetDoc = useCallback(() => {
    if (!window.confirm("Khôi phục bản nháp trống?")) return;
    // Hủy lần rà soát đang chờ để kết quả cũ không hiện lại trên bản đã xóa.
    abortRef.current?.abort();
    busyRef.current = false;
    setBusy(false);
    onDraftChange("");
    setResult(null);
    setError(null);
    setNotice(null);
  }, [onDraftChange]);

  const sidebar = (
    <>
      <div className="v55-doc-card">
        <h2>Kiểm tra hợp đồng</h2>
        <p className="v55-doc-hint">
          Dán hợp đồng giả lập vào khung văn bản, chọn ngày áp dụng nếu cần rồi rà soát.
          Nội dung không được lưu lại.
        </p>

        <div className="v55-doc-field">
          <label htmlFor="v55-doc-asof">Ngày áp dụng</label>
          <input
            id="v55-doc-asof"
            type="date"
            value={asOf}
            onChange={(event) => setAsOf(event.target.value)}
          />
        </div>

        <button
          type="button"
          className="v55-action-button"
          onClick={() => void runReview()}
          disabled={!canReview}
        >
          {busy ? "Đang rà soát…" : "Rà soát hợp đồng"}
        </button>

        <p className={`v55-doc-muted${tooLong ? " v55-doc-error-text" : ""}`}>
          {chars}/60.000 ký tự
          {!enoughText && chars > 0 ? ` · cần ít nhất ${MIN_REVIEW_CHARS} ký tự` : ""}
          {tooLong ? " · vượt quá giới hạn" : ""}
        </p>

        {error && (
          <div className="v55-doc-error" role="alert">
            <p>{error}</p>
            <button
              type="button"
              className="v55-ghost-button"
              onClick={() => void runReview()}
              disabled={!canReview}
            >
              Thử lại
            </button>
          </div>
        )}
      </div>

      <div className="v55-doc-notice">
        Bản demo dùng nội dung giả lập: chỉ dán văn bản mẫu, không gửi hợp đồng hay
        thông tin thật. Kết quả do máy chủ thử nghiệm trả về từ văn bản bạn dán; đây là
        bản nháp cần kiểm tra, không phải tư vấn đã được duyệt.
      </div>

      {notice && (
        <p className="v55-doc-notice" role="status">
          {notice}
        </p>
      )}
    </>
  );

  const staleResult =
    result !== null && (result.text !== draft || result.asOf !== (asOf || null));

  const resultView = result && (
    <section className="v55-doc-result" aria-live="polite">
      {staleResult && (
        <p className="v55-doc-stale" role="alert">
          Văn bản hoặc ngày áp dụng đã thay đổi sau lần rà soát này. Kết quả bên dưới
          thuộc bản trước — bạn rà soát lại để có kết luận đúng bản đang sửa.
        </p>
      )}
      <h2>{VERDICT_LABEL[result.data.verdict]}</h2>
      <p>
        {result.data.asOf ? `Áp dụng tại ngày ${formatAsOf(result.data.asOf)}: ` : ""}
        {result.data.counts.high ?? 0} điểm trái luật, {result.data.counts.medium ?? 0} điểm cần
        sửa, {result.data.counts.low ?? 0} lưu ý.
      </p>

      {result.data.findings.length === 0 ? (
        <p className="v55-doc-muted">Máy chủ không trả về phát hiện chi tiết.</p>
      ) : (
        <ol>
          {result.data.findings.map((finding, index) => (
            <li key={`${finding.rule}-${index}`}>
              <span className={`v55-doc-sev ${finding.severity}`}>
                {SEVERITY_LABEL[finding.severity]}
              </span>
              {finding.clause !== null && <> · Điều {finding.clause} của hợp đồng</>}
              {finding.message && <div>{finding.message}</div>}
              {finding.quote && <blockquote>“{finding.quote}”</blockquote>}
              {finding.suggestion && <div>Đề xuất: {finding.suggestion}</div>}
              {finding.basis.length > 0 && (
                <div className="v55-doc-muted">
                  Căn cứ: {finding.basis.map((item) => item.label).join("; ")}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      {result.data.note && <p className="v55-doc-muted">{result.data.note}</p>}
      <p className="v55-doc-muted">
        Kết quả là bản nháp cần kiểm tra; không phải tư vấn đã được duyệt.
      </p>
    </section>
  );

  return (
    <DocumentFrame
      mode="contract"
      tab={tab}
      onTabChange={setTab}
      sidebar={sidebar}
      draft={draft}
      onDraftChange={onDraftChange}
      onImport={(file) => void importFile(file)}
      onExport={exportFile}
      onReset={resetDoc}
      result={resultView}
    />
  );
}

export default function CustomerDocuments(props: CustomerDocumentsProps) {
  return props.mode === "draft" ? (
    <DraftPane draft={props.draft} onDraftChange={props.onDraftChange} />
  ) : (
    <ContractPane draft={props.draft} onDraftChange={props.onDraftChange} />
  );
}
