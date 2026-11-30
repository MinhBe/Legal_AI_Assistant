"use client";

/* AppShell: khung dùng chung cho Chat và các trang có quyền.
   Slot: header (bắt buộc), sidebar (tùy chọn), children (nội dung chính).
   Responsive:
     - default: rail 72px / sidebar 288px trên desktop ≥1200px; drawer dưới 1200px.
     - v55-preview: rail 74px / sidebar 302px (255px ở 841–1180px) trên desktop ≥841px;
       drawer ≤840px. Kích thước lấy từ token --v55-* của phần tử bao ngoài, nên
       variant này không tự khai báo theme hay marker riêng.
   Marker: data-app-shell trên gốc, data-shell-header trên header. Phần bao ngoài
   (PreviewShell) giữ data-v55-preview + data-theme để scope token V5.5.

   Chỉ một instance sidebar được mount cho cả desktop lẫn drawer: khi chuyển
   rail/drawer ta ẩn bằng `hidden` chứ không unmount, nên state và các request
   bên trong sidebar (ví dụ đếm cảnh báo) không bị chạy lại.

   Drawer là modal: khi mở, vùng chính (header + nội dung) nhận `inert` nên ra
   khỏi thứ tự Tab và khỏi cây trợ năng; Tab/Shift+Tab luôn bị kéo về trong
   panel kể cả khi focus đã ra ngoài. Nhãn điều khiển lấy từ prop `labels`
   (mặc định tiếng Việt) để khung preview truyền nhãn theo locale của nó. */
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";

import { IconChevron } from "@/components/chat/icons";

export type SidebarSlot = {
  /** Nội dung sidebar khi mở rộng (desktop) và trong drawer (mobile/tablet) */
  expanded: ReactNode;
  /** Nội dung phụ trong rail thu gọn (desktop) — thường chỉ icon */
  rail?: ReactNode;
};

export type ShellContextValue = {
  isDesktop: boolean;
  isSidebarExpanded: boolean;
  isDrawerOpen: boolean;
  /** Nút hamburger nằm trong header slot; AppShell giữ ref để trả focus về đó. */
  menuButtonRef: RefObject<HTMLButtonElement | null>;
  toggleSidebar: () => void;
  openDrawer: () => void;
  closeDrawer: () => void;
};

export type AppShellVariant = "default" | "v55-preview";

/** Nhãn của các điều khiển do AppShell tự render (drawer, rail). Mặc định tiếng
 *  Việt để route thật không đổi; khung preview truyền nhãn theo locale. */
export type ShellLabels = {
  drawerTitle: string;
  closeSidebar: string;
  collapseSidebar: string;
  expandSidebar: string;
  sidebarAria: string;
};

const DEFAULT_SHELL_LABELS: ShellLabels = {
  drawerTitle: "Menu",
  closeSidebar: "Đóng thanh bên",
  collapseSidebar: "Thu gọn thanh bên",
  expandSidebar: "Mở thanh bên",
  sidebarAria: "Thanh bên",
};

const ShellContext = createContext<ShellContextValue | null>(null);

export function useShellContext() {
  const ctx = useContext(ShellContext);
  if (!ctx) {
    throw new Error("useShellContext must be used within AppShell");
  }
  return ctx;
}

type AppShellProps = {
  /** Header slot — render bên trong <header data-shell-header>.
   *  Có thể là ReactNode hoặc hàm nhận shell context để gắn aria/ref. */
  header: ReactNode | ((ctx: ShellContextValue) => ReactNode);
  /** Sidebar slot (tùy chọn) */
  sidebar?: SidebarSlot;
  /** Nội dung chính */
  children: ReactNode;
  /** className bổ sung cho gốc */
  className?: string;
  /** className bổ sung cho vùng nội dung chính */
  contentClassName?: string;
  /** Mặc định sidebar có mở trên desktop không (mặc định true) */
  defaultSidebarOpen?: boolean;
  /** Variant của shell: "default" (breakpoint 1200px, rail 72px) hoặc "v55-preview" (breakpoint 840px, rail 74px, dùng token --v55-*) */
  variant?: AppShellVariant;
  /** Nhãn điều khiển drawer/rail; thiếu khóa nào thì dùng mặc định tiếng Việt. */
  labels?: Partial<ShellLabels>;
};

