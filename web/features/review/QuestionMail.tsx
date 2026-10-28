"use client";

import { useRef } from "react";
import { submitQuestionMail } from "./actions";

// 질문 메일 초안: 확인 화면 안 모달에서 읽고 바로 발송 승인까지 끝낼 수 있다(B-18). 닫거나 "나중에 승인"을 누르면 승인 대기함에 남는다.
export function QuestionMail({ id, customer, missing }: { id: string; customer: string; missing: string[] }) {
  const ref = useRef<HTMLDialogElement>(null);
  const draft = `${customer}님, 안녕하세요.\n${missing.length ? `${missing.join(", ")}을(를) 알려 주시면` : "내용을 확인해 주시면"} 확인 후 등록하겠어요.\n감사합니다.`;
  return (
    <>
      <button type="button" className="button-quiet" onClick={() => ref.current?.showModal()}>
        질문 메일 만들기
      </button>
      <dialog ref={ref} className="dialog" aria-labelledby={`mail-title-${id}`}>
        <form action={submitQuestionMail}>
          <input type="hidden" name="id" value={id} />
          <strong id={`mail-title-${id}`}>질문 메일 초안</strong> <span className="chip">AI 초안</span>
          <div className="field">
            <label htmlFor={`subject-${id}`}>제목</label>
            <input id={`subject-${id}`} name="subject" defaultValue="주문 내용을 알려 주세요" required />
          </div>
          <div className="field">
            <label htmlFor={`body-${id}`}>본문</label>
            <textarea id={`body-${id}`} name="body" rows={5} defaultValue={draft} required />
          </div>
          <p className="muted">승인 전에는 아무 메일도 나가지 않아요. 닫으면 초안은 승인 대기함에 남아요.</p>
          <div className="actions">
            <button type="button" className="button-quiet" onClick={() => ref.current?.close()}>닫기</button>
            <button type="submit" name="intent" value="save" className="button-quiet">나중에 승인</button>
            <button type="submit" name="intent" value="approve" className="button">발송 승인</button>
          </div>
        </form>
      </dialog>
    </>
  );
}
