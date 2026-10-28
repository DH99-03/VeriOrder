import type { Reading } from "../domain/priceCard";

// 가상(시험 자료). fixtures/prices의 양파 시계열과 같은 모양이다. 실제 aT·환율 호출 결과가 아니다.
const day = (n: number) => `2026-10-${String(n).padStart(2, "0")}`;
const read = (n: number, value: number): Reading => ({ date: day(n), value, status: "read", fetchedAt: `${day(n)}T00:00:00.000Z` });
const series = (values: number[]) => values.map((v, i) => read(20 + i, v));

export type MarketCard = {
  customer: string;
  product: string;
  unit: string;
  agreedPrice: number; // 합의 단가(가상)
  source: string;
  series: Reading[];
};

export const getMarketCards = (): MarketCard[] => [
  { customer: "가상식당", product: "양파", unit: "원/kg", agreedPrice: 1250, source: "식자재 도매 시세 (가상)", series: series([1180, 1200, 1190, 1210, 1220, 1200, 1230]) },
  { customer: "가상식당", product: "대파", unit: "원/kg", agreedPrice: 2500, source: "식자재 도매 시세 (가상)", series: series([1950, 2000, 2010, 1990, 2020, 2000, 2030]) },
  {
    customer: "가상급식센터",
    product: "당근",
    unit: "원/kg",
    agreedPrice: 1500,
    source: "식자재 도매 시세 (가상)",
    series: [...series([1450, 1480, 1500, 1520, 1490, 1510]), { date: day(27), value: null, status: "failed", fetchedAt: null }],
  },
  {
    customer: "가상수입식품",
    product: "마늘",
    unit: "원/kg",
    agreedPrice: 7400,
    source: "식자재 도매 시세 (가상)",
    series: [{ date: day(26), value: null, status: "empty", fetchedAt: null }],
  },
];
