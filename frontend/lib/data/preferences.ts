/** Tùy chọn UX của bản xem trước V5.5 (`/ui-preview`).
 *
 *  Đây là lớp duy nhất đọc/ghi storage cho preview:
 *  - Bản ghi onboarding v2: `lawvn-ui-preview-onboarding-v2`
 *  - Theme preview: `lawvn-ui-preview-theme` (mặc định sáng)
 *
 *  Không đọc/migrate key onboarding cũ, không đụng key theme thật, auth, cookie,
 *  URL hay dữ liệu cá nhân. Storage bị chặn thì state trong phiên vẫn chạy nhờ
 *  bản sao trong bộ nhớ; mọi thao tác đều nằm trong try/catch. */

import type { Locale, Persona, Theme } from "./types";

export const PREFERENCES_STORAGE_KEY = "lawvn-ui-preview-onboarding-v2";
export const THEME_STORAGE_KEY = "lawvn-ui-preview-theme";
export const PREFERENCES_VERSION = 2;

/** Sáu mục có thể chọn ở ONB-04 (bao gồm lối vào "Hiểu hệ thống"). */
export const FEATURE_IDS = [
  "research",
  "contract",
  "draft",
  "calc",
  "watch",
  "system_flow",
] as const;

export type FeatureId = (typeof FEATURE_IDS)[number];

export type UxPreferences = {
  onboarded: boolean;
  selected_persona: Persona;
  locale: Locale;
  features: FeatureId[];
  theme: Theme;
};

export type OnboardingRecord = Omit<UxPreferences, "theme">;

export const DEFAULT_UX_PREFERENCES: UxPreferences = {
  onboarded: false,
  selected_persona: "customer",
  locale: "vi",
  features: [],
  theme: "light",
};

const PERSONAS: readonly Persona[] = ["customer", "lawyer", "admin", "dev"];
const LOCALES: readonly Locale[] = ["vi", "en", "zh"];
const THEMES: readonly Theme[] = ["light", "dark"];

/** Fallback trong bộ nhớ khi trình duyệt chặn storage. */
let memoryPreferences: OnboardingRecord | null = null;
let memoryTheme: Theme | null = null;

function isPersona(value: unknown): value is Persona {
  return typeof value === "string" && (PERSONAS as readonly string[]).includes(value);
}

function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

function isTheme(value: unknown): value is Theme {
  return typeof value === "string" && (THEMES as readonly string[]).includes(value);
}

function isFeatureId(value: unknown): value is FeatureId {
  return typeof value === "string" && (FEATURE_IDS as readonly string[]).includes(value);
}

function canonicalFeatures(values: unknown[]): FeatureId[] {
  const picked = new Set(values.filter(isFeatureId));
  return FEATURE_IDS.filter((feature) => picked.has(feature));
}

/** Chuẩn hóa bản ghi onboarding: sai kiểu/phiên bản/enum ⇒ coi như chưa hoàn tất. */
function normalize(raw: unknown): OnboardingRecord | null {
  if (!raw || typeof raw !== "object") return null;
  const data = raw as Record<string, unknown>;
  if (data.version !== PREFERENCES_VERSION) return null;
  if (typeof data.onboarded !== "boolean") return null;
  if (!isPersona(data.selected_persona) || !isLocale(data.locale)) return null;
  if (!Array.isArray(data.features) || !data.features.every(isFeatureId)) return null;
  return {
    onboarded: data.onboarded,
    selected_persona: data.selected_persona,
    locale: data.locale,
    features: canonicalFeatures(data.features),
  };
}

function cloneRecord(record: OnboardingRecord): OnboardingRecord {
  return { ...record, features: [...record.features] };
}

function readTheme(): Theme {
  if (typeof window === "undefined") return memoryTheme ?? "light";
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    // Đọc được storage: chỉ tin giá trị hợp lệ, giá trị rỗng/sai ⇒ mặc định sáng.
    return isTheme(raw) ? raw : "light";
  } catch {
    /* storage bị chặn: dùng bản trong bộ nhớ */
    return memoryTheme ?? "light";
  }
}

function writeTheme(theme: Theme): void {
  memoryTheme = theme;
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    /* storage bị chặn: vẫn giữ theme trong bộ nhớ */
  }
}

/** Đọc tùy chọn đã lưu. Bản ghi sai/không có ⇒ `onboarded: false` (Welcome).
 *
 *  Chỉ dùng bản trong bộ nhớ khi KHÔNG truy cập được storage. Đọc được storage mà
 *  giá trị rỗng, JSON lỗi hay sai shape/version thì trả mặc định: dữ liệu mới đọc
 *  là nguồn sự thật, không để bản cũ trong bộ nhớ kéo người xem qua Welcome. */
export function readPreferences(): UxPreferences {
  const theme = readTheme();
  if (typeof window === "undefined") {
    return { ...(memoryPreferences ?? DEFAULT_UX_PREFERENCES), theme };
  }

  let raw: string | null;
  try {
    raw = window.localStorage.getItem(PREFERENCES_STORAGE_KEY);
  } catch {
    /* storage bị chặn: dùng bản trong bộ nhớ */
    return { ...(memoryPreferences ? cloneRecord(memoryPreferences) : DEFAULT_UX_PREFERENCES), theme };
  }

  const fallback = { ...DEFAULT_UX_PREFERENCES, theme };
  if (!raw) return fallback;

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return fallback;
  }
  const record = normalize(parsed);
  return record ? { ...record, theme } : fallback;
}

/** Lưu lựa chọn + cờ hoàn tất vào key v2; theme lưu ở key riêng. */
export function savePreferences(prefs: UxPreferences): void {
  const record: OnboardingRecord = {
    onboarded: prefs.onboarded,
    selected_persona: isPersona(prefs.selected_persona)
      ? prefs.selected_persona
      : DEFAULT_UX_PREFERENCES.selected_persona,
    locale: isLocale(prefs.locale) ? prefs.locale : DEFAULT_UX_PREFERENCES.locale,
    features: canonicalFeatures(prefs.features),
  };
  memoryPreferences = cloneRecord(record);
  try {
    window.localStorage.setItem(
      PREFERENCES_STORAGE_KEY,
      JSON.stringify({ version: PREFERENCES_VERSION, ...record }),
    );
  } catch {
    /* storage bị chặn: vẫn giữ state trong bộ nhớ */
  }
  writeTheme(isTheme(prefs.theme) ? prefs.theme : DEFAULT_UX_PREFERENCES.theme);
}

/** Đổi riêng theme preview; không ghi lại bản ghi onboarding. */
export function saveTheme(theme: Theme): void {
  writeTheme(isTheme(theme) ? theme : DEFAULT_UX_PREFERENCES.theme);
}

/** Reset onboarding v2, giữ theme preview. */
export function resetPreferences(): void {
  memoryPreferences = null;
  try {
    window.localStorage.removeItem(PREFERENCES_STORAGE_KEY);
  } catch {
    /* storage bị chặn: state trong phiên do trang tự xóa */
  }
}
