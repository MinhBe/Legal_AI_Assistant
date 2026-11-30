/** Hợp đồng store dữ liệu hồ sơ dùng chung (UI-003a).
 *
 *  Store chỉ giữ dữ liệu trong bộ nhớ phiên, không đọc storage và không gọi mạng.
 *  `getSnapshot()` trả cùng một object cho tới khi có thay đổi hợp lệ; UI đọc dữ
 *  liệu qua snapshot và ghi qua `dispatch`, nhờ vậy mọi vai dùng chung một nguồn.
 */

import type { Case, CaseStatus, WorkspaceEvent, WorkspaceSnapshot } from "./types";

export type WorkspaceListener = () => void;
export type Unsubscribe = () => void;

export interface WorkspaceStore {
  /** Snapshot hiện tại; giữ nguyên tham chiếu nếu dữ liệu chưa đổi. */
  getSnapshot(): WorkspaceSnapshot;
  /** Đăng ký nhận thông báo sau mỗi thay đổi; trả hàm hủy đăng ký. */
  subscribe(listener: WorkspaceListener): Unsubscribe;
  /** Áp dụng một event; event không hợp lệ thì không đổi snapshot. */
  dispatch(event: WorkspaceEvent): Promise<void>;
}

/** Đếm hồ sơ theo đủ bốn trạng thái, kể cả trạng thái có 0 hồ sơ. */
export function countCasesByStatus(cases: readonly Case[]): Record<CaseStatus, number> {
  const counts: Record<CaseStatus, number> = {
    IN_PROGRESS: 0,
    WAITING_REVIEW: 0,
    NEEDS_INFO: 0,
    COMPLETED: 0,
  };
  for (const item of cases) {
    if (item.status in counts) counts[item.status] += 1;
  }
  return counts;
}
