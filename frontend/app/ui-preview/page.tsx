"use client";

/* Trang xem trước V5.5 (`/ui-preview`): onboarding → shell preview.
   - Không gọi API, không tạo phiên thật; storage do `lib/data/preferences`.
   - Khi xong onboarding hoặc reload đã hoàn tất: `system_flow` nếu có lựa chọn,
     còn lại `DEFAULT_PAGE[persona]`. Đổi vai lưu persona mới + `DEFAULT_PAGE` mới.
   - Với `system_flow` không truyền nội dung: `PreviewShell` tự render fallback
     "chưa tích hợp" đã bản địa hóa (tiêu đề + nhãn theo locale), giữ persona cho UI-004c.
   - `onReset` sau xác nhận xóa bản ghi onboarding v2, xóa state cục bộ, về Welcome.
   - Khách có `draft`/`contract` nhận `CustomerDocuments`; hai chế độ giữ bản nháp riêng
     trong state của trang (không storage), reset của shell xóa cả hai.
   - Store hồ sơ mẫu (UI-003a) được tạo một lần cho mỗi phiên mount tại đây; đổi
     mục/vai/theme dùng lại, chỉ reset đã xác nhận mới thay store mới. Không persist.
   - `renderWorkspace` chỉ trả nội dung cho các màn đã nối của Luật sư; đích khác
     để `PreviewShell` giữ fallback "Chưa tích hợp".
   - Toast "coming soon" khi chọn EN/中文 ở ONB-03 rồi bấm Thử luôn/Thiết lập thêm. */

import { useCallback, useEffect, useRef, useState } from "react";

import Onboarding from "@/components/Onboarding";
import PreviewShell, { DEFAULT_PAGE } from "@/components/shell/PreviewShell";
import { renderWorkspace } from "@/components/workspace/WorkspaceRouter";
import ChatWorkspace from "@/components/workspace/customer/ChatWorkspace";
import CustomerDocuments from "@/components/workspace/customer/CustomerDocuments";
import { createMockWorkspaceStore } from "@/lib/data/mock/store";
import type { WorkspaceStore } from "@/lib/data/store";
import {
  DEFAULT_UX_PREFERENCES,
  readPreferences,
  resetPreferences,
  savePreferences,
  type FeatureId,
  type UxPreferences,
} from "@/lib/data/preferences";
import type { Locale, PageKey, Persona, Theme } from "@/lib/data/types";

type WorkspaceState = "onboarding" | "workspace" | "system-flow";

function hasSystemFlow(features: FeatureId[]): boolean {
  return features.includes("system_flow");
}

function defaultPageFor(persona: Persona): PageKey {
  return DEFAULT_PAGE[persona];
}

// Chuẩn hóa locale từ storage: bản ghi v2 hợp lệ có en/zh ⇒ ép về vi, lưu lại.
function normalizeLocaleFromStorage(stored: UxPreferences): UxPreferences {
  if (stored.onboarded && (stored.locale === "en" || stored.locale === "zh")) {
    const normalized = { ...stored, locale: "vi" as Locale };
    savePreferences(normalized);
    return normalized;
  }
  return stored;
}

/** Icon bánh răng của toast — markup như `icon('settings')` trong HTML V5.5
    (`paths` bên đó không khai báo `settings`; ở đây vẽ đúng hình bánh răng). */
const SOON_ICON_PATHS = [
  "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  "M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z",
];

/** Toast "coming soon" — copy từ HTML V5.5 (`showSoon`): headline EN/中文 + dòng phụ VI. */
function showSoonToast(locale: Locale): { headline: string; subline: string } | null {
  const messages = {
    en: [
      "English version is coming soon",
      "Phiên bản tiếng Anh đang trong quá trình hoàn thiện, tạm hiển thị tiếng Việt",
    ] as const,
    zh: [
      "中文版本即将推出",
      "Phiên bản tiếng Trung đang trong quá trình hoàn thiện, tạm hiển thị tiếng Việt",
    ] as const,
  };
  const key = locale as "en" | "zh";
  const m = messages[key];
  if (!m) return null;
  return { headline: m[0], subline: m[1] };
}

