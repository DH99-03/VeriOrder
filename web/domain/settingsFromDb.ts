import { MARKET_ADAPTERS, type CompanySettings, type MarketAdapter } from "./settings.ts";

// DB(company_settings)의 한 줄. 아직 입력하지 않은 값은 null이고 numeric은 문자열로 올 수 있다.
export type DbSettingsRow = { tolerance_pct: number | string | null; baseline_days: number | null; market_adapter: string | null };

// 화면에 보일 값. 아직 입력하지 않은 숫자는 지어내지 않고 빈 칸(null)으로 둔다.
export type SettingsView = { tolerancePct: number | null; baselineDays: number | null; marketAdapter: MarketAdapter };

// 화면의 어댑터 이름과 DB에 저장하는 시세 출처 이름. 서버의 단가 카드는 이 값으로 product_market_map.source를 거르므로
// 화면 이름("at")을 그대로 저장하면 시세 연결(kamis)을 하나도 찾지 못한다.
const DB_SOURCE: Record<MarketAdapter, string> = { at: "kamis", metalcharts: "metalcharts", none: "none" };

const toNumber = (value: number | string | null): number | null => {
  if (value === null || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};

// 출처를 고르지 않은 상태(null)는 서버가 연결된 시세를 그대로 쓰는데 지금 연결은 식자재 도매 시세뿐이라 "at"으로 보인다.
const toAdapter = (source: string | null): MarketAdapter =>
  MARKET_ADAPTERS.find((adapter) => DB_SOURCE[adapter] === source) ?? "at";

export function settingsFromDb(row: DbSettingsRow): SettingsView {
  return { tolerancePct: toNumber(row.tolerance_pct), baselineDays: row.baseline_days, marketAdapter: toAdapter(row.market_adapter) };
}

export function settingsToDb(value: CompanySettings): DbSettingsRow {
  return { tolerance_pct: value.tolerancePct, baseline_days: value.baselineDays, market_adapter: DB_SOURCE[value.marketAdapter] };
}
