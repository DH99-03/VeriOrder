import assert from "node:assert/strict";
import { test } from "node:test";
import { addTurns, checkQuestion, errorMessage, MAX_HISTORY, parseReply, requestIdFromPath, sourceHref, type ChatReply } from "./chat.ts";

const reply = (over: Partial<ChatReply> = {}): ChatReply => ({
  answer: "가상식당 양파 현재 합의 단가: 1,400원", intent: "current_value", refused: false, sources: [], clarification: null, test_data: false, draft: null, ...over,
});

test("빈 질문과 공백만 있는 질문은 보내지 않고 이유를 말한다", () => {
  assert.deepEqual(checkQuestion("   "), { ok: false, message: "질문을 입력해 주세요." });
});

test("500자를 넘으면 보내지 않고 글자 수를 알려 준다", () => {
  const result = checkQuestion("가".repeat(501));
  assert.equal(result.ok, false);
  assert.match(result.ok ? "" : result.message, /500자/);
});

test("앞뒤 공백을 지운 질문을 돌려준다", () => {
  assert.deepEqual(checkQuestion("  양파 단가?  "), { ok: true, question: "양파 단가?" });
});

test("근거 링크: 메일은 접수 건 확인 화면, 초안은 승인 대기함, 주문은 주문 상세", () => {
  assert.equal(sourceHref({ kind: "mail", id: "m1", request_id: "r1", label: "합의 근거 메일" }), "/inbox/r1");
  assert.equal(sourceHref({ kind: "outbound", id: "o1", request_id: "r1", label: "승인 대기 초안" }), "/approvals");
  assert.equal(sourceHref({ kind: "order", id: "ord1", request_id: null, label: "주문" }), "/orders/ord1");
});

test("접수 건을 모르는 메일 근거는 링크 없이 이름만 보인다", () => {
  assert.equal(sourceHref({ kind: "mail", id: "m1", request_id: null, label: "합의 근거 메일" }), null);
});

test("주소에 쓰는 id는 인코딩해 경로를 벗어나지 못하게 한다", () => {
  assert.equal(sourceHref({ kind: "order", id: "a/../b", request_id: null, label: "x" }), "/orders/a%2F..%2Fb");
});

test("대화 기록: 되묻기가 있으면 그 문장을 어시스턴트 말로 남긴다", () => {
  const turns = addTurns([], "양파 단가?", reply({ clarification: "어느 거래처인가요?" }));
  assert.deepEqual(turns, [{ role: "user", text: "양파 단가?" }, { role: "assistant", text: "어느 거래처인가요?" }]);
});

test("대화 기록은 최근 40개만 남긴다", () => {
  let turns = [] as ReturnType<typeof addTurns>;
  for (let i = 0; i < 30; i++) turns = addTurns(turns, `질문 ${i}`, reply({ answer: `답 ${i}` }));
  assert.equal(turns.length, MAX_HISTORY);
  assert.equal(turns[turns.length - 1].text, "답 29");
  assert.equal(turns[0].role, "user");
});

test("응답 모양이 다르면 읽지 않고 null이다", () => {
  assert.equal(parseReply({ answer: 1 }), null);
  assert.equal(parseReply(null), null);
  assert.equal(parseReply({ ...reply(), sources: [{ kind: "x", id: "1", request_id: null, label: "a" }] }), null);
});

test("정상 응답은 그대로 읽는다", () => {
  const ok = reply({ sources: [{ kind: "mail", id: "m1", request_id: "r1", label: "합의 근거 메일" }], test_data: true });
  assert.deepEqual(parseReply(JSON.parse(JSON.stringify(ok))), ok);
});

test("오류 문구는 원인과 해결 힌트를 갖는다", () => {
  assert.match(errorMessage(401), /로그인/);
  assert.match(errorMessage(403), /일반/);
  assert.match(errorMessage(503), /잠시 뒤/);
  assert.match(errorMessage(500), /다시/);
});

test("초안이 실린 응답은 초안(접수 건·제목·본문·검토 의견)까지 읽고, draft가 없는 옛 응답은 null로 읽는다", () => {
  const draft = { request_id: "r1", subject: "수량 확인", body: "수량을 알려 주세요.", problems: ["숫자 '1,400'는 쓸 수 없습니다"] };
  assert.deepEqual(parseReply(JSON.parse(JSON.stringify(reply({ intent: "draft_request", draft })))), reply({ intent: "draft_request", draft }));
  const { draft: _omitted, ...old } = reply();
  assert.equal(parseReply(old)?.draft, null);
  for (const bad of [{ ...draft, subject: 1 }, { ...draft, problems: "x" }, { ...draft, request_id: null }, "text"]) {
    assert.equal(parseReply({ ...reply(), draft: bad }), null);
  }
});

test("접수 건 확인 화면 주소에서만 접수 건 id를 꺼낸다", () => {
  const id = "11111111-2222-4333-8444-555555555555";
  assert.equal(requestIdFromPath(`/inbox/${id}`), id);
  assert.equal(requestIdFromPath(`/inbox/${id}/`), id);
  for (const path of ["/inbox", "/inbox/sample-2", "/orders/" + id, `/inbox/${id}/extra`, null, ""]) assert.equal(requestIdFromPath(path), null, String(path));
});