export default function UiPreviewPage() {
  const [hydrated, setHydrated] = useState(false);
  const [workspaceState, setWorkspaceState] = useState<WorkspaceState>("onboarding");

  const [prefs, setPrefs] = useState<UxPreferences>(DEFAULT_UX_PREFERENCES);
  const [page, setPage] = useState<PageKey>("chat");

  // Bản nháp của Khách do trang giữ: đổi mục/vai rồi quay lại trong phiên vẫn còn.
  // Chỉ nằm trong memory, không ghi localStorage. Soạn văn bản và kiểm tra hợp đồng
  // là hai chế độ độc lập nên mỗi chế độ một bản nháp riêng.
  const [customerDraft, setCustomerDraft] = useState("");
  const [documentDrafts, setDocumentDrafts] = useState({
    draft: "",
    contract: "",
  });

  // Một store hồ sơ mẫu cho mỗi phiên mount; lazy state để không tạo lại khi
  // đổi mục/vai/theme. Chỉ reset đã xác nhận mới thay bằng store mới.
  const [workspaceStore, setWorkspaceStore] = useState<WorkspaceStore>(
    createMockWorkspaceStore,
  );

  // Toast state
  const [toast, setToast] = useState<{ headline: string; subline: string } | null>(null);
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const completedRef = useRef(false);
  const resetConfirmedRef = useRef(false);

  // Chỉ đọc storage sau khi mount: tránh flash wizard khi đã hoàn tất (và lệch SSR).
  useEffect(() => {
    const stored = readPreferences();
    const normalized = normalizeLocaleFromStorage(stored);
    setPrefs(normalized);
    if (normalized.onboarded) {
      setWorkspaceState("workspace");
      const startPage = hasSystemFlow(normalized.features)
        ? "system_flow"
        : defaultPageFor(normalized.selected_persona);
      setPage(startPage);
    }
    setHydrated(true);
  }, []);

  // Cleanup toast timer on unmount
  useEffect(() => {
    return () => {
      if (toastTimerRef.current) {
        clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const handleComplete = useCallback((next: UxPreferences) => {
    if (completedRef.current) return;
    completedRef.current = true;
    savePreferences(next);
    setPrefs(next);
    const startPage = hasSystemFlow(next.features)
      ? "system_flow"
      : defaultPageFor(next.selected_persona);
    setPage(startPage);
    setWorkspaceState("workspace");
  }, []);

  const handleNavigate = useCallback((nextPage: PageKey) => {
    setPage(nextPage);
  }, []);

  const handlePersonaChange = useCallback((nextPersona: Persona) => {
    const nextPrefs: UxPreferences = {
      ...prefs,
      selected_persona: nextPersona,
      onboarded: true,
    };
    savePreferences(nextPrefs);
    setPrefs(nextPrefs);
    setPage(defaultPageFor(nextPersona));
    setWorkspaceState("workspace");
  }, [prefs]);

  const handleThemeChange = useCallback((nextTheme: Theme) => {
    const nextPrefs: UxPreferences = { ...prefs, theme: nextTheme };
    savePreferences(nextPrefs);
    setPrefs(nextPrefs);
  }, [prefs]);

  const handleReset = useCallback(() => {
    if (resetConfirmedRef.current) return;
    resetConfirmedRef.current = true;

    const confirmed = window.confirm(
      "Xóa toàn bộ trạng thái và bắt đầu lại?",
    );
    if (!confirmed) {
      resetConfirmedRef.current = false;
      return;
    }
    resetPreferences();
    // Reset về Welcome: tắt toast đang hiện và hủy timer, tránh toast sống sang Welcome.
    if (toastTimerRef.current) {
      clearTimeout(toastTimerRef.current);
      toastTimerRef.current = null;
    }
    setToast(null);
    // Reset chỉ xóa bản ghi onboarding v2: giữ theme preview đang dùng (key riêng),
    // để hoàn tất wizard lại không ghi đè theme đã lưu thành sáng.
    setPrefs({ ...DEFAULT_UX_PREFERENCES, features: [], theme: prefs.theme });
    setCustomerDraft("");
    setDocumentDrafts({ draft: "", contract: "" });
    // Reset đã xác nhận thay store mới để phiên sau không còn dữ liệu đã sửa.
    setWorkspaceStore(createMockWorkspaceStore());
    setPage("chat");
    setWorkspaceState("onboarding");
    completedRef.current = false;
    resetConfirmedRef.current = false;
  }, [prefs.theme]);

  // Handler cho ONB-03: khi chọn EN/中文 và bấm Thử luôn/Thiết lập thêm
  const handleSetupAction = useCallback((selectedLocale: Locale) => {
    const toastContent = showSoonToast(selectedLocale);
    if (toastContent) {
      setToast(toastContent);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
      toastTimerRef.current = setTimeout(() => setToast(null), 4500);
    }
    // Locale hiệu lực luôn là vi cho các bước sau
    // Onboarding component sẽ xử lý việc set locale = vi trước khi chuyển bước
  }, []);

  if (!hydrated) {
    return <div className="ui-preview-loading" aria-busy="true" />;
  }

  return (
    <>
      {workspaceState === "onboarding" ? (
        <Onboarding
          initial={{
            ...prefs,
            onboarded: false,
            theme: prefs.theme,
          }}
          onComplete={handleComplete}
          onSetupAction={handleSetupAction}
        />
      ) : (
        <PreviewShell
          persona={prefs.selected_persona}
          locale={prefs.locale}
          theme={prefs.theme}
          page={page}
          onNavigate={handleNavigate}
          onPersonaChange={handlePersonaChange}
          onThemeChange={handleThemeChange}
          onReset={handleReset}
        >
          {prefs.selected_persona === "customer" && (page === "chat" || page === "research") ? (
            <ChatWorkspace
              mode={page}
              draft={customerDraft}
              onDraftChange={setCustomerDraft}
            />
          ) : prefs.selected_persona === "customer" &&
            (page === "draft" || page === "contract") ? (
            <CustomerDocuments
              mode={page}
              draft={documentDrafts[page]}
              onDraftChange={(next) =>
                setDocumentDrafts((prev) => ({ ...prev, [page]: next }))
              }
            />
          ) : (
            renderWorkspace({
              persona: prefs.selected_persona,
              page,
              store: workspaceStore,
              onNavigate: handleNavigate,
            })
          )}
        </PreviewShell>
      )}
      {/* Toast đặt một lần ở page (như `#toast` của HTML) nên sống qua chuyển bước và
          lúc wizard chuyển sang shell. Bọc trong [data-v55-preview] đúng như CSS scope:
          `.toast` là phần tử con của marker, route khác không mang marker nên không đổi. */}
      <div data-v55-preview>
        {toast && (
          <div className="toast soon" role="status" aria-live="polite">
            <span className="soon-ic">
              <svg
                className="icon"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.85"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                {SOON_ICON_PATHS.map((d) => (
                  <path key={d} d={d} />
                ))}
              </svg>
            </span>
            <span>
              {toast.headline}
              <small>{toast.subline}</small>
            </span>
          </div>
        )}
      </div>
    </>
  );
}
