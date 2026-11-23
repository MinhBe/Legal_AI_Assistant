"use client";

/* AppShell: khung dùng chung cho Chat và các trang có quyền.
   Slot: header (bắt buộc), sidebar (tùy chọn), children (nội dung chính).
   Responsive: rail 72px / sidebar 288px trên desktop ≥1200px; drawer dưới 1200px.
   Marker: data-app-shell trên gốc, data-shell-header trên header.

   Chỉ một instance sidebar được mount cho cả desktop lẫn drawer: khi chuyển
   rail/drawer ta ẩn bằng `hidden` chứ không unmount, nên state và các request
   bên trong sidebar (ví dụ đếm cảnh báo) không bị chạy lại. */
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";

import { IconChevron, IconMenu } from "@/components/chat/icons";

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
};

const SIDEBAR_BREAKPOINT = 1200; // px: dưới đây dùng drawer
const WIDE_BREAKPOINT = 1440; // px: từ đây căn giữa vùng chat max 920px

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
}: AppShellProps) {
  const isDesktop = useMediaQuery(`(min-width: ${SIDEBAR_BREAKPOINT}px)`);
  const isWide = useMediaQuery(`(min-width: ${WIDE_BREAKPOINT}px)`);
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
      const active = document.activeElement;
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

  return (
    <ShellContext.Provider value={contextValue}>
      <div
        className={`app-shell ${isWide ? "app-shell--wide" : ""} ${className}`.trim()}
        data-app-shell
      >
        {sidebar && (
          <>
            {/* Overlay đứng trước panel để panel nằm trên; chỉ render khi drawer mở. */}
            {drawerActive && (
              <div
                className="app-shell-drawer-overlay"
                data-app-shell-overlay
                onClick={closeDrawer}
              />
            )}

            {/* Một instance duy nhất cho cả sidebar desktop và drawer. */}
            <aside
              id="app-shell-sidebar"
              ref={sidebarRef}
              className="app-shell-sidebar"
              data-tour="sidebar"
              data-state={isDesktop ? "desktop" : drawerActive ? "drawer-open" : "drawer-closed"}
              role={drawerActive ? "dialog" : undefined}
              aria-modal={drawerActive ? true : undefined}
              aria-label={drawerActive ? "Thanh bên" : undefined}
              tabIndex={drawerActive ? -1 : undefined}
              hidden={isDesktop ? !sidebarExpanded : !drawerOpen}
            >
              {!isDesktop && (
                <div className="app-shell-drawer-header">
                  <span className="app-shell-drawer-title">Menu</span>
                  <button
                    ref={closeButtonRef}
                    className="app-shell-drawer-close"
                    onClick={closeDrawer}
                    aria-label="Đóng thanh bên"
                    type="button"
                  >
                    <IconClose />
                  </button>
                </div>
              )}
              <div className="app-shell-sidebar-body">{sidebar.expanded}</div>
              {isDesktop && (
                <button
                  className="app-shell-sidebar-close"
                  onClick={() => setSidebarExpanded(false)}
                  aria-label="Thu gọn thanh bên"
                  aria-expanded={true}
                  aria-controls="app-shell-sidebar"
                  title="Thu gọn thanh bên"
                  type="button"
                >
                  <IconChevronLeft />
                </button>
              )}
            </aside>

            {/* Rail 72px: nút mở lại sidebar + nội dung rail. */}
            <div
              className="app-shell-rail"
              data-state="rail"
              hidden={!isDesktop || sidebarExpanded}
            >
              <button
                className="app-shell-rail-toggle"
                onClick={() => setSidebarExpanded(true)}
                aria-label="Mở thanh bên"
                aria-expanded={false}
                aria-controls="app-shell-sidebar"
                title="Mở thanh bên"
                type="button"
              >
                <IconChevron open={false} />
              </button>
              {sidebar.rail}
            </div>
          </>
        )}

        <div className="app-shell-main">
          <header data-shell-header className="app-shell-header">
            {renderedHeader}
          </header>
          <main className={`app-shell-content ${contentClassName}`.trim()}>{children}</main>
        </div>
      </div>
    </ShellContext.Provider>
  );
}
