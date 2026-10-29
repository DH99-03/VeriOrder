import assert from "node:assert/strict";
import { test } from "node:test";
import { bodyPreview, reviewLookup, senderKey, toInboxItem, toInboxItems, truncationNotice, type DbInboxRow } from "./inboxFromDb.ts";

const field = (value: string | null, ambiguous = false) => ({ value, source: null, ambiguous });
const row = (over: Partial<DbInboxRow> = {}): DbInboxRow => ({
  id: "req-1",
  status: "requested",
  ai_stage: "extracted",
  created_at: "2026-10-28T01:00:00+00:00",
  mail_messages: { message_id: "m1@x", source: "upload", from_address: "Buy@Sample.example", subject: "주문", mail_attachments: [] },
  extractions: [
    { status: "ok", created_at: "2026-10-28T01:00:01+00:00", raw_json: { lines: [{ product_name: field("양파"), quantity: field("50"), unit: field("kg"), unit_price: field(null) }, { product_name: field("감자"), quantity: field("5"), unit: field("kg"), unit_price: field(null) }] } },
  ],
  ...over,
});
const senders = new Map([["buy@sample.example", "가상식당"]]);

test("발신 주소는 이름 부분을 떼고 소문자로 맞춘다", () => {
  assert.equal(senderKey("가상식당 <Buy@Sample.example>"), "buy@sample.example");
  assert.equal(senderKey(" A@B.C "), "a@b.c");
});

test("행을 접수함 카드로 바꾼다: 거래처는 발신 주소로 찾고 첫 품목과 나머지 건수를 담는다", () => {
  const item = toInboxItem(row(), senders)!;
  assert.equal(item.customerName, "가상식당");
  assert.equal(item.status, "requested");
  assert.equal(item.source, "upload");
  assert.deepEqual(item.line, { product: "양파", quantity: "50", unit: "kg", more: 1 });
  assert.equal(item.reason, null);
  assert.equal(item.judgement, null);
});

test("등록되지 않은 발신 주소는 거래처 미식별이고, 확인 필요면 그 이유를 말한다", () => {
  const item = toInboxItem(row({ ai_stage: "needs_review", mail_messages: { ...row().mail_messages!, from_address: "who@else.example" } }), senders)!;
  assert.equal(item.customerName, null);
  assert.equal(item.reason, "거래처 미식별");
});

test("단위가 비어 있으면 단위 누락, 불확실한 칸이 있으면 불확실한 값, 아니면 일반 문구", () => {
  const withLines = (lines: unknown[]) => row({ ai_stage: "needs_review", extractions: [{ status: "ok", created_at: "2026-10-28T01:00:01+00:00", raw_json: { lines } }] });
  const base = { product_name: field("양파"), quantity: field("1"), unit_price: field(null) };
  assert.equal(toInboxItem(withLines([{ ...base, unit: field(null) }]), senders)!.reason, "단위 누락");
  assert.equal(toInboxItem(withLines([{ ...base, unit: field("kg", true) }]), senders)!.reason, "불확실한 값");
  assert.equal(toInboxItem(withLines([{ ...base, unit: field("kg") }]), senders)!.reason, "확인 필요");
});

test("확인 필요가 아니면 이유를 붙이지 않는다", () => {
  assert.equal(toInboxItem(row({ ai_stage: "awaiting_reply" }), senders)!.reason, null);
});

test("첨부 이름으로 형식을 정한다(엑셀 > PDF > 기타 > 본문)", () => {
  const mail = (names: string[]) => row({ mail_messages: { ...row().mail_messages!, mail_attachments: names.map((filename) => ({ filename })) } });
  assert.equal(toInboxItem(mail([]), senders)!.format, "본문");
  assert.equal(toInboxItem(mail(["a.pdf", "b.XLSX"]), senders)!.format, "엑셀 첨부");
  assert.equal(toInboxItem(mail(["a.PDF"]), senders)!.format, "PDF 첨부");
  assert.equal(toInboxItem(mail(["a.png"]), senders)!.format, "첨부 있음");
});

test("추출 결과가 없거나 모양이 이상해도 깨지지 않는다(품목 없음, 제목 없음)", () => {
  assert.equal(toInboxItem(row({ extractions: [] }), senders)!.line, null);
  assert.equal(toInboxItem(row({ extractions: [{ status: "failed", created_at: "x", raw_json: { lines: [] } }] }), senders)!.line, null);
  assert.equal(toInboxItem(row({ extractions: [{ status: "ok", created_at: "x", raw_json: { lines: "이상함" } }] }), senders)!.line, null);
  assert.equal(toInboxItem(row({ mail_messages: { ...row().mail_messages!, subject: null } }), senders)!.subject, "(제목 없음)");
});

test("가장 최근에 성공한 추출 결과를 쓴다", () => {
  const raw = (name: string) => ({ lines: [{ product_name: field(name), quantity: field("1"), unit: field("kg"), unit_price: field(null) }] });
  const item = toInboxItem(row({ extractions: [{ status: "ok", created_at: "2026-10-28T02:00:00+00:00", raw_json: raw("나중") }, { status: "ok", created_at: "2026-10-28T01:00:00+00:00", raw_json: raw("먼저") }] }), senders)!;
  assert.equal(item.line?.product, "나중");
});

