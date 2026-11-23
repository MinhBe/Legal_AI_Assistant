"use client";

/* Mảnh hiển thị dùng lại của workspace hồ sơ (UI-003c1).
 *
 * Chỉ gồm phần nhỏ, thuần trình bày cho danh sách, badge, tóm tắt và nguồn:
 * không state, không đọc/ghi store, không quyết định nghiệp vụ. Nội dung lấy
 * nguyên từ `Case` của snapshot dùng chung; tham chiếu chưa kiểm chứng luôn
 * giữ nhãn `[cần đối chiếu]` của dữ liệu mẫu, kèm cảnh báo phải kiểm tra bản gốc và ngày
 * hiệu lực như V5.5. */

import type { Case, RiskLevel } from "@/lib/data/types";

const RISK_LABELS: Record<RiskLevel, string> = {
  HIGH: "Rủi ro cao",
  MEDIUM: "Trung bình",
  LOW: "Thấp",
};

/** Nhãn trạng thái nghiệp vụ hiển thị cạnh hồ sơ (V5.5: "Cần bổ sung"). */
export const CASE_STATUS_LABELS = {
  IN_PROGRESS: "Đang xử lý",
  WAITING_REVIEW: "Chờ duyệt",
  NEEDS_INFO: "Cần bổ sung",
  COMPLETED: "Đã xử lý",
} as const;

/** Badge rủi ro/trạng thái: hồ sơ cần bổ sung mang nhãn trạng thái như HTML. */
export function CaseBadge({ item }: { item: Case }) {
  const label =
    item.status === "NEEDS_INFO" ? CASE_STATUS_LABELS.NEEDS_INFO : RISK_LABELS[item.risk_level];
  return <span className="role-badge">{label}</span>;
}

/** Thẻ hồ sơ của V5.5: `HS-xxxx · chủ đề` và một dòng ngữ cảnh ngắn theo khách
 * của chính hồ sơ. Bản tóm tắt AI (`detail.summary`) chỉ hiện ở ô “Tóm tắt AI”
 * của hàng đợi, không lặp lại ở đây. */
export function CaseSummary({ item }: { item: Case }) {
  return (
    <div className="role-list-item">
      <div className="role-title">
        {item.case_id} · {item.topic}
      </div>
      <div className="role-muted">
        {item.customer_display_name} gửi yêu cầu; AI đã phân tích, đối chiếu điều luật và
        chuẩn bị phương án.
      </div>
    </div>
  );
}

/** Một hàng trong hàng đợi; chỉ báo sự kiện mở hồ sơ cho cha. */
export function CaseQueueItem({
  item,
  active,
  onOpen,
}: {
  item: Case;
  active: boolean;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      className={`role-list-item${active ? " active" : ""}`}
      aria-pressed={active}
      onClick={onOpen}
    >
      <div className="role-row">
        <div>
          <div className="role-title">
            {item.case_id} · {item.topic}
          </div>
          <div className="role-muted">Luồng xử lý AI đã được chuẩn bị</div>
        </div>
        <CaseBadge item={item} />
      </div>
    </button>
  );
}

/** Danh sách văn bản/nguồn tham chiếu; giữ nguyên cờ chưa kiểm chứng và
 * cảnh báo của V5.5 rằng phải kiểm tra bản gốc cùng ngày hiệu lực. */
export function SourceRefs({ refs }: { refs: string[] }) {
  return (
    <>
      {refs.length === 0 ? (
        <div className="role-hint">Chưa có văn bản tham chiếu [cần đối chiếu].</div>
      ) : (
        <ul className="role-sources">
          {refs.map((ref) => (
            <li key={ref}>
              {ref.includes("[cần đối chiếu]") ? ref : `${ref} · [cần đối chiếu]`}
            </li>
          ))}
        </ul>
      )}
      <div className="role-hint">Cần đối chiếu bản gốc và ngày hiệu lực.</div>
    </>
  );
}
