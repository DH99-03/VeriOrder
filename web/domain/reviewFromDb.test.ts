import assert from "node:assert/strict";
import { test } from "node:test";
import { splitSentences } from "./sentences.ts";
import { fieldOf, toHistory, toReviewDetail } from "./reviewFromDb.ts";
import { buildRegisterBody, decideResultFor, desiredDateNote, isoDate, matchProduct, numberText, priceText, type CatalogProduct } from "./registerBody.ts";

const f = (value: string | null, location?: string, kind = "body", ambiguous = false) => ({ value, source: location ? { kind, location } : null, ambiguous });
const v = (value: string) => ({ value, evidence: null, ambiguous: false });
const raw = {
  po_number: f("PO-1", "1번째 문장"),
  ship_to: f(null),
  desired_date: f("2026-05-14", "2번째 문장"),
  lines: [{ product_name: f("양파", "3번째 문장"), quantity: f("50", "3번째 문장"), unit: f("kg", "3번째 문장"), unit_price: f("1,200", "A2", "xlsx") }],
};
const body = "발주번호는 PO-1입니다. 납기는 2026-05-14입니다.\n양파 50kg 1.5배, 단가 1,200원입니다.";

test("본문을 문장으로 나눈다: 줄바꿈과 마침표 뒤 공백에서 자르고 소수점은 자르지 않는다", () => {
  assert.deepEqual(splitSentences(body).map((s) => s.text), ["발주번호는 PO-1입니다.", "납기는 2026-05-14입니다.", "양파 50kg 1.5배, 단가 1,200원입니다."]);
  assert.equal(splitSentences("a. b").length, 2);
  assert.equal(splitSentences("1.5kg").length, 1);
  assert.deepEqual(splitSentences("\n\n"), []);
});

test("추출 칸을 화면 칸으로: 값이 없으면 근거도 없고, 이상한 모양은 없음으로 본다", () => {
  assert.deepEqual(fieldOf(f("양파", "3번째 문장")), { value: "양파", evidence: { kind: "body", location: "3번째 문장" }, ambiguous: false });
  assert.deepEqual(fieldOf(f(null, "3번째 문장")), { value: null, evidence: null, ambiguous: false });
  assert.deepEqual(fieldOf(f("x", "1", "weird")), { value: "x", evidence: null, ambiguous: false });
  assert.deepEqual(fieldOf(undefined), { value: null, evidence: null, ambiguous: false });
  assert.equal(fieldOf(f("kg", "1번째 문장", "body", true)).ambiguous, true);
});

test("저장된 값으로 확인 화면을 만든다: 원문 문장, 추출 줄, 판정 없음, 첨부 근거 자리", () => {
  const d = toReviewDetail({ id: "r1", senderAddress: "buy@x.example", bodyText: body, customerName: "가상식당", rawJson: raw });
  assert.equal(d.customerName, "가상식당");
  assert.equal(d.senderAddress, undefined);
  assert.equal(d.verdict.kind, "unknown");
  assert.equal(d.lines.length, 1);
  assert.equal(d.lines[0].check.level, "unknown");
  const locations = d.chunks.map((c) => `${c.kind}:${c.location}`);
  assert.ok(locations.includes("header:From"));
  assert.ok(locations.includes("body:3번째 문장"));
  assert.ok(locations.includes("xlsx:A2"), "첨부 근거는 글자가 없어도 자리가 있어야 화면이 깨지지 않는다");
  assert.match(d.chunks.find((c) => c.kind === "xlsx")!.text, /저장되어 있지 않아요/);
});

test("거래처를 못 찾았으면 발신 주소를 보여 주고, 추출 결과가 없으면 줄이 없다", () => {
  const d = toReviewDetail({ id: "r2", senderAddress: "who@else.example", bodyText: "", customerName: null, rawJson: null });
  assert.equal(d.senderAddress, "who@else.example");
  assert.deepEqual(d.lines, []);
});

const catalog: CatalogProduct[] = [{ id: "p1", name: "양파", aliases: ["Onion", "깐양파"] }];

test("품목은 이름·별칭이 같을 때만 맞춘다(공백·대소문자만 무시)", () => {
  assert.equal(matchProduct("  onion ", catalog)?.id, "p1");
  assert.equal(matchProduct("양 파", catalog), null);
  assert.equal(matchProduct("대파", catalog), null);
});

