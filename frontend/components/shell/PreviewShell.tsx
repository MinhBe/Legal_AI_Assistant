"use client";

/* PreviewShell — khung preview V5.5 (UI-001b-v55).
   Dùng lại AppShell (variant "v55-preview": slots header/sidebar, drawer, overlay,
   focus trap, Escape, trả focus) và chỉ quyết định nội dung của từng slot.
   - Root mang `data-v55-preview` + `data-theme`: token V5.5 chỉ áp trong khung này,
     không gắn lên documentElement, không đổi theme của route thật.
   - `PageKey` là khóa nội bộ; shell không đổi URL, không đọc/ghi storage, không gọi API.
   - State persona/locale/theme/page do cha giữ; shell chỉ gọi callback. */

import { useCallback, useEffect, useRef, useState } from "react";

import AppShell, { useShellContext } from "@/components/AppShell";
import RoleSwitcher from "@/components/shell/RoleSwitcher";
import {
  DEFAULT_PAGE,
  PAGE_ICON_PATHS,
  PAGE_LABELS,
  SHELL_TEXT,
  pagesForPersona,
  type PageKey,
  type Persona,
  type PreviewShellProps,
  type Theme,
} from "@/lib/data/types";

/** Icon trang lấy từ dữ liệu SVG dùng chung (không có JSX trong lib/data). */
function PageIcon({ page }: { page: PageKey }) {
  return (
    <svg className="preview-shell-icon" width="21" height="21" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PAGE_ICON_PATHS[page].map((d) => <path key={d} d={d} />)}
    </svg>
  );
}

/** Icon chung của khung. */
function Icon({ paths, size = 21 }: { paths: string[]; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths.map((d) => <path key={d} d={d} />)}
    </svg>
  );
}

const ICON_MENU = ["M4 6h16M4 12h16M4 18h16"];
const ICON_CLOSE = ["M6 6l12 12M18 6 6 18"];
const ICON_CHEVRON_DOWN = ["m6 9 6 6 6-6"];
const ICON_PANEL = ["M3 4h18v16H3z", "M9 4v16"];
const ICON_PLUS = ["M12 5v14M5 12h14"];
const ICON_SCALE = [
  "M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z",
];
const ICON_SUN = [
  "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8",
  "M12 2v2M12 20v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
];
const ICON_MOON = ["M20 15.5A8 8 0 0 1 8.5 4 8 8 0 1 0 20 15.5Z"];
const ICON_EXPAND = ["M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5"];
const ICON_SHRINK = ["M8 3v5H3M16 3v5h5M3 16h5v5M21 16h-5v5"];

/** Nhãn điều hướng của một mục (dùng cho rail và title khi thu gọn). */
function pageLabel(page: PageKey, locale: PreviewShellProps["locale"]) {
  return PAGE_LABELS[page][locale];
}

/** Một mục nav trong sidebar. */
function SidebarNavItem({
  page,
  active,
  locale,
  collapsed,
  onSelect,
}: {
  page: PageKey;
  active: boolean;
  locale: PreviewShellProps["locale"];
  collapsed: boolean;
  onSelect: (page: PageKey) => void;
}) {
  const label = pageLabel(page, locale);
  return (
    <button
      type="button"
      className={`preview-shell-nav-link${active ? " active" : ""}`}
      onClick={() => onSelect(page)}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? label : undefined}
      title={collapsed ? label : undefined}
    >
      <PageIcon page={page} />
      {!collapsed && <span className="preview-shell-nav-text">{label}</span>}
    </button>
  );
}

/** Đầu sidebar: thương hiệu + nút thu gọn (desktop). */
function SidebarBrand({
  locale,
  collapsed,
  onToggleCollapse,
}: {
  locale: PreviewShellProps["locale"];
  collapsed: boolean;
  onToggleCollapse?: () => void;
}) {
  const text = SHELL_TEXT[locale];
  return (
    <div className="preview-shell-brand-row">
      <span className="preview-shell-brand">
        <Icon paths={ICON_SCALE} size={29} />
        {!collapsed && <span className="preview-shell-brand-text">{text.brand}</span>}
      </span>
      {onToggleCollapse && (
        <button
          type="button"
          className="preview-shell-round-btn"
          aria-label={collapsed ? text.expand : text.collapse}
          title={collapsed ? text.expand : text.collapse}
          aria-expanded={!collapsed}
          aria-controls="app-shell-sidebar"
          onClick={onToggleCollapse}
        >
          <Icon paths={ICON_PANEL} />
        </button>
      )}
    </div>
  );
}

