import assert from "node:assert/strict";
import { test } from "node:test";
import { acceptUpload, filterInbox, pageOf, parseEmlHeaders, recentItems, rowIcon, sortInbox, sortInboxBy, summarize, type InboxItem } from "./inbox.ts";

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

test("정렬 선택: 거래처 미식별은 거래처순에서 뒤로, 기본은 확인 필요 먼저", () => {
  const a = { ...base, id: "a", customerName: "나식당", receivedAt: "2026-10-28T01:00:00.000Z" };
  const b = { ...base, id: "b", customerName: "가식당", receivedAt: "2026-10-28T02:00:00.000Z" };
  const c = { ...base, id: "c", customerName: null, receivedAt: "2026-10-28T03:00:00.000Z" };
  assert.deepEqual(sortInboxBy([a, b, c], "customer").map((i) => i.id), ["b", "a", "c"]);
  assert.deepEqual(sortInboxBy([a, b, c], "newest").map((i) => i.id), ["c", "b", "a"]);
  assert.deepEqual(sortInboxBy([a, b, c], "oldest").map((i) => i.id), ["a", "b", "c"]);
  assert.deepEqual(sortInboxBy([a, b, c], "attention").map((i) => i.id), sortInbox([a, b, c]).map((i) => i.id));
});

test("단계(요청 상태)로도 걸러 볼 수 있다", () => {
  const items = [{ ...base, id: "1", status: "approved" as const }, { ...base, id: "2", status: "rejected" as const }, { ...base, id: "3" }];
  const now = new Date("2026-10-28T05:00:00.000Z");
  assert.deepEqual(filterInbox(items, "approved", "", now).map((i) => i.id), ["1"]);
  assert.deepEqual(filterInbox(items, "rejected", "", now).map((i) => i.id), ["2"]);
  assert.equal(filterInbox(items, "all", "", now).length, 3);
});

test("쪽 이동: 범위 밖 쪽 번호는 맞춘다", () => {
  const items = Array.from({ length: 31 }, (_, i) => i);
  assert.deepEqual(pageOf(items, 1, 15), { items: items.slice(0, 15), page: 1, pages: 3 });
  assert.equal(pageOf(items, 99, 15).page, 3);
  assert.equal(pageOf(items, 99, 15).items.length, 1);
  assert.equal(pageOf(items, Number.NaN, 15).page, 1);
  assert.deepEqual(pageOf([], 1, 15), { items: [], page: 1, pages: 1 });
});

test("홈의 최근 접수는 조건에 맞는 건을 최신순으로 limit건만 준다", () => {
  const now = new Date("2026-10-28T05:00:00.000Z");
  const mk = (id: string, hour: number, over: Partial<InboxItem> = {}) => ({ ...base, id, receivedAt: `2026-10-28T0${hour}:00:00.000Z`, ...over });
  const items = [mk("a", 1), mk("b", 3, { stage: "needs_review" as const }), mk("c", 2), mk("d", 4, { status: "done" as const })];
  assert.deepEqual(recentItems(items, "all", now, 3).map((i) => i.id), ["d", "b", "c"]);
  assert.deepEqual(recentItems(items, "need", now).map((i) => i.id), ["b"]);
  assert.deepEqual(recentItems(items, "requested", now).map((i) => i.id), ["b", "c", "a"]);
  assert.deepEqual(recentItems([], "all", now), []);
});
