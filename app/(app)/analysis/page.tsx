import { Notice } from "@/web/components/Notice";
import { loadAnalysis } from "@/web/data/marketSource";
import { latestReceivedAt } from "@/web/domain/priceCardFromApi";
import { requireAccess } from "@/web/features/auth/guard";
import { PriceCards } from "@/web/features/analysis/PriceCards";

export const metadata = { title: "분석" };

export default async function Page() {
  await requireAccess("/analysis");
  const { cards, testData, error, tolerancePct, baselineDays, maxPairs } = await loadAnalysis();
  return (
    <section>
      <div className="analysis-head">
        <h1>
          거래처별 단가 카드 <span className="chip">읽기 전용</span>
        </h1>
        <p className="muted small">
          단가를 자동으로 바꾸지 않아요{cards.length > 0 && ` · 시세 받은 시각 ${latestReceivedAt(cards) ?? "없음"}`}{testData && " · 시험 자료"}
        </p>
      </div>
      <p className="muted small analysis-note">
        합의 단가가 시장 도매 기준가(참고)에서 얼마나 벗어났는지 권장 범위와 근거로 보여 줍니다. 읽기 전용이며 단가를 자동으로
        바꾸지 않고 마진은 계산하지 않습니다.{testData && " (시험 자료)"}
      </p>
      {tolerancePct !== null && baselineDays !== null && (
        <p className="muted small analysis-note">
          계산 기준(회사 설정): 허용 오차 ±{tolerancePct}% · 기준가는 최근 {baselineDays}일 평균
        </p>
      )}
      {error && <Notice text={error} urgent />}
      {maxPairs !== null && <Notice text={`거래처·품목이 많아 최근 ${maxPairs}쌍만 보여요. 전체가 아니에요.`} />}
      {!error && cards.length === 0 && <Notice text="등록된 주문이 아직 없어요. 주문을 등록하면 거래처·품목별 단가 카드가 여기에 보여요." />}
      <PriceCards cards={cards} />
    </section>
  );
}
