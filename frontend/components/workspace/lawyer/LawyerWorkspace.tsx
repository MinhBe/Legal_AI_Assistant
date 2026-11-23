"use client";

/* Workspace Luật sư của preview V5.5 (UI-003c1) — phần đọc.
 *
 * Hai màn `lawyer_queue` và `lawyer_case` dùng chung một snapshot của store
 * hồ sơ mẫu (UI-003a) qua `useSyncExternalStore`; mọi số đếm lấy từ
 * `countCasesByStatus`, không chép số của HTML. Lựa chọn hồ sơ, tab hàng đợi
 * và tab bàn duyệt là state của phiên mount, không ghi store và không persist.
 *
 * Các hành động chưa nối (Lập kế hoạch, Yêu cầu bổ sung, Lưu kế hoạch, Duyệt
 * phương án) giữ đúng vị trí/nhãn V5.5 nhưng chỉ báo "Chưa tích hợp": không
 * dispatch event, không báo thành công. */

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import {
  CASE_STATUS_LABELS,
  CaseQueueItem,
  CaseSummary,
  SourceRefs,
} from "@/components/workspace/shared/CaseParts";
import { countCasesByStatus, type WorkspaceStore } from "@/lib/data/store";
import type { AgentPlan, Case, CaseStatus, PageKey } from "@/lib/data/types";

type QueueFilter = "pending" | "missing" | "done";
type CaseTab = "summary" | "proposal" | "plan" | "history";

const QUEUE_TABS: ReadonlyArray<{ id: QueueFilter; status: CaseStatus }> = [
  { id: "pending", status: "WAITING_REVIEW" },
  { id: "missing", status: "NEEDS_INFO" },
  { id: "done", status: "COMPLETED" },
];

const CASE_TABS: ReadonlyArray<{ id: CaseTab; label: string }> = [
  { id: "summary", label: "Tóm tắt" },
  { id: "proposal", label: "Phương án AI" },
  { id: "plan", label: "Kế hoạch" },
  { id: "history", label: "Lịch sử" },
];

function casesForStatus(cases: readonly Case[], filter: QueueFilter): Case[] {
  const status = QUEUE_TABS.find((tab) => tab.id === filter)?.status;
  return status ? cases.filter((item) => item.status === status) : [];
}

/** Nhãn của nhóm tab, kèm số đếm thật từ snapshot. */
function queueTabLabel(filter: QueueFilter): string {
  if (filter === "pending") return CASE_STATUS_LABELS.WAITING_REVIEW;
  if (filter === "missing") return CASE_STATUS_LABELS.NEEDS_INFO;
  return CASE_STATUS_LABELS.COMPLETED;
}

function lowerFirst(text: string): string {
  return text.charAt(0).toLocaleLowerCase("vi") + text.slice(1);
}

/** Hai phương án mẫu của đúng hồ sơ đang mở.
 *
 * V5.5 chỉ có một hồ sơ nên HTML ghi sẵn hai đề xuất; bản preview mở nhiều hồ sơ
 * nên nội dung phải bám hồ sơ: bước đầu của kế hoạch quyết định việc cần làm
 * trước khi thương lượng, còn phần còn thiếu quyết định việc đã đủ căn cứ để
 * chuyển sang khiếu nại hay chưa. Không thêm dữ kiện ngoài snapshot. */
function buildProposals(
  item: Case,
  plan: AgentPlan | null,
): ReadonlyArray<{ id: string; title: string; detail: string }> {
  const firstStep = plan?.steps[0]?.label ?? item.detail.facts[0] ?? item.topic;
  return [
    {
      id: "negotiate",
      title: "Phương án 1 — Thương lượng trước",
      detail: `Trước khi thương lượng: ${lowerFirst(firstStep)}; dữ kiện của hồ sơ ${item.case_id} phải được đối chiếu bản gốc.`,
    },
    {
      id: "escalate",
      title: "Phương án 2 — Khiếu nại / yêu cầu xử lý",
      detail: `Chỉ xem xét sau khi bổ sung hồ sơ, làm rõ sự kiện và căn cứ pháp lý. Còn thiếu: ${item.detail.missing_info}`,
    },
  ];
}

