# fixtures/extraction/ — 추출 JSON 저장 형식과 예시 (가상)

> 상태: 초안 · 작성일 2026-10-27 · `plan.md` #1(동현). 설명은 `docs/drafts/extraction-schema.md`에 있다. **값은 모두 가상이다.**
> 한솔이 구현한 `ExtractedOrder`(`domain/extraction.py`)와 **같은 형식**이다. 한솔의 코드가 만든 결과가 이 스키마를 통과하는 것을 확인했다.

| 파일 | 내용 |
|---|---|
| `extraction.schema.json` | 저장 형식(JSON Schema). 헤더 칸이 최상위에 평평하게 놓이고, 칸마다 `{ value, source, ambiguous }` |
| `example_normal.json` | 정상 주문(본문, 거래처 C001). 대파의 단가는 원문에 없어 null |
| `example_missing_unit.json` | 단위 누락(EC-3): 추측해서 채우지 않고 null |
| `example_excel_usd.json` | 엑셀 첨부와 외화 단가(EC-14), 근거를 못 댄 값은 `ambiguous: true` |

**지키는 것:** 값은 원문 그대로의 문자열(변환은 코드), 원문에 없으면 `value`와 `source`가 null, 값마다 근거 위치, 거래처·상품 id는 넣지 않는다(매칭은 코드).
