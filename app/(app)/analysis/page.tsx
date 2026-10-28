import { getMarketCards } from "@/web/data/mockMarket";
import { getSettings } from "@/web/data/mockPanels";
import { requireAccess } from "@/web/features/auth/guard";
import { PriceCards } from "@/web/features/analysis/PriceCards";

export const metadata = { title: "분석" };

export default async function Page() {
  await requireAccess("/analysis");
  const settings = getSettings();
  return (
    <section>
      <h1>분석 (단가 카드)</h1>
      <p className="muted">
        합의 단가가 시장 도매 기준가(참고)에서 얼마나 벗어났는지 권장 범위와 근거로 보여 줍니다. 읽기 전용이며 단가를 자동으로
        바꾸지 않고 마진은 계산하지 않습니다. (시험 자료)
      </p>
      <p className="muted">
        계산 기준(회사 설정): 허용 오차 ±{settings.tolerancePct}% · 기준가는 최근 {settings.baselineDays}일 평균
      </p>
      <PriceCards cards={getMarketCards()} baselineDays={settings.baselineDays} tolerancePct={settings.tolerancePct} />
    </section>
  );
}
