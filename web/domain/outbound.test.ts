import assert from "node:assert/strict";
import { test } from "node:test";
import { approveOutbound, countByStatus, OUTBOUND_LABEL, outboundResultFor, rejectOutbound, sendApproved, sendResultFor, type OutboundMail } from "./outbound.ts";

const now = new Date("2026-10-28T05:00:00.000Z");
const draft: OutboundMail = {
  id: "o1",
  requestId: "sample-2",
  toAddress: "a@sample.example",
  subject: "확인 부탁",
  body: "본문",
  createdBy: "ai",
  status: "pending",
  createdAt: "2026-10-28T04:00:00.000Z",
  decidedAt: null,
  sentAt: null,
  rejectReason: null,
};

test("승인 전에는 보낼 수 없다", () => {
  const result = sendApproved(draft, now);
  assert.equal(result.error, "승인되지 않은 메일은 보낼 수 없습니다");
  assert.equal(result.mail.sentAt, null);
});

test("승인한 메일만 보낼 수 있다", () => {
  const approved = approveOutbound(draft, now).mail;
  assert.equal(approved.status, "approved");
  assert.equal(sendApproved(approved, now).mail.status, "sent");
});

test("이미 처리된 메일은 다시 승인하거나 반려할 수 없다", () => {
  const sent = sendApproved(approveOutbound(draft, now).mail, now).mail;
  assert.equal(approveOutbound(sent, now).error, "이미 처리된 메일입니다");
  assert.equal(rejectOutbound(sent, "사유", now).error, "이미 처리된 메일입니다");
});

test("반려는 사유가 있어야 하고 반려된 메일은 보낼 수 없다", () => {
  assert.equal(rejectOutbound(draft, "   ", now).error, "반려 사유를 입력하세요");
  const rejected = rejectOutbound(draft, " 내용 수정 필요 ", now).mail;
  assert.equal(rejected.rejectReason, "내용 수정 필요");
  assert.equal(sendApproved(rejected, now).error, "승인되지 않은 메일은 보낼 수 없습니다");
});

test("상태별 개수를 센다", () => {
  assert.equal(countByStatus([draft, { ...draft, id: "o2", status: "sent" }], "pending"), 1);
});

test("서버 응답 코드마다 보낼 메일함 안내 코드가 정해져 있다", () => {
  assert.equal(outboundResultFor(200, "approved"), "approved");
  assert.equal(outboundResultFor(200, "rejected"), "rejected");
  assert.equal(outboundResultFor(200, "saved"), "saved");
  const expected: Record<number, string> = { 409: "closed", 404: "gone", 401: "login", 403: "forbidden", 400: "invalid", 500: "failed", 0: "failed" };
  for (const [status, code] of Object.entries(expected)) assert.equal(outboundResultFor(Number(status), "approved"), code, status);
});

test("보내기 결과는 서버가 돌려준 메일 상태까지 보고 안내 코드를 정한다", () => {
  const reply = (status: string) => ({ outbound: { status } });
  assert.equal(sendResultFor(200, reply("sent")), "sent");
  assert.equal(sendResultFor(200, reply("failed")), "send-failed");
  assert.equal(sendResultFor(200, reply("approved")), "approved"); // 발송 스위치가 꺼져 상태만 바뀐 경우
  assert.equal(sendResultFor(200, null), "approved");
  assert.equal(sendResultFor(412, null), "needs-gmail"); // 보낼 Gmail이 없거나 보내기 권한이 없음
  assert.equal(sendResultFor(409, null), "closed");
  assert.equal(sendResultFor(0, null), "failed");
  assert.equal(OUTBOUND_LABEL.failed, "보내기 실패");
});