/** Khối "Gần đây": cho phép trạng thái rỗng (preview chưa có lịch sử thật). */
function RecentsSection({
  locale,
  persona,
  onNavigate,
}: {
  locale: PreviewShellProps["locale"];
  persona: Persona;
  onNavigate: (page: PageKey) => void;
}) {
  const text = SHELL_TEXT[locale];
  // Preview không giữ lịch sử: danh sách luôn rỗng, không giả lập thread thật.
  const recents: Array<{ page: PageKey; label: string }> = [];

  return (
    <div className="preview-shell-recents">
      <div className="preview-shell-recents-head">
        <span className="preview-shell-sidebar-label">{text.recents}</span>
        {persona === "customer" && (
          <button
            type="button"
            className="preview-shell-round-btn small"
            aria-label={text.newChat}
            title={text.newChat}
            onClick={() => onNavigate(DEFAULT_PAGE.customer)}
          >
            <Icon paths={ICON_PLUS} size={17} />
          </button>
        )}
      </div>
      {recents.length === 0 ? (
        <p className="preview-shell-recents-empty">{text.noHistory}</p>
      ) : (
        recents.map((item) => (
          <button
            key={item.page}
            type="button"
            className="preview-shell-recent-link"
            onClick={() => onNavigate(item.page)}
          >
            {item.label}
          </button>
        ))
      )}
    </div>
  );
}

/** Nội dung sidebar (dùng chung cho cột desktop và drawer mobile). */
function SidebarContent({
  persona,
  page,
  locale,
  onNavigate,
  onPersonaChange,
  onReset,
}: {
  persona: Persona;
  page: PageKey;
  locale: PreviewShellProps["locale"];
  onNavigate: (page: PageKey) => void;
  onPersonaChange: (persona: Persona) => void;
  onReset: () => void;
}) {
  const { isDesktop, toggleSidebar, closeDrawer } = useShellContext();
  const text = SHELL_TEXT[locale];

  const handleNavigate = (next: PageKey) => {
    onNavigate(next);
    if (!isDesktop) closeDrawer();
  };

  return (
    <div className="preview-shell-sidebar-inner">
      <SidebarBrand
        locale={locale}
        collapsed={false}
        onToggleCollapse={isDesktop ? toggleSidebar : undefined}
      />
      <nav className="preview-shell-nav" aria-label={text.nav}>
        {/* Danh sách = trang của vai + `system_flow` cuối cùng (pagesForPersona). */}
        {pagesForPersona(persona).map((item) => (
          <SidebarNavItem
            key={item}
            page={item}
            active={item === page}
            locale={locale}
            collapsed={false}
            onSelect={handleNavigate}
          />
        ))}
      </nav>
      <hr className="preview-shell-divider" />
      <RecentsSection locale={locale} persona={persona} onNavigate={handleNavigate} />
      <div className="preview-shell-sidebar-bottom">
        <RoleSwitcher
          persona={persona}
          locale={locale}
          onPersonaChange={(next) => {
            onPersonaChange(next);
            if (!isDesktop) closeDrawer();
          }}
          onReset={onReset}
        />
      </div>
    </div>
  );
}

/** Nội dung rail 74px khi sidebar thu gọn (desktop). */
function RailContent({
  persona,
  page,
  locale,
  onNavigate,
}: {
  persona: Persona;
  page: PageKey;
  locale: PreviewShellProps["locale"];
  onNavigate: (page: PageKey) => void;
}) {
  return (
    <nav className="preview-shell-rail-nav" aria-label={SHELL_TEXT[locale].nav}>
      {pagesForPersona(persona).map((item) => {
        const label = pageLabel(item, locale);
        const active = item === page;
        return (
          <button
            key={item}
            type="button"
            className={`preview-shell-rail-link${active ? " active" : ""}`}
            onClick={() => onNavigate(item)}
            aria-current={active ? "page" : undefined}
            aria-label={label}
            title={label}
          >
            <PageIcon page={item} />
          </button>
        );
      })}
    </nav>
  );
}

