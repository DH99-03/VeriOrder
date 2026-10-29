import assert from "node:assert/strict";
import { test } from "node:test";
import { toOutboundMail, toOutboundMails, type DbOutboundRow } from "./outboundFromDb.ts";

const row = (over: Partial<DbOutboundRow> = {}): DbOutboundRow => ({
  id: "o1", request_id: "r1", to_address: "buyer@sample.example", subject: "수량 확인", body: "수량을 알려 주세요.", created_by: "chatbot",
  status: "pending", created_at: "2026-10-29T02:00:00+00:00", approved_at: null, sent_at: null, failure_reason: null, ...over,
});

test("DB 행이 보낼 메일 한 줄로 바뀐다", () => {
  assert.deepEqual(toOutboundMail(row()), {
    id: "o1", requestId: "r1", toAddress: "buyer@sample.example", subject: "수량 확인", body: "수량을 알려 주세요.", createdBy: "chatbot",
    status: "pending", createdAt: "2026-10-29T02:00:00+00:00", decidedAt: null, sentAt: null, rejectReason: null,
  });
});

test("만든 사람은 ai·chatbot만 알아보고 나머지는 담당자 작성이다, 제목이 없으면 빈 글이다", () => {
  assert.equal(toOutboundMail(row({ created_by: "ai" }))?.createdBy, "ai");
  assert.equal(toOutboundMail(row({ created_by: "8853455a-0000" }))?.createdBy, "person");
  assert.equal(toOutboundMail(row({ subject: null }))?.subject, "");
});

test("사유는 보내지 않은 메일에서만 보내지 않은 사유로 읽는다", () => {
  assert.equal(toOutboundMail(row({ status: "rejected", failure_reason: "내용이 맞지 않아요" }))?.rejectReason, "내용이 맞지 않아요");
  assert.equal(toOutboundMail(row({ status: "approved", failure_reason: "서버 오류" }))?.rejectReason, null);
  assert.equal(toOutboundMail(row({ status: "sent", failure_reason: "예전 사유" }))?.rejectReason, null);
});

test("보내기에 실패한 메일은 실패 사유와 함께 읽는다", () => {
  const failed = toOutboundMail(row({ status: "failed", failure_reason: "Gmail이 거부했습니다" }));
  assert.equal(failed?.status, "failed");
  assert.equal(failed?.rejectReason, "Gmail이 거부했습니다");
});

test("알 수 없는 상태는 건너뛰고 목록은 만든 순서의 반대로(새것이 위) 쌓인다", () => {
  assert.equal(toOutboundMail(row({ status: "x" })), null);
  const list = toOutboundMails([row({ id: "a", created_at: "2026-10-29T01:00:00+00:00" }), row({ id: "b", created_at: "2026-10-29T03:00:00+00:00" }), row({ id: "c", status: "x" })]);
  assert.deepEqual(list.map((m) => m.id), ["b", "a"]);
});
