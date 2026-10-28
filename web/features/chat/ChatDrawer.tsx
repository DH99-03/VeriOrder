"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useTransition } from "react";
import { ask } from "./actions";
import { addTurns, checkQuestion, MAX_QUESTION, sourceHref, type ChatReply, type ChatTurn } from "./chat.ts";
import "./chat.css";

type Entry = { id: number; question: string; reply?: ChatReply; error?: string };

const EXAMPLES = ["가상식당 양파 지금 단가 얼마야?", "그 단가 어느 메일에서 합의했어?", "그럼 납기는?"];

// 우측 패널(S-06). 조회와 초안 요청만 하고 등록·발송·수정 버튼은 두지 않는다(CLAUDE.md 6-3).
export function ChatDrawer() {
  const [open, setOpen] = useState(false);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [problem, setProblem] = useState("");
  const [pending, startTransition] = useTransition();
  const nextId = useRef(1);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const openButtonRef = useRef<HTMLButtonElement>(null);

  // 닫으면 열기 버튼으로 포커스를 돌려줘 키보드 사용자가 자리를 잃지 않게 한다.
  const closePanel = () => {
    setOpen(false);
    openButtonRef.current?.focus();
  };

  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      openButtonRef.current?.focus();
    };
    window.addEventListener("keydown", close);
    document.body.classList.add("chat-open"); // 넓은 화면에서 본문을 밀어 패널이 가리지 않게 한다(app/globals.css)
    inputRef.current?.focus();
    return () => {
      window.removeEventListener("keydown", close);
      document.body.classList.remove("chat-open");
    };
  }, [open]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [entries, pending]);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (pending) return;
    const checked = checkQuestion(input);
    if (!checked.ok) return setProblem(checked.message);
    setProblem("");
    const id = nextId.current++;
    setInput("");
    setEntries((list) => [...list, { id, question: checked.question }]);
    startTransition(async () => {
      const result = await ask(checked.question, history);
      setEntries((list) => list.map((e) => (e.id === id ? (result.ok ? { ...e, reply: result.reply } : { ...e, error: result.message }) : e)));
      if (result.ok) setHistory((turns) => addTurns(turns, checked.question, result.reply));
    });
  }

  return (
    <>
      <button ref={openButtonRef} type="button" className="chat-toggle" aria-expanded={open} aria-controls="chat-panel" onClick={() => setOpen((v) => !v)}>
        질문하기
      </button>
      {open && (
        <aside id="chat-panel" className="chat-drawer" aria-label="챗봇">
          <header className="chat-head">
            <strong>질문하기</strong>
            <button type="button" className="chat-quiet" onClick={closePanel}>닫기 (Esc)</button>
          </header>
          <p className="chat-note">저장된 합의 값과 근거 메일로만 답해요. 조회와 메일 초안만 하고, 등록·발송·수정은 하지 못해요. 대화는 저장되지 않아요.</p>
          <div ref={logRef} className="chat-log" role="log" aria-live="polite" aria-label="대화">
            {entries.length === 0 && (
              <div className="chat-examples">
                <p className="chat-note">이렇게 물어볼 수 있어요.</p>
                {EXAMPLES.map((text) => (
                  <button key={text} type="button" className="chat-quiet" onClick={() => { setInput(text); inputRef.current?.focus(); }}>{text}</button>
                ))}
              </div>
            )}
            {entries.map((entry) => <Exchange key={entry.id} entry={entry} />)}
            {pending && <p className="chat-note" role="status">찾는 중이에요…</p>}
          </div>
          <form className="chat-form" onSubmit={submit}>
            <label htmlFor="chat-input" className="chat-label">질문을 입력하세요</label>
            <div className="chat-row">
              <input id="chat-input" ref={inputRef} value={input} maxLength={MAX_QUESTION + 50} autoComplete="off"
                aria-describedby={problem ? "chat-problem" : undefined} aria-invalid={problem ? true : undefined}
                onChange={(e) => setInput(e.target.value)} />
              <button type="submit" className="chat-send" disabled={pending}>보내기</button>
            </div>
            {problem && <p id="chat-problem" className="chat-error" role="alert">{problem}</p>}
          </form>
        </aside>
      )}
    </>
  );
}

function Exchange({ entry }: { entry: Entry }) {
  const { reply, error } = entry;
  return (
    <div className="chat-exchange">
      <p className="chat-user">{entry.question}</p>
      {error && <p className="chat-error" role="alert">{error}</p>}
      {reply && (
        <div className="chat-bot">
          <p>{reply.clarification ?? reply.answer}</p>
          {reply.refused && <p className="chat-note">이 요청은 챗봇이 하지 않아요. 확인 화면과 승인 대기함에서 직접 해 주세요.</p>}
          {reply.sources.length > 0 && (
            <ul className="chat-sources" aria-label="근거">
              {reply.sources.map((source, index) => {
                const href = sourceHref(source);
                // 한 메일에 단가·수량 합의가 함께 있으면 같은 메일이 근거로 여러 번 나오므로 순번을 키에 넣는다
                return <li key={`${index}-${source.kind}-${source.id}`}>{href ? <Link href={href}>{source.label}</Link> : source.label}</li>;
              })}
            </ul>
          )}
          {reply.test_data && <span className="chat-chip">시험 자료</span>}
        </div>
      )}
    </div>
  );
}