test("숫자와 날짜: 쉼표는 지우고, 연도 없는 날짜는 보내지 않는다", () => {
  assert.equal(numberText("1,200"), "1200");
  assert.equal(numberText("1.5"), "1.5");
  assert.equal(numberText("약 10"), null);
  assert.equal(numberText(""), null);
  assert.equal(isoDate("2026-05-14"), "2026-05-14");
  assert.equal(isoDate("2026.5.4"), "2026-05-04");
  assert.equal(isoDate("2026년 5월 14일"), "2026-05-14");
  assert.equal(isoDate("5월 14일"), null);
  assert.equal(isoDate("2026-02-30"), null);
  // 요일·시각·까지가 붙어도 날짜만 읽고(H6), 요일이 날짜와 다르거나 연도가 없으면 읽지 않는다(서버 parse_date와 같은 규칙)
  for (const text of ["2026년 11월 25일(수) 오전 7시", "2026년 11월 25일 수요일 오전 7시 이전", "2026-11-25 (수요일) 07:00까지", "2026. 11. 25.", "2026년 11월 25일 오후 3시 30분까지"]) {
    assert.equal(isoDate(text), "2026-11-25", text);
  }
  for (const text of ["2026년 11월 25일(목)", "11월 25일(수) 오전 7시", "2026년 11월 25일 또는 26일", "2026-11-25 25시"]) {
    assert.equal(isoDate(text), null, text);
  }
});

const detail = toReviewDetail({ id: "r1", senderAddress: "a@b", bodyText: body, customerName: "가상식당", rawJson: raw });

test("등록 본문: 확정한 값만 보내고 숫자는 문자열이며 환산 값은 보내지 않는다", () => {
  const out = buildRegisterBody({ requestId: "r1", customerId: "c1", currency: "KRW", header: { poNumber: "PO-1", shipTo: null, desiredDate: "2026-05-14" }, lines: detail.lines }, catalog);
  assert.ok(out.ok);
  if (!out.ok) return;
  assert.deepEqual(out.body.lines, [{ product_id: "p1", quantity: "50", unit: "kg", unit_price: "1200", price_currency: "KRW" }]);
  assert.equal(out.body.header.desired_date, "2026-05-14");
  assert.equal("base_quantity" in out.body.lines[0], false);
});

test("등록 본문: 품목을 못 찾거나 수량이 숫자가 아니면 어디가 문제인지 알려 준다", () => {
  const input = { requestId: "r1", customerId: "c1", currency: "KRW", header: { poNumber: null, shipTo: null, desiredDate: null } };
  const bad = (patch: object) => ({ ...detail.lines[0], ...patch });
  const none = buildRegisterBody({ ...input, lines: [bad({ productName: { value: "대파", evidence: null, ambiguous: false } })] }, catalog);
  assert.ok(!none.ok && /1번째 줄.*대파.*찾지 못/.test(none.message));
  const qty = buildRegisterBody({ ...input, lines: [bad({ quantity: { value: "약 10", evidence: null, ambiguous: false } })] }, catalog);
  assert.ok(!qty.ok && /수량/.test(qty.message));
  const empty = buildRegisterBody({ ...input, lines: [] }, catalog);
  assert.ok(!empty.ok && /줄이 없어/.test(empty.message));
});

test("단가가 비어 있으면 null로 보낸다(원문에 없어도 계약 단가로 검증하므로 필수가 아니다)", () => {
  const noPrice = { ...detail.lines[0], unitPrice: { value: null, evidence: null, ambiguous: false } };
  const out = buildRegisterBody({ requestId: "r1", customerId: "c1", currency: "KRW", header: { poNumber: null, shipTo: null, desiredDate: null }, lines: [noPrice] }, catalog);
  assert.ok(out.ok && out.body.lines[0].unit_price === null && out.body.lines[0].price_currency === null);
});

test("서버 응답 코드를 안내 코드로 바꾼다", () => {
  assert.equal(decideResultFor(200, "approved"), "approved");
  assert.equal(decideResultFor(200, "rejected"), "rejected");
  assert.equal(decideResultFor(409, "approved"), "closed");
  assert.equal(decideResultFor(404, "approved"), "gone");
  assert.equal(decideResultFor(401, "rejected"), "login");
  assert.equal(decideResultFor(403, "rejected"), "forbidden");
  assert.equal(decideResultFor(422, "approved"), "invalid");
  assert.equal(decideResultFor(500, "approved"), "failed");
});

