import { cardFromApi, errorCard, type CardView, type PairRow } from "../domain/priceCardFromApi.ts";

// 서버 함수에 보내는 일을 바깥에서 받아(request) next/headers 없이 시험할 수 있게 한다. 한 쌍이 실패해도 다른 쌍의 카드는 그대로 나온다.
export type CardRequest = (query: string) => Promise<Response>;

export async function fetchCard(pair: PairRow, request: CardRequest): Promise<CardView> {
  const query = new URLSearchParams({ customer_id: pair.customer_id, product_id: pair.product_id });
  try {
    const response = await request(query.toString());
    if (!response.ok) return errorCard(pair, response.status);
    return cardFromApi(await response.json().catch(() => null)) ?? errorCard(pair, 500);
  } catch {
    return errorCard(pair, 500);
  }
}
