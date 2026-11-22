import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_EML_BYTES, parseEmlHeaders } from "./inbox.ts";
import { SAMPLE_LIMIT, SAMPLE_SENDER, SAMPLE_SUBJECT, sampleLimitReached, sampleOrderMail } from "./sampleOrderMail.ts";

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
  assert.ok(mail.includes(`\r\nSubject: ${SAMPLE_SUBJECT}\r\n`)); // 횟수 제한이 이 제목으로 샘플을 센다
  assert.doesNotMatch(mail, /https?:|www\./);
  assert.ok(new TextEncoder().encode(mail).byteLength < MAX_EML_BYTES);
});

test("샘플은 kg 품목 하나만 담아 승인해도 분석 카드(대파 단 환산)를 바꾸지 않는다", () => {
  const mail = sampleOrderMail("55555555-eeee", NOW);
  assert.doesNotMatch(mail, /대파|단,/);
  assert.equal((mail.match(/단가/g) ?? []).length, 1);
});

const minutesAgo = (m: number) => new Date(NOW.getTime() - m * 60_000);

test("최근 10분 안에 3통을 만들었으면 더 만들지 못하고, 2통이면 만들 수 있다", () => {
  assert.equal(SAMPLE_LIMIT.max, 3);
  assert.equal(SAMPLE_LIMIT.windowMinutes, 10);
  assert.equal(sampleLimitReached([minutesAgo(1), minutesAgo(2), minutesAgo(9)], NOW), true);
  assert.equal(sampleLimitReached([minutesAgo(1), minutesAgo(2)], NOW), false);
  assert.equal(sampleLimitReached([], NOW), false);
});

test("10분보다 오래된 샘플은 세지 않는다(경계: 정확히 10분 전은 세지 않음)", () => {
  assert.equal(sampleLimitReached([minutesAgo(1), minutesAgo(2), minutesAgo(10)], NOW), false);
  assert.equal(sampleLimitReached([minutesAgo(11), minutesAgo(30), minutesAgo(60), minutesAgo(1)], NOW), false);
});