test("메일이 없는 행은 건너뛴다", () => {
  assert.deepEqual(toInboxItems([row({ mail_messages: null }), row({ id: "req-2" })], senders).map((i) => i.id), ["req-2"]);
});

test("읽은 건수보다 전체가 많을 때만 잘렸다는 안내가 나온다", () => {
  assert.equal(truncationNotice(null, 200), null);
  assert.equal(truncationNotice(200, 200), null);
  assert.equal(truncationNotice(150, 150), null);
  assert.match(truncationNotice(250, 200)!, /최근 200건만.*전체 250건/);
});

const noLines = (status = "ok") => [{ status, created_at: "2026-10-28T01:00:01+00:00", raw_json: { lines: [] } }];

test("추출은 끝났는데 읽은 품목이 없으면 읽음으로 표시하고 확인 필요의 이유를 읽은 품목 없음으로 말한다(거래처가 맞아도)", () => {
  const item = toInboxItem(row({ ai_stage: "needs_review", extractions: noLines() }), senders)!;
  assert.equal(item.read, true);
  assert.equal(item.line, null);
  assert.equal(item.reason, "읽은 품목 없음");
});

test("거래처가 식별되지 않아도 품목이 없으면 이유는 읽은 품목 없음이 먼저다", () => {
  const unknown = { ...row().mail_messages!, from_address: "who@else.example" };
  assert.equal(toInboxItem(row({ ai_stage: "needs_review", extractions: noLines(), mail_messages: unknown }), senders)!.reason, "읽은 품목 없음");
});

test("추출 기록이 없거나 실패한 접수 건은 읽음이 아니다(추출 전)", () => {
  assert.equal(toInboxItem(row({ ai_stage: "classified", extractions: [] }), senders)!.read, false);
  assert.equal(toInboxItem(row({ ai_stage: "classified", extractions: noLines("failed") }), senders)!.read, false);
  assert.equal(toInboxItem(row({ ai_stage: "needs_review", extractions: [] }), senders)!.reason, "확인 필요"); // 읽은 기록이 없으면 품목이 없다고 말하지 않는다
});

test("본문 미리보기는 줄바꿈을 맞추고 앞뒤 공백과 3줄 이상 이어진 빈 줄을 정리한다", () => {
  assert.equal(bodyPreview("  안녕하세요\r\n\r\n\r\n\r\n양파 10kg  \r\n"), "안녕하세요\n\n양파 10kg");
});

test("본문 미리보기는 비었거나 공백뿐이면 null이다(빈 칸을 원문처럼 보이지 않는다)", () => {
  assert.equal(bodyPreview(null), null);
  assert.equal(bodyPreview(undefined), null);
  assert.equal(bodyPreview(" \n\t "), null);
});

test("본문 미리보기는 1200자를 넘으면 자르고 말줄임표를 붙이며 정확히 1200자는 그대로 둔다", () => {
  const cut = bodyPreview("가".repeat(1500))!;
  assert.equal(cut.length, 1201);
  assert.ok(cut.endsWith("…"));
  assert.equal(bodyPreview("나".repeat(1200)), "나".repeat(1200));
});

test("메일 본문이 카드의 bodyText로 가고 본문이 없거나 비면 null이다", () => {
  const mail = row().mail_messages!;
  assert.equal(toInboxItem(row({ mail_messages: { ...mail, body_text: "양파 10kg 부탁" } }), senders)!.bodyText, "양파 10kg 부탁");
  assert.equal(toInboxItem(row(), senders)!.bodyText, null);
  assert.equal(toInboxItem(row({ mail_messages: { ...mail, body_text: "" } }), senders)!.bodyText, null);
});

test("접수함 상세는 AI가 읽은 건이면 저장된 추출 결과로 정리 결과와 원문 근거를 만든다", () => {
  const mail = { ...row().mail_messages!, body_text: "안녕하세요. 양파 50kg 부탁드립니다." };
  const item = toInboxItem(row({ mail_messages: mail }), senders)!;
  const detail = reviewLookup([item])("req-1")!;
  assert.equal(detail.customerName, "가상식당");
  assert.deepEqual(detail.lines.map((l) => [l.productName.value, l.quantity.value, l.unit.value]), [["양파", "50", "kg"], ["감자", "5", "kg"]]);
  assert.ok(detail.chunks.some((c) => c.kind === "body" && c.text.includes("양파 50kg")));
});

test("AI가 아직 읽지 않은 건이나 목록에 없는 id는 상세가 null이라 원문 미리보기로 남는다", () => {
  const unread = toInboxItem(row({ extractions: [] }), senders)!;
  assert.equal(reviewLookup([unread])("req-1"), null);
  assert.equal(reviewLookup([unread])("없는-id"), null);
});

test("읽었지만 품목이 없는 건도 상세를 만든다(빈 품목, 판단 근거는 화면이 읽은 품목 없음으로 보인다)", () => {
  const item = toInboxItem(row({ ai_stage: "needs_review", extractions: noLines() }), senders)!;
  assert.deepEqual(reviewLookup([item])("req-1")!.lines, []);
});
