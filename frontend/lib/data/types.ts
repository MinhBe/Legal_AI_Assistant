/** Kiểu dữ liệu dùng chung cho khung preview V5.5 — không phụ thuộc route thật,
 *  không đọc storage, không gọi API. `PageKey` là khóa nội bộ, không phải URL. */

import type { ReactNode } from "react";

export type Persona = "customer" | "lawyer" | "admin" | "dev";
export type Locale = "vi" | "en" | "zh";
export type Theme = "light" | "dark";

/** Khóa trang nội bộ (không phải URL). Thứ tự dưới đây = thứ tự sidebar của từng vai. */
export type PageKey =
  // Khách
  | "chat"
  | "research"
  | "contract"
  | "draft"
  | "calc"
  | "watch"
  // Luật sư
  | "lawyer_queue"
  | "lawyer_case"
  | "lawyer_plan"
  // Quản lý
  | "admin_template"
  | "admin_knowledge"
  | "admin_graph"
  // Lập trình viên
  | "dev_trace"
  | "dev_retrieval"
  | "dev_eval"
  // Dùng chung — cuối mọi sidebar (không đứng đầu danh sách của vai nào)
  | "system_flow";

/** Danh sách trang theo đúng thứ tự HTML V5.5 (`rolePages`/`nav`). */
export const ROLE_PAGE_ORDER: Record<Persona, PageKey[]> = {
  customer: ["chat", "research", "contract", "draft", "calc", "watch"],
  lawyer: ["lawyer_queue", "lawyer_case", "lawyer_plan"],
  admin: ["admin_template", "admin_knowledge", "admin_graph"],
  dev: ["dev_trace", "dev_retrieval", "dev_eval"],
};

/** `system_flow` luôn nằm cuối sidebar của mọi vai
 *  (docs/ba/LawVN_UIUX_Demo.html:182-183). */
export const SYSTEM_FLOW_PAGE: PageKey = "system_flow";

/** Trang mặc định theo vai trò = mục đầu trong danh sách của vai đó
 *  (`roleDefault`, docs/ba/LawVN_UIUX_Demo.html:184). Route cha dùng cho lần vào và đổi vai. */
export const DEFAULT_PAGE: Record<Persona, PageKey> = {
  customer: "chat",
  lawyer: "lawyer_queue",
  admin: "admin_template",
  dev: "dev_trace",
};

/** Danh sách đầy đủ của một vai trên sidebar: các trang của vai + `system_flow`. */
export function pagesForPersona(persona: Persona): PageKey[] {
  return [...ROLE_PAGE_ORDER[persona], SYSTEM_FLOW_PAGE];
}

/** Nhãn hiển thị theo V5.5 (`nav` và `rolePages` của demo). */
export const PAGE_LABELS: Record<PageKey, Record<Locale, string>> = {
  chat: { vi: "Chat", en: "Chat", zh: "对话" },
  research: { vi: "Tra cứu pháp luật", en: "Legal research", zh: "法律检索" },
  contract: { vi: "Kiểm tra hợp đồng", en: "Contract review", zh: "合同审查" },
  draft: { vi: "Soạn văn bản", en: "Draft documents", zh: "起草文件" },
  calc: { vi: "Công cụ tính", en: "Calculator", zh: "计算工具" },
  watch: { vi: "Theo dõi văn bản mới", en: "Legal updates", zh: "法规更新" },
  lawyer_queue: { vi: "Hàng đợi duyệt", en: "Review queue", zh: "待审队列" },
  lawyer_case: { vi: "Duyệt phương án", en: "Case review", zh: "案件审查" },
  lawyer_plan: { vi: "Kế hoạch xử lý", en: "Action plan", zh: "处理计划" },
  admin_template: { vi: "Biểu mẫu & Template", en: "Templates", zh: "模板管理" },
  admin_knowledge: { vi: "Kho tri thức", en: "Knowledge base", zh: "知识库" },
  admin_graph: { vi: "Knowledge Graph", en: "Knowledge Graph", zh: "知识图谱" },
  dev_trace: { vi: "Truy vết hội thoại", en: "Conversation traces", zh: "对话追踪" },
  dev_retrieval: { vi: "Dữ liệu & RAG", en: "Data and RAG", zh: "数据与检索" },
  dev_eval: { vi: "Đánh giá chất lượng", en: "Evaluations", zh: "质量评估" },
  system_flow: { vi: "Hiểu hệ thống", en: "System flow", zh: "系统流程" },
};

/** Đường dẫn SVG (viewBox 0 0 24 24) cho từng trang — cùng bộ icon với demo V5.5.
 *  Giữ ở dạng dữ liệu để file `.ts` không chứa JSX; component tự render `<path>`. */
