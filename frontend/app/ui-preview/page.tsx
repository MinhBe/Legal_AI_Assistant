"use client";

/* Trang xem trước V5.5 (`/ui-preview`): onboarding → shell preview.
   - Không gọi API, không tạo phiên thật; storage do `lib/data/preferences`.
   - Khi xong onboarding hoặc reload đã hoàn tất: `system_flow` nếu có lựa chọn,
     còn lại `DEFAULT_PAGE[persona]`. Đổi vai lưu persona mới + `DEFAULT_PAGE` mới.
   - `system_flow` hiển thị đích tạm "Chưa tích hợp", giữ persona cho UI-004c.
   - `onReset` sau xác nhận xóa bản ghi onboarding v2, xóa state cục bộ, về Welcome. */

import { useCallback, useEffect, useRef, useState } from "react";

import Onboarding from "@/components/Onboarding";
import PreviewShell, { DEFAULT_PAGE } from "@/components/shell/PreviewShell";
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

function isSystemFlowPage(page: PageKey): boolean {
  return page === "system_flow";
}

export default function UiPreviewPage() {
  const [hydrated, setHydrated] = useState(false);
  const [workspaceState, setWorkspaceState] = useState<WorkspaceState>("onboarding");

  const [prefs, setPrefs] = useState<UxPreferences>(DEFAULT_UX_PREFERENCES);
  const [page, setPage] = useState<PageKey>("chat");

  const completedRef = useRef(false);
  const resetConfirmedRef = useRef(false);

  // Chỉ đọc storage sau khi mount: tránh flash wizard khi đã hoàn tất (và lệch SSR).
  useEffect(() => {
    const stored = readPreferences();
    setPrefs(stored);
    if (stored.onboarded) {
      setWorkspaceState("workspace");
      const startPage = hasSystemFlow(stored.features)
        ? "system_flow"
        : defaultPageFor(stored.selected_persona);
      setPage(startPage);
    }
    setHydrated(true);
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
    // Reset chỉ xóa bản ghi onboarding v2: giữ theme preview đang dùng (key riêng),
    // để hoàn tất wizard lại không ghi đè theme đã lưu thành sáng.
    setPrefs({ ...DEFAULT_UX_PREFERENCES, features: [], theme: prefs.theme });
    setPage("chat");
    setWorkspaceState("onboarding");
    completedRef.current = false;
    resetConfirmedRef.current = false;
  }, [prefs.theme]);

  // Khi page là system_flow nhưng không phải workspaceState === "system-flow",
  // vẫn render PreviewShell (đích tạm "Chưa tích hợp" do children fallback).
  // Không dùng iframe hay route thật.

  if (!hydrated) {
    return <div className="ui-preview-loading" aria-busy="true" />;
  }

  if (workspaceState === "onboarding") {
    return (
      <Onboarding
        initial={{
          ...prefs,
          onboarded: false,
          theme: prefs.theme,
        }}
        onComplete={handleComplete}
      />
    );
  }

  return (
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
      {isSystemFlowPage(page) ? (
        <div className="preview-shell-fallback">
          <h1 className="preview-shell-fallback-title">Hiểu hệ thống</h1>
          <p className="preview-shell-fallback-text">Chưa tích hợp</p>
        </div>
      ) : null}
    </PreviewShell>
  );
}