test("처리 기록: 오래된 순으로, 행위자는 한국어로, 사유가 없으면 기본 문구", () => {
  const rows = [
    { created_at: "2026-10-28T02:00:00Z", from_status: "requested" as const, to_status: "approved" as const, actor_role: "general", reason: null },
    { created_at: "2026-10-28T01:00:00Z", from_status: null, to_status: "requested" as const, actor_role: "system", reason: null },
    { created_at: "2026-10-28T03:00:00Z", from_status: "approved" as const, to_status: "rejected" as const, actor_role: "general", reason: " 단가 확인 필요 " },
  ];
  const h = toHistory(rows);
  assert.deepEqual(h.map((e) => e.to), ["requested", "approved", "rejected"]);
  assert.deepEqual(h.map((e) => e.actor), ["시스템", "일반(담당자)", "일반(담당자)"]);
  assert.deepEqual(h.map((e) => e.note), ["메일 접수", "상태 변경", "단가 확인 필요"]);
});

test("납기에 연도가 없으면 비워서 등록한다는 안내가 나오고, 정확한 날짜나 빈 값은 안내가 없다", () => {
  assert.match(desiredDateNote("5월 14일")!, /연도가 없어.*비워서 등록/);
  assert.equal(desiredDateNote("2026-05-14"), null);
  assert.equal(desiredDateNote(null), null);
  assert.equal(desiredDateNote("  "), null);
  assert.match(desiredDateNote("2026년 11월 25일(목)")!, /날짜로 읽지 못해.*비워서 등록/);
  assert.equal(desiredDateNote("2026년 11월 25일(수) 오전 7시"), null);
});

test("추출값에 통화 표시가 붙어도 숫자로 읽고, 다른 글자가 섞이면 읽지 않는다", () => {
  assert.equal(numberText("1,200원"), "1200");
  assert.equal(numberText(" 2,800 원 "), "2800");
  assert.equal(numberText("₩1,200"), "1200");
  assert.equal(numberText("$12.5"), "12.5");
  assert.equal(numberText("12.5 USD"), "12.5");
  assert.equal(numberText("1,200 KRW"), "1200");
  assert.equal(numberText("30달러"), "30");
  assert.equal(numberText("약 1,200원"), null);
  assert.equal(numberText("원"), null);
  assert.equal(numberText("1,200원/kg"), null); // 단위가 붙은 단가는 줄의 단위와 맞춰 본 뒤에만 읽는다(priceText)
});

test("단가에 붙은 단위가 그 줄의 수량 단위와 같으면 숫자로 읽고, 다르면 읽지 않는다. 만원은 숫자로 바꾼다", () => {
  assert.equal(priceText("3,200원/kg", "kg"), "3200");
  assert.equal(priceText("3,200 원 / KG", "kg"), "3200");
  assert.equal(priceText("1,200원", "kg"), "1200");
  assert.equal(priceText("3,200원/kg", "박스"), null); // kg당 단가를 박스 수량에 그대로 쓰면 금액이 틀린다
  assert.equal(priceText("50만원", "개"), "500000");
  assert.equal(priceText("1.5만원/kg", "kg"), "15000");
  assert.equal(priceText("약 3,200원/kg", "kg"), null);
});

test("단가 단위가 수량 단위와 다르면 등록 본문을 만들지 않고 이유를 알린다", () => {
  const catalog = [{ id: "p1", name: "사과", aliases: [] }];
  const line = (price: string, unit: string) => ({ productName: v("사과"), quantity: v("20"), unit: v(unit), unitPrice: v(price) });
  const input = (l: ReturnType<typeof line>) => ({ requestId: "r", customerId: "c", currency: "KRW", header: { poNumber: null, shipTo: null, desiredDate: null }, lines: [l] as never });
  const ok = buildRegisterBody(input(line("3,200원/kg", "kg")), catalog);
  assert.ok(ok.ok && ok.body.lines[0].unit_price === "3200");
  const bad = buildRegisterBody(input(line("3,200원/kg", "박스")), catalog);
  assert.ok(!bad.ok && /kg/.test(bad.message) && /박스/.test(bad.message));
});

test("본문 근거가 보이는 원문에 없으면(앞부분만 받은 접수함 등) 첨부라고 하지 않고 원문 전체를 보라고 한다", () => {
  const cut = toReviewDetail({ id: "r3", senderAddress: "a@b", bodyText: "안녕하세요.", customerName: "가상식당", rawJson: { lines: [{ product_name: f("양파", "15번째 문장") }] } });
  const missing = cut.chunks.find((c) => c.kind === "body" && c.location === "15번째 문장")!;
  assert.match(missing.text, /원문 전체를 확인/);
  const xlsx = toReviewDetail({ id: "r4", senderAddress: "a@b", bodyText: "", customerName: "가상식당", rawJson: { lines: [{ product_name: f("양파", "A2", "xlsx") }] } });
  assert.match(xlsx.chunks.find((c) => c.kind === "xlsx")!.text, /첨부 파일에서 읽은 값/);
});
