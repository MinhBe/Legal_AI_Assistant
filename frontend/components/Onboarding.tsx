"use client";

/* Wizard onboarding cục bộ của `/ui-preview`, dựng theo prototype
   `docs/ba/lawvn_uiux_trai_nghiem.html`. Không gọi API, không tạo phiên thật. */

import { useCallback, useEffect, useRef, useState } from "react";

import {
  FEATURE_OPTIONS,
  LOCALE_OPTIONS,
  ROLE_OPTIONS,
  type OnboardingFeature,
  type OnboardingLocale,
  type OnboardingPreferences,
  type OnboardingRole,
} from "@/lib/mock/onboarding";

type Step = "welcome" | "role" | "setup" | "features" | "warmup";

const STEP_INDEX: Record<Step, number> = {
  welcome: 0,
  role: 1,
  setup: 2,
  features: 3,
  warmup: 4,
};

const WARMUP_ROWS: { min: number }[] = [{ min: 28 }, { min: 63 }, { min: 99 }];

/** Nhịp timer cố định: 10% mỗi 150ms ⇒ 100% sau ~1,5 giây (≤ 3 giây). */
const WARMUP_STEP = 10;
const WARMUP_INTERVAL_MS = 150;
const WARMUP_OPEN_DELAY_MS = 400;

type Copy = {
  progress: string;
  start: string;
  welcome: string;
  welcomeSub: string;
  roleQ: string;
  roleSub: string;
  next: string;
  setupQ: string;
  setupSub: string;
  tryNow: string;
  more: string;
  featureQ: string;
  featureSub: string;
  skip: string;
  warmQ: string;
  warmSub: string;
  endWarm: string;
  simulated: string;
  warmRows: [string, string, string];
};

const COPY: Record<OnboardingLocale, Copy> = {
  vi: {
    progress: "Tiến độ thiết lập",
    start: "Bắt đầu",
    welcome: "Xin chào, tôi là Trợ lý pháp luật",
    welcomeSub: "Tôi hỗ trợ tra cứu, rà soát và soạn thảo pháp lý nhanh chóng.",
    roleQ: "Bạn muốn demo ở vị trí nào?",
    roleSub: "Chọn vai trò để xem giao diện và tính năng phù hợp.",
    next: "Tiếp tục",
    setupQ: "Thiết lập nhanh để bắt đầu",
    setupSub: "Chọn ngôn ngữ bạn muốn sử dụng. Bạn có thể khám phá ngay hoặc thiết lập thêm.",
    tryNow: "Thử luôn",
    more: "Thiết lập thêm",
    featureQ: "Bạn muốn tôi hướng dẫn tính năng nào?",
    featureSub: "Chọn các tính năng bạn muốn khám phá trước.",
    skip: "Bỏ qua",
    warmQ: "Đang chuẩn bị không gian làm việc",
    warmSub: "Thiết lập giao diện và các công cụ cho lựa chọn của bạn.",
    endWarm: "Mở không gian làm việc",
    simulated: "Mô phỏng cục bộ — không kết nối máy chủ.",
    warmRows: [
      "Chuẩn bị giao diện",
      "Thiết lập vai trò và ngôn ngữ",
      "Khởi tạo các công cụ trên trình duyệt",
    ],
  },
  en: {
    progress: "Setup progress",
    start: "Start",
    welcome: "Hello, I am your Legal Assistant",
    welcomeSub: "I help you research, review, and draft legal documents.",
    roleQ: "Which role would you like to explore?",
    roleSub: "Choose a role to preview its interface and tools.",
    next: "Continue",
    setupQ: "Quick setup",
    setupSub: "Select a language. You can start immediately or explore a guided setup.",
    tryNow: "Try now",
    more: "Set up more",
    featureQ: "Which feature should I show you?",
    featureSub: "Select features you want to explore.",
    skip: "Skip",
    warmQ: "Preparing your workspace",
    warmSub: "Configuring your interface and tools.",
    endWarm: "Open workspace",
    simulated: "Local simulation — no server connection.",
    warmRows: [
      "Preparing interface",
      "Setting role and language",
      "Initializing browser tools",
    ],
  },
  zh: {
    progress: "设置进度",
    start: "开始",
    welcome: "你好，我是法律助手",
    welcomeSub: "我可以帮助您检索法规、审查合同及起草文件。",
    roleQ: "您想体验哪个角色？",
    roleSub: "选择角色以体验相关界面和功能。",
    next: "继续",
    setupQ: "快速设置",
    setupSub: "选择语言。可以立即开始或继续设置。",
    tryNow: "立即体验",
    more: "继续设置",
    featureQ: "您希望了解哪些功能？",
    featureSub: "选择您感兴趣的功能。",
    skip: "跳过",
    warmQ: "正在准备工作区",
    warmSub: "正在配置界面和工具。",
    endWarm: "打开工作区",
    simulated: "本地模拟 — 未连接服务器。",
    warmRows: ["准备界面", "设置角色和语言", "初始化浏览器工具"],
  },
};

const ICON_PATHS: Record<string, string> = {
  user: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM4 21c0-4.5 3-7 8-7s8 2.5 8 7",
  users:
    "M16 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M11 4a4 4 0 0 1 0 8M21 20v-2a4 4 0 0 0-3-3.87",
  gem: "m7 3-5 7 10 11 10-11-5-7H7ZM2 10h20M7 3l5 18 5-18",
  scale: "M12 3v18M5 7h14M4 20h16M7 7 3 15h8L7 7Zm10 0-4 8h8l-4-8Z",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Zm-3-10 2 2 4-4",
  code: "m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18",
  globe: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20ZM2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm5 12 5 5",
  file: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 12h8M8 16h8",
  pen: "m15 5 4 4M4 20l4.4-.8L20 7.6 16.4 4 4.8 15.6 4 20Z",
  calc: "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm1 4h8M8 11h2M14 11h2M8 15h2M14 15h2M8 19h2M14 19h2",
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4",
  check: "m5 12 4 4L19 6",
  refresh: "M20 7v5h-5M4 17v-5h5M5 10a8 8 0 0 1 14-3l1 5M4 12l1 5a8 8 0 0 0 14-3",
};

