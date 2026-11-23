"use client";

/* Nội dung từng bước onboarding V5.5 (ONB-01..05) và copy VI/EN/中文.
   `Onboarding.tsx` giữ state/điều phối; file này chỉ dựng UI theo bước. */

import type { RefObject } from "react";

import type { FeatureId } from "@/lib/data/preferences";
import { PERSONA_LABELS, type Locale, type Persona } from "@/lib/data/types";

export type Step = "welcome" | "role" | "setup" | "features" | "warmup";

export const STEP_INDEX: Record<Step, number> = {
  welcome: 0,
  role: 1,
  setup: 2,
  features: 3,
  warmup: 4,
};

/** Ngưỡng hoàn tất của ba dòng trạng thái ONB-05 (như HTML V5.5). */
export const WARMUP_ROW_MIN = [28, 63, 99] as const;

export type OnboardingCopy = {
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

export const COPY: Record<Locale, OnboardingCopy> = {
  vi: {
    progress: "Tiến độ thiết lập",
    start: "Bắt đầu",
    welcome: "Xin chào, tôi là Trợ lý pháp luật",
    welcomeSub: "Tôi hỗ trợ tra cứu, rà soát và soạn thảo pháp lý nhanh chóng.",
    roleQ: "Bạn muốn trải nghiệm ở vị trí nào?",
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

export const PERSONA_OPTIONS: { id: Persona; icon: string }[] = [
  { id: "customer", icon: "user" },
  { id: "lawyer", icon: "scale" },
  { id: "admin", icon: "shield" },
  { id: "dev", icon: "code" },
];

export const FEATURE_OPTIONS: {
  id: FeatureId;
  icon: string;
  label: Record<Locale, string>;
}[] = [
  {
    id: "research",
    icon: "search",
    label: { vi: "Tra cứu pháp luật", en: "Legal research", zh: "法律检索" },
  },
  {
    id: "contract",
    icon: "file",
    label: { vi: "Kiểm tra hợp đồng", en: "Contract review", zh: "合同审查" },
  },
  {
    id: "draft",
    icon: "pen",
    label: { vi: "Soạn văn bản", en: "Draft documents", zh: "起草文件" },
  },
  {
    id: "calc",
    icon: "calc",
    label: { vi: "Tính quyền lợi", en: "Benefits calculator", zh: "权益计算" },
  },
  {
    id: "watch",
    icon: "bell",
    label: { vi: "Theo dõi văn bản mới", en: "Legal updates", zh: "法律更新" },
  },
  {
    id: "system_flow",
    icon: "globe",
    label: { vi: "Hiểu hệ thống", en: "System flow", zh: "系统流程" },
  },
];

export const LOCALE_OPTIONS: { id: Locale; code: string; label: string }[] = [
  { id: "vi", code: "VI", label: "Tiếng Việt" },
  { id: "en", code: "EN", label: "English" },
  { id: "zh", code: "中", label: "中文" },
];

type BaseStepProps = {
  locale: Locale;
  headingRef: RefObject<HTMLHeadingElement | null>;
};

export function WelcomeStep({
  t,
  headingRef,
}: BaseStepProps & { t: OnboardingCopy }) {
  return (
    <>
      <div className="welcome-hand" aria-hidden="true">
        👋
      </div>
      <h1 ref={headingRef} tabIndex={-1}>
        {t.welcome}
      </h1>
      <p>{t.welcomeSub}</p>
    </>
  );
}

export function PersonaStep({
  locale,
  t,
  headingRef,
  value,
  onChange,
}: BaseStepProps & {
  t: OnboardingCopy;
  value: Persona;
  onChange: (persona: Persona) => void;
}) {
  return (
    <>
      <div className="onboard-mark">
        <Icon name="scale" />
      </div>
      <h1 ref={headingRef} tabIndex={-1}>
        {t.roleQ}
      </h1>
      <p>{t.roleSub}</p>
      <div className="role-choice-list" role="group" aria-label={t.roleQ}>
        {PERSONA_OPTIONS.map((option) => {
          const selected = option.id === value;
          return (
            <button
              key={option.id}
              type="button"
              className={`role-choice${selected ? " selected" : ""}`}
              aria-pressed={selected}
              onClick={() => onChange(option.id)}
            >
              <span className="choice-symbol">
                <Icon name={option.icon} />
              </span>
              <span className="choice-label">{PERSONA_LABELS[option.id][locale]}</span>
              <span className="role-check">{selected ? <Icon name="check" /> : null}</span>
            </button>
          );
        })}
      </div>
    </>
  );
}

export function SetupStep({
  t,
  headingRef,
  value,
  onChange,
}: BaseStepProps & {
  t: OnboardingCopy;
  value: Locale;
  onChange: (locale: Locale) => void;
}) {
  return (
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
          const selected = option.id === value;
          return (
            <button
              key={option.id}
              type="button"
              className={`language-choice${selected ? " selected" : ""}`}
              aria-pressed={selected}
              onClick={() => onChange(option.id)}
            >
              <span className="locale-code">{option.code}</span>
              <span className="choice-label">{option.label}</span>
              <span className="role-check">{selected ? <Icon name="check" /> : null}</span>
            </button>
          );
        })}
      </div>
    </>
  );
}

export function FeaturesStep({
  locale,
  t,
  headingRef,
  value,
  onToggle,
}: BaseStepProps & {
  t: OnboardingCopy;
  value: FeatureId[];
  onToggle: (feature: FeatureId) => void;
}) {
  return (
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
          const selected = value.includes(option.id);
          return (
            <button
              key={option.id}
              type="button"
              className={`feature-choice${selected ? " selected" : ""}`}
              aria-pressed={selected}
              onClick={() => onToggle(option.id)}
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
  );
}

export function WarmupStep({
  t,
  headingRef,
  percent,
}: BaseStepProps & { t: OnboardingCopy; percent: number }) {
  return (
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
        {WARMUP_ROW_MIN.map((min, index) => {
          const done = percent >= min;
          return (
            <div key={min} className={`warm-row ${done ? "complete" : "pending"}`}>
              <Icon name={done ? "check" : "refresh"} />
              <span>{t.warmRows[index]}</span>
            </div>
          );
        })}
      </div>
      <p className="warm-note">{t.simulated}</p>
    </>
  );
}
