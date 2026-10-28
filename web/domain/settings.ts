// 회사 설정(S-07)의 값과 검증. 상품·단위·거래처 기준은 코드에 넣지 않고 설정에서 읽는다(CLAUDE.md 6-3).
export const MARKET_ADAPTERS = ["at", "metalcharts", "none"] as const;
export type MarketAdapter = (typeof MARKET_ADAPTERS)[number];

export const ADAPTER_LABEL: Record<MarketAdapter, string> = {
  at: "식자재 도매 시세 (aT)",
  metalcharts: "금속 시세 (metalcharts)",
  none: "사용 안 함",
};

export type CompanySettings = { tolerancePct: number; baselineDays: number; marketAdapter: MarketAdapter };

export type RawSettings = { tolerancePct: string | null; baselineDays: string | null; marketAdapter: string | null };

// 오류는 코드로 돌려주고 문구는 여기서만 정한다. 주소에 실린 임의 글자가 화면에 그대로 보이지 않게 한다.
export const SETTINGS_ERRORS = {
  tolerance: "단가 허용 오차는 0 이상 100 이하의 숫자로 입력하세요",
  baseline: "기준가 산정 일수는 1 이상 30 이하의 정수로 입력하세요",
  adapter: "시세 어댑터를 목록에서 고르세요",
} as const;
export type SettingsErrorCode = keyof typeof SETTINGS_ERRORS;

export type SettingsResult = { ok: true; value: CompanySettings } | { ok: false; errors: SettingsErrorCode[] };

const parseNumber = (raw: string | null) => (raw !== null && raw.trim() !== "" ? Number(raw) : NaN);

// 밖에서 온 값은 여기서 걸러 쓴다. 허용 오차는 0 이상 100 이하, 기준가 일수는 1~30의 정수(시험용 가정 범위).
export function validateSettings(raw: RawSettings): SettingsResult {
  const errors: SettingsErrorCode[] = [];
  const tolerancePct = parseNumber(raw.tolerancePct);
  const baselineDays = parseNumber(raw.baselineDays);
  const marketAdapter = MARKET_ADAPTERS.find((a) => a === raw.marketAdapter);

  if (!(tolerancePct >= 0 && tolerancePct <= 100)) errors.push("tolerance");
  if (!(Number.isInteger(baselineDays) && baselineDays >= 1 && baselineDays <= 30)) errors.push("baseline");
  if (!marketAdapter) errors.push("adapter");
  return errors.length > 0 || !marketAdapter ? { ok: false, errors } : { ok: true, value: { tolerancePct, baselineDays, marketAdapter } };
}
