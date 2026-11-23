"use client";

/* Trang xem trước onboarding cục bộ (`/ui-preview`): không gọi API, không tạo
   phiên thật. UI-002b sẽ thay đích tạm bằng không gian làm việc thật. */

import { useCallback, useEffect, useState } from "react";

import Onboarding from "@/components/Onboarding";
import {
  DEFAULT_PREFERENCES,
  LOCALE_OPTIONS,
  featureLabel,
  readOnboarding,
  roleLabel,
  saveOnboarding,
  type OnboardingPreferences,
} from "@/lib/mock/onboarding";

export default function UiPreviewPage() {
  const [hydrated, setHydrated] = useState(false);
  const [prefs, setPrefs] = useState<OnboardingPreferences | null>(null);
  const [done, setDone] = useState(false);

  // Chỉ đọc storage sau khi mount: tránh flash wizard khi đã hoàn tất (và lệch SSR).
  useEffect(() => {
    const stored = readOnboarding();
    setPrefs(stored);
    setDone(stored !== null);
    setHydrated(true);
  }, []);

  const handleComplete = useCallback((next: OnboardingPreferences) => {
    saveOnboarding(next);
    setPrefs(next);
    setDone(true);
  }, []);

  if (!hydrated) {
    return <div className="ui-preview-loading" aria-busy="true" />;
  }

  if (done && prefs) {
    const localeName =
      LOCALE_OPTIONS.find((option) => option.id === prefs.locale)?.label ?? prefs.locale;
    return (
      <main className="ui-preview-workspace" data-ui-preview-workspace lang={prefs.locale}>
        <p className="ui-preview-badge">Bản xem trước · UI-002a</p>
        <h1 tabIndex={-1}>Không gian làm việc (bản xem trước)</h1>
        <p className="ui-preview-lead">
          Đây là đích tạm của bản xem trước cục bộ; UI-002b sẽ thay bằng không gian làm việc thật.
        </p>
        <dl className="ui-preview-facts">
          <div>
            <dt>Vai trò</dt>
            <dd>{roleLabel(prefs.role, prefs.locale)}</dd>
          </div>
          <div>
            <dt>Ngôn ngữ</dt>
            <dd>{localeName}</dd>
          </div>
          <div>
            <dt>Tính năng đã chọn</dt>
            <dd>
              {prefs.features.length === 0
                ? "Chưa chọn"
                : prefs.features.map((feature) => featureLabel(feature, prefs.locale)).join(" · ")}
            </dd>
          </div>
        </dl>
      </main>
    );
  }

  return <Onboarding initial={prefs ?? DEFAULT_PREFERENCES} onComplete={handleComplete} />;
}
