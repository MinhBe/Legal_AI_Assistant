"use client";

/* RoleSwitcher: popover mở lên từ đáy sidebar (`.account-toggle`/`#accountMenu`
   của V5.5). Chỉ điều khiển bằng callback của cha: không ghi storage, không
   đổi route, không gọi API. "Bắt đầu lại" phải xác nhận rồi mới gọi onReset. */

import { useCallback, useEffect, useRef, useState } from "react";

import { useShellContext } from "@/components/AppShell";
import {
  PERSONA_LABELS,
  SHELL_TEXT,
  type Persona,
  type RoleSwitcherProps,
} from "@/lib/data/types";

const ROLE_ORDER: Persona[] = ["customer", "lawyer", "admin", "dev"];

/** Icon của từng vai đúng mẫu `roles[].i` trong V5.5: user/scale/shield/code.
 *  Icon chỉ để trang trí (`aria-hidden`), nhãn chữ bên cạnh mới là tên truy cập. */
const ROLE_ICON_PATHS: Record<Persona, string[]> = {
  customer: ["M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8", "M4 21c0-4.5 3-7 8-7s8 2.5 8 7"],
  lawyer: ["M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z"],
  admin: ["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z", "m9 12 2 2 4-4"],
  dev: ["m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18"],
};

/** Icon nhỏ dùng trong switcher (cùng nét với V5.5). */
function Icon({ paths, size = 18 }: { paths: string[]; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths.map((d) => <path key={d} d={d} />)}
    </svg>
  );
}

const ICON_CHEVRON = ["m6 9 6 6 6-6"];
const ICON_CHECK = ["m5 12 4 4L19 6"];
const ICON_RESET = [
  "M20 7v5h-5M4 17v-5h5M5 10a8 8 0 0 1 14-3l1 5M4 12l1 5a8 8 0 0 0 14-3",
];

