"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { ask } from "./actions";
import { addTurns, checkQuestion, MAX_QUESTION, requestIdFromPath, sourceHref, type ChatReply, type ChatTurn } from "./chat.ts";
import { saveDraft } from "./draftActions";
import "./chat.css";

// draft: 챗봇이 만든 초안을 어떻게 했는지(저장 중·저장함·저장 안 함·저장 실패 안내)
type DraftState = { step: "saving" | "saved" | "discarded" | "failed"; message?: string };
type Entry = { id: number; question: string; reply?: ChatReply; error?: string; draft?: DraftState };

const ROBOT_SRC = "/chatbot/chatimg_r.png";
const TITLE = "주문 이메일 AI 도우미";
const EXAMPLES = ["가상식당 양파 지금 단가 얼마야?", "그 단가 어느 메일에서 합의했어?", "그럼 납기는?"];

// 오른쪽 아래 떠 있는 로봇 버튼과 대화창(S-06). 공용 레이아웃에 한 번만 두고, 창을 닫아도 이 컴포넌트가 그대로 있어
// 대화·입력 중인 글·진행 중인 응답이 유지된다(저장소에는 쓰지 않는다). 조회와 초안 요청만 하고 등록·발송·수정 버튼은 두지 않는다.
export function ChatDrawer() {
  const [open, setOpen] = useState(false);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [problem, setProblem] = useState("");
  const [pending, startTransition] = useTransition();
  const requestId = requestIdFromPath(usePathname());
  const nextId = useRef(1);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const robotRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  // 열면 입력창으로, 닫으면 로봇 버튼으로 포커스를 옮긴다. 로봇 버튼은 열려 있는 동안 숨겨져 있으므로 닫힌 뒤(화면 반영 뒤)에 옮긴다.
  useEffect(() => {
    if (open) inputRef.current?.focus();
    else if (wasOpen.current) robotRef.current?.focus();
    wasOpen.current = open;
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  // 새 메시지가 오거나 창을 열 때 맨 아래로(메시지는 보낸 순서대로 쌓는다)
  useEffect(() => {
    if (open) logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [entries, pending, open]);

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
      const result = await ask(checked.question, history, requestId);
      setEntries((list) => list.map((e) => (e.id === id ? (result.ok ? { ...e, reply: result.reply } : { ...e, error: result.message }) : e)));
      if (result.ok) setHistory((turns) => addTurns(turns, checked.question, result.reply));
    });
  }

  const setDraft = (id: number, draft: DraftState) => setEntries((list) => list.map((e) => (e.id === id ? { ...e, draft } : e)));

  function save(entry: Entry) {
    const draft = entry.reply?.draft;
    if (!draft || entry.draft?.step === "saving" || entry.draft?.step === "saved") return;
    setDraft(entry.id, { step: "saving" });
    void saveDraft(draft.request_id, draft.subject, draft.body).then((result) => setDraft(entry.id, result.ok ? { step: "saved" } : { step: "failed", message: result.message }));
  }

  // 한글 조합 중 Enter(글자 확정)는 보내기가 아니다
  function keepIme(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) event.preventDefault();
  }

  return (
    <div className={open ? "chatbot-root open" : "chatbot-root"}>
      <button ref={robotRef} type="button" className="chatbot-fab" aria-label={`${TITLE} 열기`} title={`${TITLE} 열기`}
        aria-expanded={open} aria-controls="chatbot-panel" onClick={() => setOpen(true)}>
        {/* 투명 PNG 한 장을 CSS로 잘라 쓴다(next/image가 크기를 줄이면 잘린 모습이 달라진다) */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={ROBOT_SRC} alt="" className="chatbot-fab-img" width={104} height={104} />
        <span className="chatbot-fab-label">AI 도우미</span>
      </button>
      <section id="chatbot-panel" className="chatbot-panel" role="dialog" aria-labelledby="chatbot-title">
        <header className="chatbot-head">
          <div className="chatbot-head-left">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={ROBOT_SRC} alt="" className="chatbot-avatar" width={34} height={34} />
            <div>
              <div id="chatbot-title" className="chatbot-title">{TITLE}</div>
              <div className="chatbot-sub">승인한 주문과 저장한 합의로 답해요</div>
            </div>
          </div>
          <button type="button" className="chatbot-close" aria-label="대화창 닫기" title="닫기 (Esc)" onClick={() => setOpen(false)}>×</button>
        </header>
        <div className="chatbot-body">
          <div ref={logRef} className="chatbot-messages" role="log" aria-live="polite" aria-label="대화">
            <p className="chatbot-msg chatbot-bot">
              안녕하세요. 승인한 주문과 저장한 합의의 값(단가·수량·납기)을 근거 메일과 함께 답해요. 조회와 메일 초안만 하고, 등록·발송·수정은 하지 못해요. 대화는 저장되지 않아요.
            </p>
            {entries.map((entry) => <Exchange key={entry.id} entry={entry} onNavigate={() => setOpen(false)} onSave={() => save(entry)} onDiscard={() => setDraft(entry.id, { step: "discarded" })} />)}
            {pending && <p className="chatbot-msg chatbot-bot chatbot-wait" role="status">찾는 중이에요…</p>}
          </div>
        </div>
        <div className="chatbot-suggest" role="group" aria-label="추천 질문">
          {EXAMPLES.map((text) => (
            <button key={text} type="button" className="chatbot-chip" onClick={() => { setInput(text); inputRef.current?.focus(); }}>{text}</button>
          ))}
        </div>
        <form className="chatbot-form" onSubmit={submit}>
          <label htmlFor="chatbot-input" className="chatbot-label">질문을 입력하세요</label>
          <input id="chatbot-input" ref={inputRef} className="chatbot-input" value={input} maxLength={MAX_QUESTION + 50} autoComplete="off"
            placeholder="질문을 입력하세요 (예: 양파 단가)" aria-describedby={problem ? "chatbot-problem" : undefined} aria-invalid={problem ? true : undefined}
            onChange={(e) => setInput(e.target.value)} onKeyDown={keepIme} />
          <button type="submit" className="chatbot-send" aria-label="보내기" title="보내기" disabled={pending}>➤</button>
          {problem && <p id="chatbot-problem" className="chatbot-problem" role="alert">{problem}</p>}
        </form>
      </section>
    </div>
  );
}

