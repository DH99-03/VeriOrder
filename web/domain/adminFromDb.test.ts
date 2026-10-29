import assert from "node:assert/strict";
import { test } from "node:test";
import { maskEmail, maskName, toAdminEvents, toMembers, toSummary, type DbSummaryRow } from "./adminFromDb.ts";

const row = (over: Partial<DbSummaryRow> = {}): DbSummaryRow => ({ total: 26, requested: 10, approved: 3, rejected: 2, processing: 1, done: 10, other: 0, today: 13, ...over });

test("집계 뷰의 한 줄이 분모와 상태별 숫자로 바뀐다", () => {
  const summary = toSummary(row())!;
  assert.equal(summary.total, 26);
  assert.deepEqual(summary.byStatus, { requested: 10, approved: 3, rejected: 2, processing: 1, done: 10 });
  assert.equal(summary.today, 13);
  assert.equal(summary.mismatch, false);
});

test("상태별 합과 기타를 더해 분모와 다르면 어긋남으로 알린다", () => {
  assert.equal(toSummary(row({ done: 9 }))!.mismatch, true);
  assert.equal(toSummary(row({ done: 9, other: 1 }))!.mismatch, false);
});

test("집계 줄이 없으면 null이다(0건으로 꾸미지 않는다)", () => {
  assert.equal(toSummary(null), null);
});

test("회원은 알 수 없는 역할을 건너뛰고 이름이 없으면 가린 이메일을 쓴다", () => {
  const members = toMembers([
    { id: "a", email: "a@x.test", name: "가나", role: "admin", created_at: "2026-10-27T01:00:00Z" },
    { id: "b", email: "b@x.test", name: null, role: "general", created_at: "2026-10-28T01:00:00Z" },
    { id: "c", email: "c@x.test", name: "  ", role: "executive", created_at: "2026-10-28T02:00:00Z" },
    { id: "d", email: "d@x.test", name: "다라", role: "root", created_at: "2026-10-28T03:00:00Z" },
  ]);
  assert.deepEqual(members.map((m) => [m.id, m.name, m.role]), [["a", "가*", "admin"], ["b", "b***@x.test", "general"], ["c", "c***@x.test", "executive"]]);
  assert.deepEqual(members.map((m) => m.email), ["a***@x.test", "b***@x.test", "c***@x.test"]);
});

test("요청 기록은 최근 것이 위에 오고 요청 번호는 앞 8자만 보인다", () => {
  const events = toAdminEvents([
    { request_id: "11111111-aaaa-bbbb-cccc-000000000001", created_at: "2026-10-29T01:00:00Z", from_status: null, to_status: "requested", actor_role: "system", reason: null },
    { request_id: "11111111-aaaa-bbbb-cccc-000000000001", created_at: "2026-10-29T02:00:00Z", from_status: "requested", to_status: "approved", actor_role: "general", reason: null },
  ]);
  assert.deepEqual(events.map((e) => [e.to, e.requestId]), [["approved", "11111111"], ["requested", "11111111"]]);
  assert.equal(events[0].actor, "일반(담당자)");
  assert.equal(events[1].from, null);
});

test("이메일은 앞 한 글자와 도메인만, 이름은 첫 글자만 보인다", () => {
  assert.equal(maskEmail("tester@gmail.com"), "t***@gmail.com");
  assert.equal(maskEmail("@x.test"), "***@x.test");
  assert.equal(maskEmail("noatsign"), "n***");
  assert.equal(maskName("홍길동"), "홍**");
  assert.equal(maskName("김수"), "김*");
  assert.equal(maskName("Ann Lee"), "A**");
  assert.equal(maskName("김"), "김*");
});
