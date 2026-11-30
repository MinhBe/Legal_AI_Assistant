/** Store mock trong bộ nhớ cho hồ sơ dùng chung (UI-003a).
 *
 *  Mỗi lần gọi `createMockWorkspaceStore()` tạo state riêng từ fixture mới, nên
 *  store này không sửa fixture và hai store không chia sẻ object. Snapshot chỉ
 *  đổi khi event hợp lệ; event sai ID, sai phiên bản hoặc sửa plan đã duyệt bị
 *  bỏ qua và giữ nguyên tham chiếu cũ. Không lưu bền, không gọi mạng.
 */

import type { AgentPlan, Case, PlanStep, WorkspaceEvent, WorkspaceSnapshot } from "../types";
import type { Unsubscribe, WorkspaceListener, WorkspaceStore } from "../store";
import { createMockWorkspaceSnapshot } from "./fixtures";

function isPlanSteps(value: unknown): value is PlanStep[] {
  return (
    Array.isArray(value) &&
    value.every(
      (step) =>
        !!step &&
        typeof step === "object" &&
        typeof (step as PlanStep).id === "string" &&
        typeof (step as PlanStep).label === "string" &&
        typeof (step as PlanStep).checked === "boolean",
    )
  );
}

export function createMockWorkspaceStore(): WorkspaceStore {
  let snapshot: WorkspaceSnapshot = createMockWorkspaceSnapshot();
  const listeners = new Set<WorkspaceListener>();

  function commit(next: WorkspaceSnapshot): void {
    snapshot = next;
    for (const listener of Array.from(listeners)) listener();
  }

  function replacePlan(plan: AgentPlan, nextPlan: AgentPlan): WorkspaceSnapshot {
    return {
      ...snapshot,
      plans: snapshot.plans.map((item) => (item.plan_id === plan.plan_id ? nextPlan : item)),
    };
  }

  function replaceCase(item: Case, nextCase: Case): WorkspaceSnapshot {
    return {
      ...snapshot,
      cases: snapshot.cases.map((entry) => (entry.case_id === item.case_id ? nextCase : entry)),
    };
  }

  return {
    getSnapshot(): WorkspaceSnapshot {
      return snapshot;
    },

    subscribe(listener: WorkspaceListener): Unsubscribe {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },

    async dispatch(event: WorkspaceEvent): Promise<void> {
      if (!event || typeof event.type !== "string") return;

      if (event.type === "PLAN_SAVED") {
        if (typeof event.case_id !== "string" || !event.case_id) return;
        if (typeof event.note !== "string" || !isPlanSteps(event.steps)) return;

        const plan = snapshot.plans.find((item) => item.case_id === event.case_id);
        const item = snapshot.cases.find((entry) => entry.case_id === event.case_id);
        if (!plan || !item || plan.approval_status !== "DRAFT") return;

        const nextPlan: AgentPlan = {
          ...plan,
          version: plan.version + 1,
          steps: event.steps.map((step) => ({ ...step })),
          note: event.note,
        };
        commit(replacePlan(plan, nextPlan));
        return;
      }

      if (event.type === "CASE_INFO_REQUESTED") {
        if (typeof event.case_id !== "string" || !event.case_id) return;
        if (typeof event.note !== "string") return;

        const item = snapshot.cases.find((entry) => entry.case_id === event.case_id);
        if (!item || item.status !== "WAITING_REVIEW") return;

        const nextCase: Case = {
          ...item,
          status: "NEEDS_INFO",
          current_step: "INFO_REQUESTED",
          info_request_note: event.note,
          updated_at: new Date().toISOString(),
        };
        commit(replaceCase(item, nextCase));
        return;
      }

      if (event.type === "PLAN_APPROVED") {
        if (typeof event.plan_id !== "string" || !event.plan_id) return;
        if (typeof event.version !== "number" || !Number.isFinite(event.version)) return;

        const plan = snapshot.plans.find((item) => item.plan_id === event.plan_id);
        if (!plan || plan.approval_status !== "DRAFT" || plan.version !== event.version) return;

        const item = snapshot.cases.find((entry) => entry.case_id === plan.case_id);
        if (!item || item.status !== "WAITING_REVIEW") return;

        const nextPlan: AgentPlan = { ...plan, approval_status: "APPROVED" };
        const nextCase: Case = {
          ...item,
          status: "COMPLETED",
          current_step: "COMPLETED",
          updated_at: new Date().toISOString(),
        };
        commit({
          ...replacePlan(plan, nextPlan),
          cases: snapshot.cases.map((entry) =>
            entry.case_id === item.case_id ? nextCase : entry,
          ),
        });
      }
    },
  };
}
