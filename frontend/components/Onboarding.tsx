"use client";

/* Wizard onboarding V5.5 của `/ui-preview`: điều phối bước, timer warm-up và
   callback hoàn tất. Nội dung/copy từng bước nằm ở `components/onboarding/Steps`.
   Không gọi API, không tạo phiên thật; storage do `lib/data/preferences` lo. */

import { useCallback, useEffect, useRef, useState } from "react";

import type { FeatureId, UxPreferences } from "@/lib/data/preferences";
import type { Locale, Persona } from "@/lib/data/types";

import {
  COPY,
  FeaturesStep,
  PersonaStep,
  SetupStep,
  STEP_INDEX,
  WarmupStep,
  WelcomeStep,
  type Step,
} from "./onboarding/Steps";

/** Nhịp timer cố định: 10% mỗi 150ms ⇒ 100% sau ~1,5 giây (≤ 3 giây). */
const WARMUP_STEP = 10;
const WARMUP_INTERVAL_MS = 150;
const WARMUP_OPEN_DELAY_MS = 400;

type Props = {
  /** Tùy chọn hiện tại do page đọc từ storage (hoặc mặc định). */
  initial: UxPreferences;
  /** Chỉ được gọi một lần khi người dùng hoàn tất wizard. */
  onComplete: (next: UxPreferences) => void;
  /** Gọi khi bấm "Thử luôn" hoặc "Thiết lập thêm" ở ONB-03 với locale EN/中文. */
  onSetupAction?: (selectedLocale: Locale) => void;
};

export default function Onboarding({ initial, onComplete, onSetupAction }: Props) {
  const [step, setStep] = useState<Step>("welcome");
  const [persona, setPersona] = useState<Persona>(initial.selected_persona);
  const [locale, setLocale] = useState<Locale>(initial.locale);
  const [features, setFeatures] = useState<FeatureId[]>(initial.features);
  const [percent, setPercent] = useState(0);

  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const completedRef = useRef(false);

  const t = COPY[locale];

  // Handler chung cho "Thử luôn" và "Thiết lập thêm" ở ONB-03
  const handleSetupAction = useCallback(() => {
    if (locale !== "vi" && onSetupAction) {
      onSetupAction(locale);
    }
    // Locale hiệu lực cho các bước sau luôn là vi
    setLocale("vi");
  }, [locale, onSetupAction]);

  useEffect(() => {
    // Chỉ chuyển focus sau khi đổi bước, để trình đọc màn hình đọc tiêu đề mới.
    headingRef.current?.focus();
  }, [step]);

  const finish = useCallback(() => {
    if (completedRef.current) return;
    completedRef.current = true;
    onComplete({
      ...initial,
      onboarded: true,
      selected_persona: persona,
      locale,
      features: [...features],
    });
  }, [features, initial, locale, onComplete, persona]);

  useEffect(() => {
    if (step !== "warmup") return;
    let value = 0;
    setPercent(0);
    const timer = window.setInterval(() => {
      value = Math.min(100, value + WARMUP_STEP);
      setPercent(value);
      if (value >= 100) window.clearInterval(timer);
    }, WARMUP_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [step]);

  useEffect(() => {
    if (step !== "warmup" || percent < 100) return;
    const timer = window.setTimeout(finish, WARMUP_OPEN_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [finish, percent, step]);

  const toggleFeature = (feature: FeatureId) => {
    setFeatures((current) =>
      current.includes(feature)
        ? current.filter((item) => item !== feature)
        : [...current, feature],
    );
  };

  const activeIndex = STEP_INDEX[step];

  return (
    <div
      className="onboard"
      data-onboarding
      data-v55-preview
      data-theme={initial.theme}
      lang={locale}
    >
      <div
        className={`onboard-layout${step === "welcome" ? " welcome-screen" : ""}`}
        lang={locale}
      >
        <header className="onboard-head">
          <div className="onboard-progress" role="group" aria-label={t.progress}>
            {[0, 1, 2, 3, 4].map((index) => (
              <span key={index} className={index <= activeIndex ? "done" : undefined} />
            ))}
          </div>
        </header>

        <main className="onboard-body" aria-live="polite">
          {step === "welcome" && (
            <WelcomeStep locale={locale} t={t} headingRef={headingRef} />
          )}

          {step === "role" && (
            <PersonaStep
              locale={locale}
              t={t}
              headingRef={headingRef}
              value={persona}
              onChange={setPersona}
            />
          )}

          {step === "setup" && (
            <SetupStep
              locale={locale}
              t={t}
              headingRef={headingRef}
              value={locale}
              onChange={setLocale}
            />
          )}

          {step === "features" && (
            <FeaturesStep
              locale={locale}
              t={t}
              headingRef={headingRef}
              value={features}
              onToggle={toggleFeature}
            />
          )}

          {step === "warmup" && (
            <WarmupStep locale={locale} t={t} headingRef={headingRef} percent={percent} />
          )}
        </main>

        <footer className="onboard-footer">
          {step === "welcome" && (
            <button type="button" className="primary" onClick={() => setStep("role")}>
              {t.start}
            </button>
          )}

          {step === "role" && (
            <button type="button" className="primary" onClick={() => setStep("setup")}>
              {t.next}
            </button>
          )}

          {step === "setup" && (
            <>
              <button
                type="button"
                className="secondary"
                onClick={() => {
                  handleSetupAction();
                  setStep("warmup");
                }}
              >
                {t.tryNow}
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => {
                  handleSetupAction();
                  setStep("features");
                }}
              >
                {t.more}
              </button>
            </>
          )}

          {step === "features" && (
            <>
              <button type="button" className="secondary" onClick={() => setStep("warmup")}>
                {t.skip}
              </button>
              <button type="button" className="primary" onClick={() => setStep("warmup")}>
                {t.next}
              </button>
            </>
          )}

          {step === "warmup" && (
            <button type="button" className="primary" disabled={percent < 100} onClick={finish}>
              {t.endWarm}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
}
