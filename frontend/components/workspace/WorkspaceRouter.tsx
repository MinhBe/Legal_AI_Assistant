"use client";

/* Router nội dung workspace của preview (UI-003c1).
 *
 * Hàm thuần `renderWorkspace` chỉ trả phần nội dung cho đúng cặp vai/màn đã
 * nối; mọi đích khác trả `undefined` để `PreviewShell` giữ fallback
 * "Chưa tích hợp". Không đọc storage, không gọi API, không tự đổi trang:
 * điều hướng vẫn do route cha quyết định qua `onNavigate`. Lát sau mở rộng
 * sang `lawyer_plan` và các vai còn lại trên cùng store. */

import LawyerWorkspace from "@/components/workspace/lawyer/LawyerWorkspace";
import type { WorkspaceStore } from "@/lib/data/store";
import type { PageKey, Persona } from "@/lib/data/types";

export type RenderWorkspaceArgs = {
  persona: Persona;
  page: PageKey;
  store: WorkspaceStore;
  onNavigate: (page: PageKey) => void;
};

export function renderWorkspace({ persona, page, store, onNavigate }: RenderWorkspaceArgs) {
  if (persona !== "lawyer") return undefined;

  if (page === "lawyer_queue" || page === "lawyer_case") {
    return <LawyerWorkspace page={page} store={store} onNavigate={onNavigate} />;
  }

  return undefined;
}
