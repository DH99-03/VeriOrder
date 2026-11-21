import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_EML_BYTES, parseEmlHeaders } from "./inbox.ts";
import { SAMPLE_SENDER, sampleOrderMail } from "./sampleOrderMail.ts";

const NOW = new Date("2026-11-21T12:00:00Z");

test("샘플 메일은 업로드가 받는 형식(보낸 사람·Message-ID)이고 등록된 가상 거래처가 보낸다", () => {
  const parsed = parseEmlHeaders(sampleOrderMail("a1b2c3d4-0000-4000-8000-000000000001", NOW));
  assert.ok(parsed);
  assert.match(parsed.sender, new RegExp(SAMPLE_SENDER.replace(/[.]/g, "\\.")));
  assert.equal(parsed.messageId, "sample-a1b2c3d4-0000-4000-8000-000000000001@gasang-sikdang.example");
  assert.match(parsed.subject, /샘플/);
});

test("누를 때마다 다른 id를 넣으면 Message-ID와 발주번호가 달라 이미 접수됨에 걸리지 않는다", () => {
  const first = sampleOrderMail("11111111-aaaa", NOW);
  const second = sampleOrderMail("22222222-bbbb", NOW);
  assert.notEqual(parseEmlHeaders(first)?.messageId, parseEmlHeaders(second)?.messageId);
  assert.match(first, /PO-DEMO-11111111/);
  assert.match(second, /PO-DEMO-22222222/);
});

test("같은 입력이면 같은 메일이 나오고, 날짜와 납기는 넣어 준 시각을 따른다", () => {
  const mail = sampleOrderMail("33333333-cccc", NOW);
  assert.equal(mail, sampleOrderMail("33333333-cccc", NOW));
  assert.match(mail, /^Date: Sat, 21 Nov 2026 12:00:00 GMT$/m);
  assert.match(mail, /납기는 2026-11-28입니다/);
});

test("본문에 품목·수량·단가가 있고, 접수 제외 규칙에 걸리는 링크는 없으며 크기 한도 안이다", () => {
  const mail = sampleOrderMail("44444444-dddd", NOW);
  assert.match(mail, /양파 100kg, 단가 1,200원/);
  assert.match(mail, /대파 40단, 단가 2,800원/);
  assert.doesNotMatch(mail, /https?:|www\./);
  assert.ok(new TextEncoder().encode(mail).byteLength < MAX_EML_BYTES);
});