const SIDEBAR_BREAKPOINT = 1200; // px: dưới đây dùng drawer (default variant)
const V55_SIDEBAR_BREAKPOINT = 841; // px: từ 841px là sidebar trong luồng (v55-preview variant)

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(false);
  useEffect(() => {
    const mql = window.matchMedia(query);
    setMatches(mql.matches);
    const handler = (e: MediaQueryListEvent) => setMatches(e.matches);
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, [query]);
  return matches;
}

/** Nút X nhỏ cho drawer (giữ trong file này để không sửa icons dùng chung). */
function IconClose() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M18 6 6 18M6 6l12 12" />
    </svg>
  );
}

/** Chevron trái cho nút thu gọn sidebar desktop. */
function IconChevronLeft() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M15 18l-6-6 6-6" />
    </svg>
  );
}

export default function AppShell({
  header,
  sidebar,
  children,
  className = "",
  contentClassName = "",
  defaultSidebarOpen = true,
  variant = "default",
  labels,
}: AppShellProps) {
  const text = { ...DEFAULT_SHELL_LABELS, ...labels };
  const isV55 = variant === "v55-preview";
  const breakpoint = isV55 ? V55_SIDEBAR_BREAKPOINT : SIDEBAR_BREAKPOINT;
  const isDesktop = useMediaQuery(`(min-width: ${breakpoint}px)`);
  const [sidebarExpanded, setSidebarExpanded] = useState(defaultSidebarOpen);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const sidebarRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

  // Đóng drawer khi lên desktop; mở lại mặc định ở trạng thái trước đó.
  useEffect(() => {
    if (isDesktop) setDrawerOpen(false);
  }, [isDesktop]);

  // Focus trap + Escape + khoá cuộn nền khi drawer mở.
  useEffect(() => {
    if (!drawerOpen || isDesktop) return;
    const panel = sidebarRef.current;
    if (!panel) return;

    restoreFocusRef.current = document.activeElement as HTMLElement | null;
    const focusTimer = window.setTimeout(() => {
      const target = closeButtonRef.current ?? panel;
      target.focus();
    }, 0);

    const focusables = () =>
      Array.from(
        panel.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
      ).filter((el) => el.offsetParent !== null);

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setDrawerOpen(false);
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) {
        e.preventDefault();
        panel.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement as HTMLElement | null;
      // Focus đã ra ngoài panel (header/nội dung nền hoặc thân trang): kéo về
      // theo chiều Tab đang đi, thay vì để Tab đi tiếp trong nền.
      if (!active || !panel.contains(active)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
        return;
      }
      if (e.shiftKey) {
        if (active === first || active === panel) {
          e.preventDefault();
          last.focus();
        }
      } else if (active === last) {
        e.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", onKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      // Trả focus về nút đã mở drawer (hamburger trong header slot).
      const restore = menuButtonRef.current ?? restoreFocusRef.current;
      restore?.focus();
    };
  }, [drawerOpen, isDesktop]);

  const toggleSidebar = () => {
    if (isDesktop) setSidebarExpanded((v) => !v);
    else setDrawerOpen((v) => !v);
  };
  const openDrawer = () => setDrawerOpen(true);
  const closeDrawer = () => setDrawerOpen(false);

  const contextValue: ShellContextValue = {
    isDesktop,
    isSidebarExpanded: sidebarExpanded,
    isDrawerOpen: drawerOpen,
    menuButtonRef,
    toggleSidebar,
    openDrawer,
    closeDrawer,
  };

  const renderedHeader = typeof header === "function" ? header(contextValue) : header;
  const drawerActive = !isDesktop && drawerOpen;

  const rootClass = [`app-shell${isV55 ? " app-shell--v55" : ""}`, className].filter(Boolean).join(" ");
  const sidebarClass = `app-shell-sidebar${isV55 ? " app-shell-sidebar--v55" : ""}`;
  const railClass = `app-shell-rail${isV55 ? " app-shell-rail--v55" : ""}`;

  return (
    <ShellContext.Provider value={contextValue}>
      <div className={rootClass} data-app-shell>
        {sidebar && (
          <>
            {/* Overlay đứng trước panel để panel nằm trên; chỉ render khi drawer mở. */}
            {drawerActive && (
              <div
                className={`app-shell-drawer-overlay${isV55 ? " app-shell-drawer-overlay--v55" : ""}`}
                data-app-shell-overlay
                onClick={closeDrawer}
              />
            )}

            {/* Một instance duy nhất cho cả sidebar desktop và drawer. Hiển thị do
                CSS quyết định qua data-state/data-collapsed để không nháy layout
                khi hydrate; ẩn bằng display:none nên không vào thứ tự Tab. */}
            <aside
              id="app-shell-sidebar"
              ref={sidebarRef}
              className={sidebarClass}
              data-tour="sidebar"
              data-state={isDesktop ? "desktop" : drawerActive ? "drawer-open" : "drawer-closed"}
              data-collapsed={sidebarExpanded ? "false" : "true"}
              role={drawerActive ? "dialog" : undefined}
              aria-modal={drawerActive ? true : undefined}
              aria-label={drawerActive ? text.sidebarAria : undefined}
              tabIndex={drawerActive ? -1 : undefined}
            >
              <div className={`app-shell-drawer-header${isV55 ? " app-shell-drawer-header--v55" : ""}`}>
                <span className="app-shell-drawer-title">{text.drawerTitle}</span>
                <button
                  ref={closeButtonRef}
                  className={`app-shell-drawer-close${isV55 ? " app-shell-drawer-close--v55" : ""}`}
                  onClick={closeDrawer}
                  aria-label={text.closeSidebar}
                  type="button"
                >
                  <IconClose />
                </button>
              </div>
              <div className="app-shell-sidebar-body">{sidebar.expanded}</div>
              <button
                className={`app-shell-sidebar-close${isV55 ? " app-shell-sidebar-close--v55" : ""}`}
                onClick={() => setSidebarExpanded(false)}
                aria-label={text.collapseSidebar}
                aria-expanded={true}
                aria-controls="app-shell-sidebar"
                title={text.collapseSidebar}
                type="button"
              >
                <IconChevronLeft />
              </button>
            </aside>

            {/* Rail: 72px (default) hoặc 74px (v55-preview) */}
            <div
              className={railClass}
              data-state="rail"
              data-collapsed={sidebarExpanded ? "false" : "true"}
            >
              <button
                className={`app-shell-rail-toggle${isV55 ? " app-shell-rail-toggle--v55" : ""}`}
                onClick={() => setSidebarExpanded(true)}
                aria-label={text.expandSidebar}
                aria-expanded={false}
                aria-controls="app-shell-sidebar"
                title={text.expandSidebar}
                type="button"
              >
                <IconChevron open={false} />
              </button>
              {sidebar.rail}
            </div>
          </>
        )}

        {/* Drawer là modal: vùng chính bị `inert` (không Tab được, không đọc bởi
            trình đọc màn hình) trong khi drawer mở. Chỉ mount/ẩn bằng thuộc tính
            nên không remount `children`, giữ nguyên state vùng chính. */}
        <div className="app-shell-main" inert={drawerActive ? true : undefined}>
          <header data-shell-header className="app-shell-header">
            {renderedHeader}
          </header>
          <main className={`app-shell-content ${contentClassName}`.trim()}>{children}</main>
        </div>
      </div>
    </ShellContext.Provider>
  );
}
