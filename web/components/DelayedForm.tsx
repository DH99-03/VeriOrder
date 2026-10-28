"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

const DELAY_SECONDS = 5;

type Props = {
  id?: string; // 하단 고정 바처럼 폼 밖에 있는 버튼이 form 속성으로 이 폼을 제출할 때 쓴다
  action: (formData: FormData) => Promise<void>;
  validate?: () => string | null; // 승인 전 차단: 이유를 알려 주고 멈춘다(버튼을 흐리게 꺼 두지 않는다)
  risk?: string | null; // 위험한 건(단가 편차가 큰 건)이면 한 번 더 확인한다
  children: ReactNode;
};

// 승인은 5초 뒤에 서버로 보낸다. 완료된 주문은 되돌리지 않는 규칙이라 "실행 취소" 대신 그 5초 안에만 취소할 수 있다[가정].
export function DelayedForm({ id, action, validate, risk, children }: Props) {
  const formRef = useRef<HTMLFormElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const bypass = useRef(false);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [count, setCount] = useState<number | null>(null);

  const stop = () => {
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
    setCount(null);
  };

  const start = () => {
    setCount(DELAY_SECONDS);
    let left = DELAY_SECONDS;
    timer.current = setInterval(() => {
      left -= 1;
      setCount(left);
      if (left <= 0) {
        stop();
        bypass.current = true;
        formRef.current?.requestSubmit();
      }
    }, 1000);
  };

  useEffect(() => stop, []);

  const onSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    if (bypass.current) {
      bypass.current = false;
      return;
    }
    e.preventDefault();
    const problem = validate?.() ?? null;
    setError(problem);
    if (problem || count !== null) return;
    if (risk) dialogRef.current?.showModal();
    else start();
  };

  return (
    <form id={id} ref={formRef} action={action} onSubmit={onSubmit}>
      {children}
      {error && (
        <p role="alert" className="notice notice-error sticky-note">
          {error}
        </p>
      )}
      <dialog ref={dialogRef} className="dialog" aria-labelledby="risk-title">
        <strong id="risk-title">{risk}</strong>
        <p className="muted">이 데이터로는 이유를 알 수 없어요. 그래도 등록할까요?</p>
        <div className="actions">
          <button type="button" className="button-quiet" onClick={() => dialogRef.current?.close()}>
            취소
          </button>
          <button
            type="button"
            className="button"
            onClick={() => {
              dialogRef.current?.close();
              start();
            }}
          >
            등록
          </button>
        </div>
      </dialog>
      {count !== null && (
        <div className="toast" role="status">
          <strong>승인했어요 · {count}초 뒤에 등록돼요</strong>
          <div className="countbar"><i style={{ width: `${(count / DELAY_SECONDS) * 100}%` }} /></div>
          <button type="button" className="button-quiet" onClick={stop}>
            취소
          </button>
        </div>
      )}
    </form>
  );
}
