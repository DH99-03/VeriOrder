import assert from "node:assert/strict";
import { test } from "node:test";
import type { AgreementInput } from "../domain/agreement.ts";
import type { CatalogProduct } from "../domain/registerBody.ts";
import { saveAgreementVia, unitsByName, type SaveContext } from "./agreementSource.ts";

const catalog: CatalogProduct[] = [{ id: "p-onion", name: "양파", aliases: ["Onion"], units: ["kg", "망"] }];
const ctx = (over: Partial<SaveContext> = {}): SaveContext => ({ requestId: "r-1", customerId: "c-1", mailMessageId: "m-1", catalog, ...over });
const input = (over: Partial<AgreementInput> = {}): AgreementInput => ({
  kind: "unit_price", productName: "양파", valueNumber: "1,400", valueDate: "", unit: "kg", currency: "KRW",
  summary: "양파 단가 1,400원으로 인상", effectiveFrom: "2026-10-29", evidence: { source: "body", location: "3번째 문장" }, ...over,
});
const recorder = (status: number, body: unknown = {}) => {
  const calls: { path: string; payload: Record<string, unknown> }[] = [];
  return { calls, post: async (path: string, payload: unknown) => (calls.push({ path, payload: payload as Record<string, unknown> }), { status, body }) };
};

test("저장하면 진짜 id를 실어 /api/agreement_save를 한 번 부른다", async () => {
  const { calls, post } = recorder(200, { agreement: {} });
  const result = await saveAgreementVia(post, ctx(), input());
  assert.equal(result.ok, true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].path, "/api/agreement_save");
  assert.deepEqual(
    [calls[0].payload.customer_id, calls[0].payload.product_id, calls[0].payload.source_mail_id, calls[0].payload.request_id, calls[0].payload.value_number],
    ["c-1", "p-onion", "m-1", "r-1", "1400"],
  );
});

test("거래처가 정해지지 않았거나 메일 id가 없으면 서버를 부르지 않는다", async () => {
  for (const patch of [{ customerId: null }, { mailMessageId: null }]) {
    const { calls, post } = recorder(200);
    const result = await saveAgreementVia(post, ctx(patch), input());
    assert.equal(result.ok, false);
    assert.equal(calls.length, 0);
  }
});

test("품목이 상품 목록에 없거나 단위가 그 품목의 목록에 없으면 칸을 알려 주고 서버를 부르지 않는다", async () => {
  const none = recorder(200);
  assert.equal((await saveAgreementVia(none.post, ctx(), input({ productName: "두리안" }))).ok, false);
  const unit = recorder(200);
  const result = await saveAgreementVia(unit.post, ctx(), input({ unit: "박스" }));
  assert.equal(result.ok, false);
  assert.ok(result.errors?.unit);
  assert.equal(none.calls.length + unit.calls.length, 0);
});

test("서버 응답 코드마다 정해 둔 한국어 안내가 나오고 422는 서버 문장을 보인다", async () => {
  const expected: Record<number, RegExp> = { 400: /잘못된 칸/, 401: /로그인/, 403: /영업지원팀/, 404: /찾을 수 없어요/, 422: /서버가 말한 이유/, 500: /저장하지 못했어요/ };
  for (const [status, pattern] of Object.entries(expected)) {
    const { post } = recorder(Number(status), { error: "서버가 말한 이유" });
    const result = await saveAgreementVia(post, ctx(), input());
    assert.equal(result.ok, false, status);
    assert.match(result.text, pattern, status);
  }
});

test("품목 이름과 별칭 모두로 단위 목록을 찾는다", () => {
  assert.deepEqual(unitsByName(catalog), { 양파: ["kg", "망"], Onion: ["kg", "망"] });
  assert.deepEqual(unitsByName([{ id: "p", name: "대파", aliases: [] }]), {});
});