/** Topbar: hamburger (mobile), menu chọn trang (≤5 mục đầu), theme, fullscreen. */
function Topbar({
  persona,
  page,
  locale,
  theme,
  isFullscreen,
  onNavigate,
  onThemeChange,
  onToggleFullscreen,
}: {
  persona: Persona;
  page: PageKey;
  locale: PreviewShellProps["locale"];
  theme: Theme;
  isFullscreen: boolean;
  onNavigate: (page: PageKey) => void;
  onThemeChange: (theme: Theme) => void;
  onToggleFullscreen: () => void;
}) {
  const { isDesktop, isDrawerOpen, menuButtonRef, openDrawer } = useShellContext();
  const [menuOpen, setMenuOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const text = SHELL_TEXT[locale];

  // Cùng danh sách với sidebar, tối đa 5 mục đầu (renderModeMenu của V5.5).
  const menuPages = pagesForPersona(persona).slice(0, 5);

  // `restoreFocus = false` khi menu bị đóng bởi thao tác ngoài (click ngoài):
  // lúc đó con trỏ đã ở đích mới, không kéo focus về nút mở nữa.
  const closeMenu = useCallback((restoreFocus = true) => {
    setMenuOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  }, []);

  // Mở drawer phải đóng menu chọn trang, kể cả khi mở bằng Enter/Space trên nút
  // hamburger. Không trả focus: vùng chính (chứa nút mở menu) chuyển sang `inert`.
  const handleOpenDrawer = () => {
    closeMenu(false);
    openDrawer();
  };

  useEffect(() => {
    if (!menuOpen) return;

    const focusTimer = window.setTimeout(() => {
      menuRef.current?.querySelector<HTMLElement>("button")?.focus();
    }, 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      // Chỉ đóng disclosure; không để Escape lan xuống drawer.
      event.stopPropagation();
      closeMenu();
    };

    const onPointerDown = (event: MouseEvent | TouchEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (menuRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      closeMenu(false);
    };

    document.addEventListener("keydown", onKeyDown, true);
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);

    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener("keydown", onKeyDown, true);
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
    };
  }, [menuOpen, closeMenu]);

  return (
    <div className="preview-shell-topbar">
      {!isDesktop && (
        <button
          ref={menuButtonRef}
          type="button"
          className="preview-shell-round-btn"
          aria-label={text.openMenu}
          title={text.openMenu}
          aria-expanded={isDrawerOpen}
          aria-controls="app-shell-sidebar"
          onClick={handleOpenDrawer}
        >
          <Icon paths={ICON_MENU} />
        </button>
      )}

      <div className="preview-shell-mode">
        <button
          ref={triggerRef}
          type="button"
          className="preview-shell-header-mode"
          aria-expanded={menuOpen}
          aria-controls="preview-shell-mode-menu"
          // Tên truy cập luôn chứa trang đang mở, kể cả khi trang nằm ngoài 5 mục
          // đầu của menu (`watch`, `system_flow` của Khách): menu không có mục
          // active nào để trình đọc màn hình báo trang hiện tại.
          aria-label={`${text.choosePage} · ${pageLabel(page, locale)}`}
          onClick={() => (menuOpen ? closeMenu() : setMenuOpen(true))}
        >
          <PageIcon page={page} />
          <span className="preview-shell-header-title">{pageLabel(page, locale)}</span>
          <span className={`preview-shell-chevron${menuOpen ? " open" : ""}`} aria-hidden="true">
            <Icon paths={ICON_CHEVRON_DOWN} size={17} />
          </span>
        </button>
        {menuOpen && (
          <div ref={menuRef} id="preview-shell-mode-menu" className="preview-shell-mode-menu">
            {menuPages.map((item) => {
              const active = item === page;
              return (
                <button
                  key={item}
                  type="button"
                  className={`preview-shell-mode-item${active ? " active" : ""}`}
                  aria-current={active ? "page" : undefined}
                  onClick={() => {
                    onNavigate(item);
                    // Mục vừa chọn (hoặc mục active cũ) có thể bị gỡ khỏi DOM:
                    // trả focus về nút mở menu để focus không rơi về <body>.
                    closeMenu();
                  }}
                >
                  <PageIcon page={item} />
                  <span>{pageLabel(item, locale)}</span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="preview-shell-actions">
        <button
          type="button"
          className="preview-shell-round-btn"
          aria-label={theme === "dark" ? text.themeToLight : text.themeToDark}
          title={theme === "dark" ? text.themeToLight : text.themeToDark}
          onClick={() => onThemeChange(theme === "dark" ? "light" : "dark")}
        >
          <Icon paths={theme === "dark" ? ICON_SUN : ICON_MOON} />
        </button>
        <button
          type="button"
          className="preview-shell-round-btn"
          aria-label={isFullscreen ? text.exitFullscreen : text.fullscreen}
          title={isFullscreen ? text.exitFullscreen : text.fullscreen}
          aria-pressed={isFullscreen}
          onClick={onToggleFullscreen}
        >
          <Icon paths={isFullscreen ? ICON_SHRINK : ICON_EXPAND} />
        </button>
      </div>
    </div>
  );
}

export default function PreviewShell({
  persona,
  locale,
  theme,
  page,
  onNavigate,
  onPersonaChange,
  onThemeChange,
  onReset,
  children,
}: PreviewShellProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const text = SHELL_TEXT[locale];

  // Đồng bộ trạng thái fullscreen theo sự kiện của trình duyệt (không đoán).
  useEffect(() => {
    const sync = () => {
      setIsFullscreen(!!rootRef.current && document.fullscreenElement === rootRef.current);
    };
    sync();
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  const toggleFullscreen = useCallback(async () => {
    const root = rootRef.current;
    if (!root) return;
    try {
      // Chỉ thoát phiên fullscreen do chính root preview mở. Nếu phần tử khác
      // đang fullscreen thì xin phiên cho root, không đóng hộ người khác.
      if (document.fullscreenElement === root) {
        await document.exitFullscreen();
        setStatus(null);
        return;
      }
      if (typeof root.requestFullscreen !== "function") {
        setStatus(text.fullscreenUnsupported);
        return;
      }
      await root.requestFullscreen();
      setStatus(null);
    } catch {
      setStatus(text.fullscreenFailed);
    }
  }, [text.fullscreenFailed, text.fullscreenUnsupported]);

  const fallback = (
    <div className="preview-shell-fallback">
      <h1 className="preview-shell-fallback-title">{pageLabel(page, locale)}</h1>
      <p className="preview-shell-fallback-text">{text.notIntegrated}</p>
    </div>
  );

  return (
    <div
      ref={rootRef}
      className="preview-shell-root"
      data-v55-preview
      data-theme={theme}
      lang={locale}
    >
      <AppShell
        variant="v55-preview"
        className="preview-shell-app"
        contentClassName="preview-shell-content"
        // Nhãn drawer/rail của AppShell theo locale preview (mặc định: tiếng Việt).
        labels={{
          drawerTitle: text.menu,
          closeSidebar: text.closeSidebar,
          collapseSidebar: text.collapse,
          expandSidebar: text.expand,
          sidebarAria: text.sidebar,
        }}
        header={
          <Topbar
            persona={persona}
            page={page}
            locale={locale}
            theme={theme}
            isFullscreen={isFullscreen}
            onNavigate={onNavigate}
            onThemeChange={onThemeChange}
            onToggleFullscreen={toggleFullscreen}
          />
        }
        sidebar={{
          expanded: (
            <SidebarContent
              persona={persona}
              page={page}
              locale={locale}
              onNavigate={onNavigate}
              onPersonaChange={onPersonaChange}
              onReset={onReset}
            />
          ),
          rail: (
            <RailContent
              persona={persona}
              page={page}
              locale={locale}
              onNavigate={onNavigate}
            />
          ),
        }}
      >
        {children ?? fallback}
      </AppShell>
      <p className="preview-shell-status" role="status">
        {status}
      </p>
    </div>
  );
}
export { DEFAULT_PAGE };
