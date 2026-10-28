import assert from "node:assert/strict";
import { test } from "node:test";
import { acceptUpload, filterInbox, parseEmlHeaders, rowIcon, sortInbox, summarize, type InboxItem } from "./inbox.ts";

const base: InboxItem = {
  id: "1",
  messageId: "a@x.example",
  subject: "주문",
  sender: "가상식당 <a@x.example>",
  customerName: "가상식당",
  format: "본문",
  status: "requested",
  stage: "extracted",
  receivedAt: "2026-05-11T01:00:00.000Z",
  source: "upload",
  line: { product: "양파", quantity: "10", unit: "kg", more: 0 },
  judgement: null,
  reason: null,
};

test("주의 필요한 건이 위, 그 안에서는 최신순이다", () => {
  const older = { ...base, id: "old", receivedAt: "2026-05-10T01:00:00.000Z" };
  const attention = { ...base, id: "att", stage: "needs_review" as const, receivedAt: "2026-05-09T01:00:00.000Z" };
  assert.deepEqual(sortInbox([older, base, attention]).map((i) => i.id), ["att", "1", "old"]);
});

test("오늘 요약 숫자는 한국 시간 날짜로 센다", () => {
  const items = [base, { ...base, id: "2", stage: "needs_review" as const }, { ...base, id: "3", status: "done" as const }];
  const now = new Date("2026-05-11T05:00:00.000Z");
  assert.deepEqual(summarize(items, now), { todayCount: 3, needsReview: 1, pendingApproval: 2 });
  assert.equal(summarize(items, new Date("2026-05-12T05:00:00.000Z")).todayCount, 0);
});

test("메일 머리글에서 Message-ID·보낸 사람·제목을 읽는다", () => {
  const eml = "From: 가상 <a@x.example>\r\nSubject: 급한\r\n 주문\r\nMessage-ID: <m1@x.example>\r\n\r\n본문";
  assert.deepEqual(parseEmlHeaders(eml), {
    messageId: "m1@x.example",
    sender: "가상 <a@x.example>",
    subject: "급한 주문",
    format: "본문",
  });
});

test("보낸 사람이나 Message-ID가 없으면 받지 않는다", () => {
  assert.equal(parseEmlHeaders("Subject: x\n\nbody"), null);
  assert.equal(parseEmlHeaders("From: a@x.example\nSubject: x\n\nbody"), null);
});

test("요약 숫자 필터와 검색으로 건을 걸러 보인다", () => {
  const need = { ...base, id: "n", stage: "needs_review" as const, customerName: "A마트", line: { product: "대파", quantity: "1", unit: null, more: 0 } };
  const done = { ...base, id: "d", status: "done" as const };
  const all = [base, need, done];
  const now = new Date("2026-05-11T05:00:00.000Z");
  assert.deepEqual(filterInbox(all, "need", "", now).map((i) => i.id), ["n"]);
  assert.deepEqual(filterInbox(all, "done", "", now).map((i) => i.id), ["d"]);
  assert.deepEqual(filterInbox(all, "all", "대파", now).map((i) => i.id), ["n"]);
  assert.equal(filterInbox(all, "all", "가상식당", now).length, 3);
});

test("줄 아이콘은 상태에 맞게 붙는다", () => {
  assert.equal(rowIcon({ ...base, stage: "needs_review" }), "⚠");
  assert.equal(rowIcon({ ...base, status: "done" }), "✓");
  assert.equal(rowIcon({ ...base, judgement: { kind: "revision", basis: "발주번호 일치", low: false } }), "✎");
  assert.equal(rowIcon(base), "");
});

test("같은 Message-ID를 두 번 올려도 한 건만 접수된다", () => {
  const mail = { messageId: "m2@x.example", sender: "a@x.example", subject: "t", format: "본문" as const };
  const first = acceptUpload([base], mail, { id: "n1", now: new Date("2026-05-11T02:00:00.000Z") });
  assert.equal(first.outcome, "accepted");
  assert.equal(first.items[0].status, "requested");
  assert.equal(first.items[0].stage, "classified");
  const second = acceptUpload(first.items, mail, { id: "n2", now: new Date() });
  assert.equal(second.outcome, "duplicate");
  assert.equal(second.items.length, first.items.length);
});