/** Bước xử lý mẫu của hồ sơ (tiến trình AI → luật sư), giữ như HTML V5.5. */
const PROGRESS_STEPS = [
  { label: "Tiếp nhận", done: true },
  { label: "Tra cứu", done: true },
  { label: "Kiểm tra", done: true },
  { label: "Luật sư", done: false },
];

export default function LawyerWorkspace({
  page,
  store,
  onNavigate,
}: {
  page: PageKey;
  store: WorkspaceStore;
  onNavigate: (page: PageKey) => void;
}) {
  const snapshot = useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
    store.getSnapshot,
  );

  const [filter, setFilter] = useState<QueueFilter>("pending");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [caseTab, setCaseTab] = useState<CaseTab>("proposal");
  const [note, setNote] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const noticeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const counts = countCasesByStatus(snapshot.cases);
  const queueCases = casesForStatus(snapshot.cases, filter);
  // Lựa chọn còn trong nhóm thì giữ; không còn (hoặc chưa chọn) thì lấy hồ sơ
  // đầu của nhóm. Nhóm rỗng ⇒ không có hồ sơ được chọn.
  const selected =
    queueCases.find((item) => item.case_id === selectedCaseId) ?? queueCases[0] ?? null;

  // Bàn duyệt cần một hồ sơ: dùng lựa chọn hiện tại, nếu chưa có thì hồ sơ đầu
  // của nhóm Chờ duyệt như HTML (mở từ sidebar khi chưa chọn).
  const deskCase =
    snapshot.cases.find((item) => item.case_id === selectedCaseId) ??
    snapshot.cases.find((item) => item.status === "WAITING_REVIEW") ??
    snapshot.cases[0] ??
    null;
  const deskCaseId = deskCase?.case_id ?? null;
  const plan = deskCase
    ? snapshot.plans.find((item) => item.case_id === deskCase.case_id) ?? null
    : null;
  const assignee = deskCase
    ? snapshot.assignees.find((item) => item.assignee_id === deskCase.assignee_id) ?? null
    : null;

  useEffect(() => {
    if (noticeTimerRef.current) {
      clearTimeout(noticeTimerRef.current);
      noticeTimerRef.current = null;
    }
    if (!notice) return;
    noticeTimerRef.current = setTimeout(() => {
      setNotice(null);
      noticeTimerRef.current = null;
    }, 4000);
    return () => {
      if (noticeTimerRef.current) {
        clearTimeout(noticeTimerRef.current);
        noticeTimerRef.current = null;
      }
    };
  }, [notice]);

  // Vào bàn duyệt từ sidebar khi chưa chọn: chọn hồ sơ đầu của nhóm Chờ duyệt
  // và đưa hàng đợi về đúng nhóm đó.
  useEffect(() => {
    if (page !== "lawyer_case" || selectedCaseId) return;
    const fallback =
      snapshot.cases.find((item) => item.status === "WAITING_REVIEW") ??
      snapshot.cases[0];
    if (!fallback) return;
    setSelectedCaseId(fallback.case_id);
    setFilter("pending");
  }, [page, selectedCaseId, snapshot.cases]);

  // Ghi chú chỉ là bản nháp trong phiên của đúng hồ sơ đang mở.
  useEffect(() => {
    setNote("");
  }, [deskCaseId]);

  function showNotIntegrated() {
    setNotice("Chưa tích hợp");
  }

  function handleFilterChange(next: QueueFilter) {
    setFilter(next);
    const nextCases = casesForStatus(snapshot.cases, next);
    if (!nextCases.some((item) => item.case_id === selectedCaseId)) {
      setSelectedCaseId(nextCases[0]?.case_id ?? null);
    }
  }

  function openCase(item: Case) {
    setSelectedCaseId(item.case_id);
    setCaseTab("proposal");
    onNavigate("lawyer_case");
  }

  const noticeNode = notice ? (
    <div className="v55-role-toast" role="status" aria-live="polite">
      {notice}
    </div>
  ) : null;

  if (page === "lawyer_queue") {
    return (
      <div className="v55-role-ui">
        <div className="role-head">
          <div>
            <h1>Hàng đợi duyệt</h1>
            <p>AI chuẩn bị hồ sơ, luật sư xem xét và quyết định phương án.</p>
          </div>
          <div className="role-actions">
            <span className="role-badge">Dữ liệu mẫu</span>
            <button
              type="button"
              className="role-btn primary"
              disabled={!selected}
              onClick={() => selected && openCase(selected)}
            >
              Mở hồ sơ
            </button>
          </div>
        </div>

        <div className="role-top-tabs" role="tablist" aria-label="Trạng thái hồ sơ">
          {QUEUE_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={filter === tab.id}
              className={`role-tab${filter === tab.id ? " active" : ""}`}
              onClick={() => handleFilterChange(tab.id)}
            >
              {queueTabLabel(tab.id)} ({counts[tab.status]})
            </button>
          ))}
        </div>

        <div className="role-layout">
          <div className="role-card">
            <h2>Hồ sơ cần xem xét</h2>
            <div className="role-list">
              {queueCases.length === 0 ? (
                <div className="role-hint">Không có hồ sơ mẫu trong nhóm này.</div>
              ) : (
                queueCases.map((item) => (
                  <CaseQueueItem
                    key={item.case_id}
                    item={item}
                    active={selected?.case_id === item.case_id}
                    onOpen={() => openCase(item)}
                  />
                ))
              )}
            </div>
          </div>

          <aside className="role-card">
            <h2>Hồ sơ được chọn</h2>
            {selected ? (
              <>
                <CaseSummary item={selected} />
                <div className="role-steps">
                  {PROGRESS_STEPS.map((step) => (
                    <div
                      key={step.label}
                      className={`role-step${step.done ? " done" : ""}`}
                    >
                      <strong>{step.done ? "✓" : "4"}</strong>
                      {step.label}
                    </div>
                  ))}
                </div>
                <div className="role-preview">
                  <div className="role-title">Tóm tắt AI</div>
                  <p>{selected.detail.summary}</p>
                </div>
                <div className="role-preview">
                  <div className="role-title">Thông tin còn thiếu</div>
                  <p>{selected.detail.missing_info}</p>
                </div>
                {selected.info_request_note && (
                  <div className="role-preview">
                    <div className="role-title">Ghi chú yêu cầu bổ sung</div>
                    <p>{selected.info_request_note}</p>
                  </div>
                )}
                <div className="role-inline role-inline-spaced">
                  <button
                    type="button"
                    className="role-btn primary"
                    onClick={() => openCase(selected)}
                  >
                    Mở hồ sơ
                  </button>
                  <button type="button" className="role-btn" onClick={showNotIntegrated}>
                    Lập kế hoạch
                  </button>
                </div>
              </>
            ) : (
              <div className="role-hint">Không có hồ sơ mẫu trong nhóm này.</div>
            )}
          </aside>
        </div>
        {noticeNode}
      </div>
    );
  }

  if (page === "lawyer_case") {
    if (!deskCase) {
      return (
        <div className="v55-role-ui">
          <div className="role-hint">Không có hồ sơ mẫu trong nhóm này.</div>
          {noticeNode}
        </div>
      );
    }

    return (
      <div className="v55-role-ui">
        <div className="role-head">
          <div>
            <h1>Duyệt hồ sơ · {deskCase.case_id}</h1>
            <p>Đối chiếu dữ kiện, căn cứ pháp lý và kế hoạch trước khi chốt.</p>
          </div>
          <div className="role-actions">
            <span className="role-badge">Dữ liệu mẫu</span>
            <button
              type="button"
              className="role-btn"
              onClick={() => onNavigate("lawyer_queue")}
            >
              Về hàng đợi
            </button>
          </div>
        </div>

        <div className="role-layout">
          <div className="role-card">
            <div className="role-top-tabs" role="tablist" aria-label="Nội dung hồ sơ">
              {CASE_TABS.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={caseTab === tab.id}
                  className={`role-tab${caseTab === tab.id ? " active" : ""}`}
                  onClick={() => setCaseTab(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="role-tab-body">
              {caseTab === "summary" && (
                <>
                  <h2>Dữ kiện và căn cứ</h2>
                  <CaseSummary item={deskCase} />
                  <div className="role-list role-list-spaced">
                    <div className="role-list-item">
                      <div className="role-title">Các mốc cần kiểm</div>
                      <div className="role-muted">{deskCase.detail.facts.join(" ")}</div>
                    </div>
                    <div className="role-list-item">
                      <div className="role-title">Văn bản tham chiếu</div>
                      <SourceRefs refs={deskCase.detail.legal_basis} />
                    </div>
                  </div>
                  <div className="role-preview">
                    <div className="role-title">Thông tin còn thiếu</div>
                    <p>{deskCase.detail.missing_info}</p>
                  </div>
                  {deskCase.info_request_note && (
                    <div className="role-preview">
                      <div className="role-title">Ghi chú yêu cầu bổ sung</div>
                      <p>{deskCase.info_request_note}</p>
                    </div>
                  )}
                </>
              )}

              {caseTab === "proposal" && (
                <>
                  <h2>Phương án AI đề xuất</h2>
                  <div className="role-list">
                    {buildProposals(deskCase, plan).map((option) => (
                      <div key={option.id} className="role-list-item">
                        <div className="role-title">{option.title}</div>
                        <div className="role-muted">{option.detail}</div>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {caseTab === "plan" && (
                <>
                  <h2>Kế hoạch thực hiện</h2>
                  {plan ? (
                    <div className="role-list">
                      {plan.steps.map((step, index) => (
                        <div key={step.id} className="role-list-item">
                          {index + 1}. {step.label}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="role-hint">Chưa có kế hoạch cho hồ sơ này.</div>
                  )}
                  {plan?.note ? (
                    <div className="role-preview">
                      <div className="role-title">Ghi chú kế hoạch</div>
                      <p>{plan.note}</p>
                    </div>
                  ) : null}
                  <div className="role-hint role-hint-spaced">
                    Bản kế hoạch mẫu, chưa thực thi; mọi bước gửi ra ngoài cần được duyệt riêng.
                  </div>
                </>
              )}

              {caseTab === "history" && (
                <>
                  <h2>Nhật ký quyết định</h2>
                  <div className="role-list-item">
                    Chưa phát sinh lịch sử thao tác thực tế trong prototype.
                  </div>
                  <div className="role-hint role-hint-spaced">
                    Hồ sơ mẫu · trạng thái {CASE_STATUS_LABELS[deskCase.status]} · cập nhật{" "}
                    {deskCase.updated_at.replace("T", " ").slice(0, 16)}
                  </div>
                </>
              )}
            </div>
          </div>

          <aside className="role-card">
            <h2>Quyết định của luật sư</h2>
            <div className="role-preview">
              <div className="role-title">
                {deskCase.status === "COMPLETED"
                  ? "Đã duyệt phương án"
                  : "Đang chờ luật sư duyệt"}
              </div>
              <p>AI chỉ chuẩn bị đề xuất; mọi hành động gửi ra ngoài phải được duyệt riêng.</p>
            </div>
            <label className="role-check">
              <input type="checkbox" />
              <span>Tôi đã kiểm tra hồ sơ và căn cứ cần thiết cho quyết định.</span>
            </label>
            <div className="role-field">
              <label htmlFor="v55-lawyer-note">Ghi chú / yêu cầu bổ sung</label>
              <textarea
                id="v55-lawyer-note"
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="Nhập nội dung cần bổ sung hoặc chỉnh sửa..."
              />
            </div>
            <div className="role-inline">
              <button type="button" className="role-btn" onClick={showNotIntegrated}>
                Yêu cầu bổ sung
              </button>
              <button type="button" className="role-btn" onClick={showNotIntegrated}>
                Lưu kế hoạch
              </button>
              <button
                type="button"
                className="role-btn primary"
                onClick={showNotIntegrated}
              >
                Duyệt phương án
              </button>
            </div>
            {assignee && (
              <div className="role-hint role-hint-spaced">
                Phụ trách: {assignee.name}
                {deskCase.trace_id ? ` · Trace ${deskCase.trace_id}` : ""}
              </div>
            )}
          </aside>
        </div>
        {noticeNode}
      </div>
    );
  }

  return null;
}
