import assert from "node:assert/strict";
import { test } from "node:test";
import { approveOutbound, countByStatus, questionBody, rejectOutbound, sendApproved, type OutboundMail } from "./outbound.ts";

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

test("질문 메일은 품목별로 묶어 쓴다", () => {
  const body = questionBody("가상식당", ["양파 · 단위", "대파 · 수량", "대파 · 단위"]);
  assert.match(body, /양파의 단위, 대파의 수량·단위를 알려/);
  assert.match(questionBody("가상식당", ["양파 · 수량"]), /양파의 수량을 알려/);
  assert.doesNotMatch(body, /\(를\)| · /);
  assert.match(questionBody("가상식당", []), /내용을 확인해 주시면/);
});

test("상태별 개수를 센다", () => {
  assert.equal(countByStatus([draft, { ...draft, id: "o2", status: "sent" }], "pending"), 1);
});