// onNavigate: 근거 링크를 누르면 창을 닫아 목적지가 바로 보이게 한다(같은 화면으로 가는 링크라도 눌렀다는 반응이 보인다). 대화는 창을 닫아도 유지된다.
function Exchange({ entry, onNavigate, onSave, onDiscard }: { entry: Entry; onNavigate: () => void; onSave: () => void; onDiscard: () => void }) {
  const { reply, error } = entry;
  return (
    <>
      <p className="chatbot-msg chatbot-user">{entry.question}</p>
      {error && <p className="chatbot-msg chatbot-error" role="alert">{error}</p>}
      {reply && (
        <div className="chatbot-msg chatbot-bot">
          <p>{reply.clarification ?? reply.answer}</p>
          {reply.refused && <p className="chatbot-note">이 요청은 챗봇이 하지 않아요. 확인 화면과 보낼 메일함에서 직접 해 주세요.</p>}
          {reply.sources.length > 0 && (
            <ul className="chatbot-sources" aria-label="근거">
              {reply.sources.map((source, index) => {
                const href = sourceHref(source);
                // 한 메일에 단가·수량 합의가 함께 있으면 같은 메일이 근거로 여러 번 나오므로 순번을 키에 넣는다
                return <li key={`${index}-${source.kind}-${source.id}`}>{href ? <Link href={href} onClick={onNavigate}>{source.label}</Link> : source.label}</li>;
              })}
            </ul>
          )}
          {reply.draft && <DraftCard draft={reply.draft} state={entry.draft} onNavigate={onNavigate} onSave={onSave} onDiscard={onDiscard} />}
          {reply.test_data && <span className="chatbot-badge">시험 자료</span>}
        </div>
      )}
    </>
  );
}

// 챗봇이 만든 질문 메일 초안. 저장하기 전에는 아무것도 올라가지 않고, 저장해도 보낼 메일함에서 보내기를 눌러야 발송 절차가 이어진다.
function DraftCard({ draft, state, onNavigate, onSave, onDiscard }: { draft: NonNullable<ChatReply["draft"]>; state?: DraftState; onNavigate: () => void; onSave: () => void; onDiscard: () => void }) {
  const done = state?.step === "saved" || state?.step === "discarded";
  return (
    <div className="chatbot-draft">
      <strong>{draft.subject}</strong>
      <pre className="chatbot-draft-body">{draft.body}</pre>
      {state?.step === "saved" && <p role="status">보낼 메일함에 올렸어요. 다듬고 보내는 것은 <Link href="/approvals" onClick={onNavigate}>보낼 메일함</Link>에서 정해요.</p>}
      {state?.step === "discarded" && <p role="status">저장하지 않았어요. 다시 써 달라고 요청할 수 있어요.</p>}
      {state?.step === "failed" && <p role="alert" className="chatbot-draft-error">{state.message}</p>}
      {!done && (
        <div className="chatbot-draft-actions">
          <button type="button" onClick={onSave} disabled={state?.step === "saving"}>{state?.step === "saving" ? "저장하는 중…" : "보낼 메일함에 저장"}</button>
          <button type="button" className="chatbot-draft-quiet" onClick={onDiscard} disabled={state?.step === "saving"}>저장 안 함</button>
        </div>
      )}
    </div>
  );
}