export const PAGE_ICON_PATHS: Record<PageKey, string[]> = {
  chat: ["M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l2-3.5A7.5 7.5 0 1 1 20 11.5Z", "M8 11h8"],
  research: ["M4 11a7 7 0 0 0 14 0 7 7 0 0 0-14 0", "M16 16l5 5"],
  contract: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "M14 2v6h6M8 12h8M8 16h8"],
  draft: ["m15 5 4 4M4 20l4.4-.8L20 7.6 16.4 4 4.8 15.6 4 20Z"],
  calc: [
    "M5 2h14a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Z",
    "M8 6h8M8 11h2M14 11h2M8 15h2M14 15h2M8 19h2M14 19h2",
  ],
  watch: ["M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z", "M10 21h4"],
  lawyer_queue: ["M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v10H3Z"],
  lawyer_case: ["M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z"],
  lawyer_plan: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "M14 2v6h6M8 12h8M8 16h8"],
  admin_template: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "M14 2v6h6M8 12h8M8 16h8"],
  admin_knowledge: ["M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v10H3Z"],
  admin_graph: [
    "M2 12a10 10 0 0 0 20 0 10 10 0 0 0-20 0",
    "M2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20",
  ],
  dev_trace: ["M4 11a7 7 0 0 0 14 0 7 7 0 0 0-14 0", "M16 16l5 5"],
  dev_retrieval: ["M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v10H3Z"],
  dev_eval: ["m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18"],
  system_flow: [
    "M2 12a10 10 0 0 0 20 0 10 10 0 0 0-20 0",
    "M2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20",
  ],
};

/** Nhãn cho Persona (`roles` của demo). */
export const PERSONA_LABELS: Record<Persona, Record<Locale, string>> = {
  customer: { vi: "Khách", en: "Customer", zh: "用户" },
  lawyer: { vi: "Luật sư", en: "Lawyer", zh: "律师" },
  admin: { vi: "Quản lý", en: "Administrator", zh: "管理员" },
  dev: { vi: "Lập trình viên", en: "Developer", zh: "开发者" },
};

/** Chuỗi giao diện của khung preview (VI/EN/中文). */
export type ShellText = {
  brand: string;
  nav: string;
  recents: string;
  newChat: string;
  noHistory: string;
  menu: string;
  sidebar: string;
  closeSidebar: string;
  openMenu: string;
  collapse: string;
  expand: string;
  choosePage: string;
  themeToDark: string;
  themeToLight: string;
  fullscreen: string;
  exitFullscreen: string;
  fullscreenUnsupported: string;
  fullscreenFailed: string;
  rolesTitle: string;
  changeRole: string;
  reset: string;
  resetQuestion: string;
  cancel: string;
  confirm: string;
  notIntegrated: string;
};

export const SHELL_TEXT: Record<Locale, ShellText> = {
  vi: {
    brand: "Trợ lý pháp luật",
    nav: "Điều hướng chính",
    recents: "Gần đây",
    newChat: "Cuộc trò chuyện mới",
    noHistory: "Chưa có lịch sử",
    menu: "Menu",
    sidebar: "Thanh bên",
    closeSidebar: "Đóng thanh bên",
    openMenu: "Mở menu",
    collapse: "Thu gọn thanh bên",
    expand: "Mở thanh bên",
    choosePage: "Chọn trang",
    themeToDark: "Chuyển sang tối",
    themeToLight: "Chuyển sang sáng",
    fullscreen: "Toàn màn hình",
    exitFullscreen: "Thoát toàn màn hình",
    fullscreenUnsupported: "Trình duyệt không hỗ trợ toàn màn hình",
    fullscreenFailed: "Không bật được toàn màn hình",
    rolesTitle: "Chọn vị trí",
    changeRole: "Đổi vai trò",
    reset: "Thiết lập lại từ đầu",
    resetQuestion: "Xóa toàn bộ trạng thái và bắt đầu lại?",
    cancel: "Hủy",
    confirm: "Xác nhận",
    notIntegrated: "Chưa tích hợp",
  },
  en: {
    brand: "Legal Assistant",
    nav: "Main navigation",
    recents: "Recent",
    newChat: "New chat",
    noHistory: "No history yet",
    menu: "Menu",
    sidebar: "Sidebar",
    closeSidebar: "Close sidebar",
    openMenu: "Open menu",
    collapse: "Collapse sidebar",
    expand: "Expand sidebar",
    choosePage: "Choose page",
    themeToDark: "Switch to dark",
    themeToLight: "Switch to light",
    fullscreen: "Full screen",
    exitFullscreen: "Exit full screen",
    fullscreenUnsupported: "Full screen is not supported",
    fullscreenFailed: "Could not enter full screen",
    rolesTitle: "Choose role",
    changeRole: "Change role",
    reset: "Start over",
    resetQuestion: "Clear all state and start over?",
    cancel: "Cancel",
    confirm: "Confirm",
    notIntegrated: "Not integrated",
  },
  zh: {
    brand: "法律助手",
    nav: "主导航",
    recents: "最近",
    newChat: "新建对话",
    noHistory: "暂无历史",
    menu: "菜单",
    sidebar: "侧栏",
    closeSidebar: "关闭侧栏",
    openMenu: "打开菜单",
    collapse: "收起侧栏",
    expand: "展开侧栏",
    choosePage: "选择页面",
    themeToDark: "切换到深色",
    themeToLight: "切换到浅色",
    fullscreen: "全屏",
    exitFullscreen: "退出全屏",
    fullscreenUnsupported: "浏览器不支持全屏",
    fullscreenFailed: "无法进入全屏",
    rolesTitle: "选择身份",
    changeRole: "切换角色",
    reset: "重新设置",
    resetQuestion: "清除所有状态并重新开始？",
    cancel: "取消",
    confirm: "确认",
    notIntegrated: "未集成",
  },
};