function Icon({ name }: { name: string }) {
  return (
    <svg className="onboard-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={ICON_PATHS[name] ?? ICON_PATHS.user} />
    </svg>
  );
}

type Props = {
  /** Tùy chọn hiện tại do page đọc từ storage (hoặc mặc định). */
  initial: OnboardingPreferences;
  /** Chỉ được gọi một lần khi người dùng hoàn tất wizard. */
  onComplete: (next: OnboardingPreferences) => void;
};

export default function Onboarding({ initial, onComplete }: Props) {
  const [step, setStep] = useState<Step>("welcome");
  const [role, setRole] = useState<OnboardingRole>(initial.role);
  const [locale, setLocale] = useState<OnboardingLocale>(initial.locale);
  const [features, setFeatures] = useState<OnboardingFeature[]>(initial.features);
  const [percent, setPercent] = useState(0);

  const headingRef = useRef<HTMLHeadingElement | null>(null);
  const completedRef = useRef(false);

  const t = COPY[locale];

  useEffect(() => {
    // Chỉ chuyển focus sau khi đổi bước, để trình đọc màn hình đọc tiêu đề mới.
    headingRef.current?.focus();
  }, [step]);

  const finish = useCallback(() => {
    if (completedRef.current) return;
    completedRef.current = true;
    onComplete({ role, locale, features: [...features] });
  }, [features, locale, onComplete, role]);

  useEffect(() => {
    if (step !== "warmup") return;
    let value = 0;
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

  const toggleFeature = (feature: OnboardingFeature) => {
    setFeatures((current) =>
      current.includes(feature)
        ? current.filter((item) => item !== feature)
        : [...current, feature],
    );
  };

  const activeIndex = STEP_INDEX[step];

  return (
    <div className="onboard" data-onboarding>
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
            <>
              <div className="welcome-hand" aria-hidden="true">
                👋
              </div>
              <h1 ref={headingRef} tabIndex={-1}>
                {t.welcome}
              </h1>
              <p>{t.welcomeSub}</p>
            </>
          )}

          {step === "role" && (
            <>
              <div className="onboard-mark">
                <Icon name="scale" />
              </div>
              <h1 ref={headingRef} tabIndex={-1}>
                {t.roleQ}
              </h1>
              <p>{t.roleSub}</p>
              <div className="role-choice-list" role="group" aria-label={t.roleQ}>
                {ROLE_OPTIONS.map((option) => {
                  const selected = option.id === role;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      className={`role-choice${selected ? " selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => setRole(option.id)}
                    >
                      <span className="choice-symbol">
                        <Icon name={option.icon} />
                      </span>
                      <span className="choice-label">{option.label[locale]}</span>
                      <span className="role-check">{selected ? <Icon name="check" /> : null}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {step === "setup" && (
            <>
              <div className="onboard-mark">
                <Icon name="globe" />
              </div>
              <h1 ref={headingRef} tabIndex={-1}>
                {t.setupQ}
              </h1>
              <p>{t.setupSub}</p>
              <div className="language-wrap" role="group" aria-label={t.setupQ}>
                {LOCALE_OPTIONS.map((option) => {
                  const selected = option.id === locale;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      className={`language-choice${selected ? " selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => setLocale(option.id)}
                    >
                      <span className="locale-code">{option.code}</span>
                      <span className="choice-label">{option.label}</span>
                      <span className="role-check">{selected ? <Icon name="check" /> : null}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {step === "features" && (
            <>
              <div className="onboard-mark">
                <Icon name="file" />
              </div>
              <h1 ref={headingRef} tabIndex={-1}>
                {t.featureQ}
              </h1>
              <p>{t.featureSub}</p>
              <div className="feature-choice-list" role="group" aria-label={t.featureQ}>
                {FEATURE_OPTIONS.map((option) => {
                  const selected = features.includes(option.id);
                  return (
                    <button
                      key={option.id}
                      type="button"
                      className={`feature-choice${selected ? " selected" : ""}`}
                      aria-pressed={selected}
                      onClick={() => toggleFeature(option.id)}
                    >
                      <span className="choice-symbol">
                        <Icon name={option.icon} />
                      </span>
                      <span className="choice-label">{option.label[locale]}</span>
                      <span className="role-check">{selected ? <Icon name="check" /> : null}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {step === "warmup" && (
            <>
              <div className="warm-percent">{percent}%</div>
              <h1 ref={headingRef} tabIndex={-1}>
                {t.warmQ}
              </h1>
              <p>{t.warmSub}</p>
              <div
                className="warm-track"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={percent}
                aria-label={t.warmQ}
              >
                <div className="warm-fill" style={{ width: `${percent}%` }} />
              </div>
              <div className="warm-list">
                {WARMUP_ROWS.map((row, index) => {
                  const done = percent >= row.min;
                  return (
                    <div key={row.min} className={`warm-row ${done ? "complete" : "pending"}`}>
                      <Icon name={done ? "check" : "refresh"} />
                      <span>{t.warmRows[index]}</span>
                    </div>
                  );
                })}
              </div>
              <p className="warm-note">{t.simulated}</p>
            </>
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
              <button type="button" className="secondary" onClick={() => setStep("warmup")}>
                {t.tryNow}
              </button>
              <button type="button" className="primary" onClick={() => setStep("features")}>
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
