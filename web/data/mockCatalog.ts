// 가상(시험 자료). fixtures/catalog/products.json의 품목과 단위 목록(product_units)이다. 단위 환산 값은 지어낸 것이고 여기서는 쓰지 않는다.
// 합의 저장에서 단위는 이 목록에서만 고른다(자유 입력 없음, 미리 선택하지 않음).
// shortcut: 접수 건에 나온 품목 이름으로 찾는다. 실제 연결 때는 Supabase의 products·product_units를 사용자 토큰으로 읽는 어댑터로 바꾼다.
const UNITS: Record<string, string[]> = {
  양파: ["kg", "망", "박스"],
  대파: ["kg", "단", "박스"],
  감자: ["kg", "망", "박스"],
  당근: ["kg", "박스"],
  깐마늘: ["kg", "박스"],
};
const ALIAS: Record<string, string> = { 마늘: "깐마늘" };
const FALLBACK = ["kg", "개", "박스"];

export const unitsOf = (productName: string): string[] => UNITS[ALIAS[productName] ?? productName] ?? FALLBACK;
