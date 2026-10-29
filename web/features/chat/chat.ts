// 챗봇 패널의 순수 규칙. 응답 모양과 한도는 docs/features/api-flow.md 5장(POST /api/chat)을 따른다.
export type ChatIntent = "current_value" | "evidence" | "status" | "action_request" | "draft_request" | "out_of_scope" | "unclear";
export type ChatSource = { kind: "mail" | "order" | "outbound"; id: string; request_id: string | null; label: string };
// 챗봇이 만든 질문 메일 초안. 저장하지 않은 글이고, 담당자가 "저장"을 눌러야 보낼 메일함에 올라간다.
export type ChatDraft = { request_id: string; subject: string; body: string; problems: string[] };
export type ChatReply = {
  answer: string;
  intent: ChatIntent;
  refused: boolean;
  sources: ChatSource[];
  clarification: string | null;
  test_data: boolean;
  draft: ChatDraft | null;
};
export type ChatTurn = { role: "user" | "assistant"; text: string };

export const MAX_QUESTION = 500;
export const MAX_HISTORY = 40;

const INTENTS: readonly string[] = ["current_value", "evidence", "status", "action_request", "draft_request", "out_of_scope", "unclear"];
const SOURCE_KINDS: readonly string[] = ["mail", "order", "outbound"];

export function checkQuestion(text: string): { ok: true; question: string } | { ok: false; message: string } {
  const question = text.trim();
  if (!question) return { ok: false, message: "질문을 입력해 주세요." };
  if (question.length > MAX_QUESTION) return { ok: false, message: `질문은 ${MAX_QUESTION}자까지 쓸 수 있어요. 지금 ${question.length}자예요. 줄여서 다시 보내 주세요.` };
  return { ok: true, question };
}

// 메일 근거는 접수 건 확인 화면(S-03), 초안은 보낼 메일함(S-05), 주문은 주문 상세(S-10)로 간다.
export function sourceHref(source: ChatSource): string | null {
  if (source.kind === "mail") return source.request_id ? `/inbox/${encodeURIComponent(source.request_id)}` : null;
  if (source.kind === "outbound") return "/approvals";
  return `/orders/${encodeURIComponent(source.id)}`;
}

// 서버는 대화를 저장하지 않으므로 화면이 최근 대화를 들고 있다가 다음 질문에 실어 보낸다.
export function addTurns(history: ChatTurn[], question: string, reply: ChatReply): ChatTurn[] {
  const turns: ChatTurn[] = [...history, { role: "user", text: question }, { role: "assistant", text: reply.clarification ?? reply.answer }];
  return turns.slice(-MAX_HISTORY);
}

const isSource = (value: unknown): value is ChatSource => {
  const s = value as Record<string, unknown> | null;
  return !!s && typeof s === "object" && SOURCE_KINDS.includes(s.kind as string) && typeof s.id === "string"
    && (s.request_id === null || typeof s.request_id === "string") && typeof s.label === "string";
};

const isDraft = (value: unknown): value is ChatDraft => {
  const d = value as Record<string, unknown> | null;
  return !!d && typeof d === "object" && typeof d.request_id === "string" && typeof d.subject === "string" && typeof d.body === "string"
    && Array.isArray(d.problems) && d.problems.every((p) => typeof p === "string");
};

// 접수 건 확인 화면(/inbox/<id>)에서 열었을 때만 그 접수 건 id를 알 수 있다. 초안은 접수 건에 딸려 올라가기 때문이다.
export function requestIdFromPath(pathname: string | null): string | null {
  const m = (pathname ?? "").match(/^\/inbox\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\/?$/i);
  return m ? m[1] : null;
}

export function parseReply(json: unknown): ChatReply | null {
  const r = json as Record<string, unknown> | null;
  if (!r || typeof r !== "object") return null;
  const draft = r.draft ?? null; // draft가 없는 옛 응답은 초안 없음으로 읽는다
  const valid = typeof r.answer === "string" && INTENTS.includes(r.intent as string) && typeof r.refused === "boolean"
    && Array.isArray(r.sources) && r.sources.every(isSource)
    && (r.clarification === null || typeof r.clarification === "string") && typeof r.test_data === "boolean";
  return valid && (draft === null || isDraft(draft)) ? ({ ...r, draft } as unknown as ChatReply) : null;
}

// 사용자에게 보이는 오류: 무슨 일인지, 왜인지, 어떻게 하면 되는지.
export function errorMessage(status: number): string {
  if (status === 401) return "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 질문해 주세요.";
  if (status === 403) return "챗봇은 영업지원팀(일반) 계정만 쓸 수 있어요. 계정 역할을 확인해 주세요.";
  if (status === 400) return "질문 형식이 올바르지 않아요. 내용을 줄이거나 고쳐서 다시 보내 주세요.";
  if (status === 503) return "질문을 분류하는 모델을 지금 쓸 수 없어요. 저장된 값은 바뀌지 않았어요. 잠시 뒤 다시 시도해 주세요.";
  return "답을 가져오지 못했어요. 저장된 값은 바뀌지 않았어요. 잠시 뒤 다시 시도해 주세요.";
}