/** Props cho PreviewShell. */
export interface PreviewShellProps {
  /** Vai trò đang xem; cha giữ state, shell không tự đổi. */
  persona: Persona;
  /** Ngôn ngữ giao diện. */
  locale: Locale;
  /** Theme sáng/tối, gắn vào `data-theme` của root preview. */
  theme: Theme;
  /** Trang đang mở (khóa nội bộ, không phải URL). */
  page: PageKey;
  /** Gọi khi người dùng chọn trang khác. */
  onNavigate: (page: PageKey) => void;
  /** Gọi khi chọn vai khác; cha đổi persona + page mặc định cùng lúc. */
  onPersonaChange: (persona: Persona) => void;
  /** Gọi khi đổi theme. */
  onThemeChange: (theme: Theme) => void;
  /** Gọi sau khi người dùng xác nhận "Bắt đầu lại". */
  onReset: () => void;
  /** Vùng nội dung trang; khi chưa truyền, hiện tiêu đề trang + "Chưa tích hợp". */
  children?: ReactNode;
}

/** Props cho RoleSwitcher (popover đáy sidebar). */
export interface RoleSwitcherProps {
  persona: Persona;
  locale: Locale;
  onPersonaChange: (persona: Persona) => void;
  onReset: () => void;
}

/* ── Dữ liệu hồ sơ dùng chung (UI-003a) ─────────────────────────────────────
   Toàn bộ ID, tên và mốc thời gian dưới đây là dữ liệu hư cấu để nối bốn vai.
   Tham chiếu pháp lý chỉ là minh họa, chưa kiểm chứng: mọi nhãn nguồn phải
   mang `[cần đối chiếu]`, không thêm nội dung luật hay ngày hiệu lực. */

export type CaseStatus = "IN_PROGRESS" | "WAITING_REVIEW" | "NEEDS_INFO" | "COMPLETED";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH";
export type ApprovalStatus = "DRAFT" | "APPROVED";

/** Người phụ trách hồ sơ; tên luôn tra theo `assignee_id`, không lưu lặp trên case. */
export type Assignee = {
  assignee_id: string;
  name: string;
};

/** Chi tiết riêng của từng hồ sơ, dùng cho màn duyệt và bàn giao giữa các vai. */
export type CaseDetail = {
  summary: string;
  facts: string[];
  legal_basis: string[];
  missing_info: string;
};

export type Case = {
  case_id: string;
  customer_id: string;
  customer_display_name: string;
  topic: string;
  current_step: string;
  updated_at: string;
  assignee_id: string | null;
  trace_id: string | null;
  source_refs: string[];
  status: CaseStatus;
  risk_level: RiskLevel;
  disposition?: string;
  detail: CaseDetail;
  /** Ghi chú yêu cầu bổ sung của luật sư, tách khỏi `AgentPlan.note`. */
  info_request_note: string | null;
};

export type PlanStep = {
  id: string;
  label: string;
  checked: boolean;
};

export type AgentPlan = {
  plan_id: string;
  case_id: string;
  version: number;
  approval_status: ApprovalStatus;
  steps: PlanStep[];
  note: string;
};

/** Bản ghi trace tối thiểu để Developer tra đúng hồ sơ; nội dung đã che ở lát sau. */
export type Trace = {
  trace_id: string;
  case_id: string;
  message_id: string;
  timestamp: string;
};

/** Toàn bộ dữ liệu một store trả về; các bảng tham chiếu nhau bằng ID. */
export type WorkspaceSnapshot = {
  cases: Case[];
  assignees: Assignee[];
  traces: Trace[];
  plans: AgentPlan[];
};

/** Ba event của lát Luật sư; các event khác để contract sau. */
export type WorkspaceEvent =
  | { type: "PLAN_SAVED"; case_id: string; steps: PlanStep[]; note: string }
  | { type: "CASE_INFO_REQUESTED"; case_id: string; note: string }
  | { type: "PLAN_APPROVED"; plan_id: string; version: number };
