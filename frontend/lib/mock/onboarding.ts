/* Tùy chọn onboarding cục bộ cho trang xem trước UI (`/ui-preview`).
   Danh mục lấy theo prototype `docs/ba/lawvn_uiux_trai_nghiem.html`.
   Chỉ đụng localStorage của chính preview; không gọi API, không đọc/ghi storage
   của auth, Chat hay theme thật. */

export const ONBOARDING_STORAGE_KEY = "lawvn-ui-preview-onboarding-v1";

export const ONBOARDING_ROLES = [
  "anonymous",
  "guest",
  "guest_vip",
  "user",
  "lawyer",
  "admin",
  "dev",
] as const;

export type OnboardingRole = (typeof ONBOARDING_ROLES)[number];

export const ONBOARDING_LOCALES = ["vi", "en", "zh"] as const;

export type OnboardingLocale = (typeof ONBOARDING_LOCALES)[number];

export const ONBOARDING_FEATURES = ["research", "contract", "draft", "calc", "watch"] as const;

export type OnboardingFeature = (typeof ONBOARDING_FEATURES)[number];

export type OnboardingPreferences = {
  role: OnboardingRole;
  locale: OnboardingLocale;
  features: OnboardingFeature[];
};

export type LabeledOption<T extends string> = {
  id: T;
  /** Khóa biểu tượng SVG, dùng ở `components/Onboarding.tsx`. */
  icon: string;
  label: Record<OnboardingLocale, string>;
};

export const ROLE_OPTIONS: LabeledOption<OnboardingRole>[] = [
  { id: "anonymous", icon: "user", label: { vi: "Khách vãng lai", en: "Visitor", zh: "访客" } },
  { id: "guest", icon: "users", label: { vi: "Khách thường", en: "Guest", zh: "普通用户" } },
  {
    id: "guest_vip",
    icon: "gem",
    label: { vi: "Khách chuyên nghiệp", en: "Professional", zh: "专业用户" },
  },
  { id: "user", icon: "user", label: { vi: "Người dùng", en: "User", zh: "用户" } },
  { id: "lawyer", icon: "scale", label: { vi: "Luật sư", en: "Lawyer", zh: "律师" } },
  { id: "admin", icon: "shield", label: { vi: "Quản lý", en: "Administrator", zh: "管理员" } },
  { id: "dev", icon: "code", label: { vi: "Lập trình viên", en: "Developer", zh: "开发者" } },
];

export const FEATURE_OPTIONS: LabeledOption<OnboardingFeature>[] = [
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
  { id: "draft", icon: "pen", label: { vi: "Soạn văn bản", en: "Draft documents", zh: "起草文件" } },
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
];

export const LOCALE_OPTIONS: { id: OnboardingLocale; code: string; label: string }[] = [
  { id: "vi", code: "VI", label: "Tiếng Việt" },
  { id: "en", code: "EN", label: "English" },
  { id: "zh", code: "中", label: "中文" },
];

export const DEFAULT_PREFERENCES: OnboardingPreferences = {
  role: "anonymous",
  locale: "vi",
  features: [],
};

/** Bản ghi lưu trong localStorage; `version` để từ chối dữ liệu cũ/sai. */
const STORAGE_VERSION = 1;

/** Fallback trong bộ nhớ khi trình duyệt chặn storage. */
let memoryPreferences: OnboardingPreferences | null = null;

function isRole(value: unknown): value is OnboardingRole {
  return typeof value === "string" && (ONBOARDING_ROLES as readonly string[]).includes(value);
}

function isLocale(value: unknown): value is OnboardingLocale {
  return typeof value === "string" && (ONBOARDING_LOCALES as readonly string[]).includes(value);
}

function isFeature(value: unknown): value is OnboardingFeature {
  return typeof value === "string" && (ONBOARDING_FEATURES as readonly string[]).includes(value);
}

function clone(prefs: OnboardingPreferences): OnboardingPreferences {
  return { role: prefs.role, locale: prefs.locale, features: [...prefs.features] };
}

/** Chuẩn hóa: bỏ tính năng lạ/trùng, từ chối cấu trúc hoặc phiên bản sai. */
function normalize(raw: unknown): OnboardingPreferences | null {
  if (!raw || typeof raw !== "object") return null;
  const data = raw as Record<string, unknown>;
  if (data.version !== STORAGE_VERSION) return null;
  if (!isRole(data.role) || !isLocale(data.locale) || !Array.isArray(data.features)) return null;
  const picked = new Set(data.features.filter(isFeature));
  return {
    role: data.role,
    locale: data.locale,
    features: ONBOARDING_FEATURES.filter((feature) => picked.has(feature)),
  };
}

/** Trả về tùy chọn đã lưu, hoặc `null` khi chưa hoàn tất / dữ liệu không hợp lệ. */
export function readOnboarding(): OnboardingPreferences | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(ONBOARDING_STORAGE_KEY);
    if (!raw) return memoryPreferences ? clone(memoryPreferences) : null;
    return normalize(JSON.parse(raw));
  } catch {
    return memoryPreferences ? clone(memoryPreferences) : null;
  }
}

export function saveOnboarding(prefs: OnboardingPreferences): void {
  const picked = new Set<OnboardingFeature>(prefs.features);
  const next: OnboardingPreferences = {
    role: isRole(prefs.role) ? prefs.role : DEFAULT_PREFERENCES.role,
    locale: isLocale(prefs.locale) ? prefs.locale : DEFAULT_PREFERENCES.locale,
    features: ONBOARDING_FEATURES.filter((feature) => picked.has(feature)),
  };
  memoryPreferences = next;
  try {
    window.localStorage.setItem(
      ONBOARDING_STORAGE_KEY,
      JSON.stringify({ version: STORAGE_VERSION, ...next }),
    );
  } catch {
    /* storage bị chặn: vẫn tiếp tục trong bộ nhớ */
  }
}

export function clearOnboarding(): void {
  memoryPreferences = null;
  try {
    window.localStorage.removeItem(ONBOARDING_STORAGE_KEY);
  } catch {
    /* storage bị chặn: không còn gì để xóa */
  }
}

export function roleLabel(role: OnboardingRole, locale: OnboardingLocale): string {
  return ROLE_OPTIONS.find((option) => option.id === role)?.label[locale] ?? role;
}

export function localeLabel(locale: OnboardingLocale): string {
  return LOCALE_OPTIONS.find((option) => option.id === locale)?.label ?? locale;
}

export function featureLabel(feature: OnboardingFeature, locale: OnboardingLocale): string {
  return FEATURE_OPTIONS.find((option) => option.id === feature)?.label[locale] ?? feature;
}