export default function RoleSwitcher({ persona, locale, onPersonaChange, onReset }: RoleSwitcherProps) {
  const { isDesktop, isDrawerOpen, isSidebarExpanded } = useShellContext();
  const [open, setOpen] = useState(false);
  const [confirmingReset, setConfirmingReset] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  const text = SHELL_TEXT[locale];
  const personaLabel = PERSONA_LABELS[persona][locale];

  /** Đóng popover. Chỉ trả focus khi người dùng chủ động đóng (Escape/nút mở);
   *  các đường đóng khác (click ngoài, drawer đóng, sidebar thu gọn) không được
   *  kéo focus về nút có thể đã bị ẩn hoặc đang `inert`. */
  const close = useCallback((restoreFocus = true) => {
    setOpen(false);
    setConfirmingReset(false);
    if (restoreFocus) triggerRef.current?.focus();
  }, []);

  // Drawer vừa đóng (nút X, Enter/Space trên nút X, backdrop, điều hướng, resize
  // lên desktop) thì popover cũng phải đóng: nếu không, disclosure đã ẩn vẫn bắt
  // Escape và kéo focus về nút không còn dùng được. Mở lại drawer không mở lại
  // popover vì state đã về false.
  const wasDrawerOpenRef = useRef(isDrawerOpen);
  useEffect(() => {
    const wasOpen = wasDrawerOpenRef.current;
    wasDrawerOpenRef.current = isDrawerOpen;
    if (wasOpen && !isDrawerOpen) close(false);
  }, [isDrawerOpen, close]);

  // Tương tự khi thu gọn sidebar desktop: sidebar bị `display:none`, popover bên
  // trong cũng ẩn theo.
  const wasExpandedRef = useRef(isSidebarExpanded);
  useEffect(() => {
    const wasExpanded = wasExpandedRef.current;
    wasExpandedRef.current = isSidebarExpanded;
    if (isDesktop && wasExpanded && !isSidebarExpanded) close(false);
  }, [isDesktop, isSidebarExpanded, close]);

  // Đưa focus vào mục đầu mỗi lần popover mở (không chạy lại khi đổi bước).
  useEffect(() => {
    if (!open) return;
    const focusTimer = window.setTimeout(() => {
      const first = popoverRef.current?.querySelector<HTMLElement>("button");
      (first ?? popoverRef.current)?.focus();
    }, 0);
    return () => window.clearTimeout(focusTimer);
  }, [open]);

  // Khi hiện bước xác nhận, nút "Bắt đầu lại" bị gỡ khỏi DOM nên đưa focus vào
  // nút đầu của bước xác nhận.
  useEffect(() => {
    if (!open || !confirmingReset) return;
    const focusTimer = window.setTimeout(() => {
      popoverRef.current?.querySelector<HTMLElement>(".role-switcher-confirm button")?.focus();
    }, 0);
    return () => window.clearTimeout(focusTimer);
  }, [open, confirmingReset]);

  // Escape đóng disclosure trước (capture + stopPropagation) nên Escape thứ nhất
  // không chạm tới drawer; Escape tiếp theo (khi popover đã đóng) mới đóng drawer.
  useEffect(() => {
    if (!open) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      close();
    };

    const onPointerDown = (event: MouseEvent | TouchEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (popoverRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      // Con trỏ đã ở đích mới: không kéo focus về nút mở.
      close(false);
    };

    document.addEventListener("keydown", onKeyDown, true);
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);

    return () => {
      document.removeEventListener("keydown", onKeyDown, true);
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
    };
  }, [open, close]);

  const handleSelectRole = (next: Persona) => {
    close();
    if (next !== persona) onPersonaChange(next);
  };

  return (
    <div className="role-switcher">
      <button
        ref={triggerRef}
        type="button"
        className="role-switcher-trigger"
        aria-expanded={open}
        aria-controls="role-switcher-popover"
        aria-label={`${personaLabel} · ${text.changeRole}`}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <Icon paths={ROLE_ICON_PATHS.customer} size={22} />
        <span className="role-switcher-name">{personaLabel}</span>
        <span className="role-switcher-arrow"><Icon paths={ICON_CHEVRON} size={16} /></span>
      </button>

      {open && (
        <div
          ref={popoverRef}
          id="role-switcher-popover"
          className="role-switcher-popover"
          role="dialog"
          aria-label={text.rolesTitle}
          tabIndex={-1}
        >
          <div className="role-switcher-title">{text.rolesTitle}</div>
          {ROLE_ORDER.map((role) => {
            const active = role === persona;
            return (
              <button
                key={role}
                type="button"
                className={`role-switcher-item${active ? " active" : ""}`}
                aria-current={active ? "true" : undefined}
                onClick={() => handleSelectRole(role)}
              >
                <span className="role-switcher-item-icon">
                  <Icon paths={ROLE_ICON_PATHS[role]} size={18} />
                </span>
                <span className="role-switcher-item-label">{PERSONA_LABELS[role][locale]}</span>
                {active && (
                  <span className="role-switcher-item-check" aria-hidden="true">
                    <Icon paths={ICON_CHECK} size={17} />
                  </span>
                )}
              </button>
            );
          })}
          <div className="role-switcher-sep" role="presentation" />
          {confirmingReset ? (
            <div className="role-switcher-confirm" role="group" aria-label={text.reset}>
              <p className="role-switcher-confirm-text">{text.resetQuestion}</p>
              <div className="role-switcher-confirm-actions">
                <button
                  type="button"
                  className="role-switcher-btn"
                  onClick={() => setConfirmingReset(false)}
                >
                  {text.cancel}
                </button>
                <button
                  type="button"
                  className="role-switcher-btn primary"
                  onClick={() => {
                    close();
                    onReset();
                  }}
                >
                  {text.confirm}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className="role-switcher-item"
              onClick={() => setConfirmingReset(true)}
            >
              <span className="role-switcher-item-icon">
                <Icon paths={ICON_RESET} size={18} />
              </span>
              <span className="role-switcher-item-label">{text.reset}</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
