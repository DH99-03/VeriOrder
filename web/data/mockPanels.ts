import { changeRole, type Member } from "../domain/members";
import { approveOutbound, rejectOutbound, sendApproved, type OutboundMail } from "../domain/outbound";
import type { Role } from "../domain/access";
import type { CompanySettings } from "../domain/settings";

// 가상(시험 자료). 설정·승인 대기함·회원 목록의 메모리 저장소다. 서버를 다시 켜면 처음으로 돌아간다.
// shortcut: 세 저장소를 한 파일에 둔다. DB(company_settings, outbound_mails, profiles) 연결 때 각각 바꾼다.
type Store = { __settings?: CompanySettings; __outbound?: OutboundMail[]; __members?: Member[] };
const store = globalThis as unknown as Store;

const HOUR = 3_600_000;

// 시험용 가정 값(ERD 4-6: 허용 오차 10%, 기준가 3일). 값은 팀 합의 전이다.
export const getSettings = (): CompanySettings =>
  (store.__settings ??= { tolerancePct: 10, baselineDays: 3, marketAdapter: "at" });
export const saveSettings = (value: CompanySettings) => void (store.__settings = value);

function seedOutbound(): OutboundMail[] {
  const base = { createdBy: "ai" as const, status: "pending" as const, decidedAt: null, sentAt: null, rejectReason: null };
  return [
    {
      ...base,
      id: "out-1",
      requestId: "sample-2",
      toAddress: "purchase@sample-restaurant.example",
      subject: "[확인 부탁] 주문 단위·수량 확인",
      body: "가상식당 구매팀 담당자님, 안녕하세요.\n양파 10의 단위(kg 또는 박스)와 대파의 수량·단위를 알려 주시면 확인 후 등록하겠습니다.\n감사합니다.",
      createdAt: new Date(Date.now() - 2 * HOUR).toISOString(),
    },
    {
      ...base,
      id: "out-2",
      requestId: "sample-3",
      toAddress: "purchase@gasang-cafeteria.example",
      subject: "[확인 부탁] 급식 주문서 항목",
      body: "가상급식센터 담당자님, 안녕하세요.\n첨부하신 주문서 중 단위가 적히지 않은 항목이 있어 확인을 부탁드립니다.\n감사합니다.",
      createdAt: new Date(Date.now() - 5 * HOUR).toISOString(),
    },
  ];
}

export const getOutbox = (): OutboundMail[] => (store.__outbound ??= seedOutbound());

const replace = (updated: OutboundMail) => void (store.__outbound = getOutbox().map((m) => (m.id === updated.id ? updated : m)));

// 접수 건에서 만든 질문 메일 초안을 승인 대기함에 올린다. 받는 사람은 가상 주소이고 작성자는 AI 초안이다(승인 전에는 발송되지 않는다).
export function addDraft(requestId: string, subject: string, body: string, createdBy: OutboundMail["createdBy"] = "ai"): string {
  // 같은 접수 건의 같은 내용 초안이 대기 중이면 새로 만들지 않는다(질문 메일 버튼을 두 번 눌러도 한 통).
  const same = getOutbox().find((m) => m.requestId === requestId && m.status === "pending" && m.body === body);
  if (same) return same.id;
  const id = `out-${crypto.randomUUID().slice(0, 8)}`;
  const draft: OutboundMail = {
    id,
    requestId,
    toAddress: "purchase@sample-restaurant.example",
    subject,
    body,
    createdBy,
    status: "pending",
    createdAt: new Date().toISOString(),
    decidedAt: null,
    sentAt: null,
    rejectReason: null,
  };
  store.__outbound = [draft, ...getOutbox()];
  return id;
}

// 승인하면 곧바로 보낸 것으로 처리한다(가짜 발송기, 실제 메일은 나가지 않는다).
export function approveDraft(id: string): string | null {
  const mail = getOutbox().find((m) => m.id === id);
  if (!mail) return "메일을 찾을 수 없습니다";
  const approved = approveOutbound(mail, new Date());
  if (approved.error) return approved.error;
  replace(sendApproved(approved.mail, new Date()).mail);
  return null;
}

export function rejectDraft(id: string, reason: string): string | null {
  const mail = getOutbox().find((m) => m.id === id);
  if (!mail) return "메일을 찾을 수 없습니다";
  const rejected = rejectOutbound(mail, reason, new Date());
  if (rejected.error) return rejected.error;
  replace(rejected.mail);
  return null;
}

const seedMembers = (): Member[] => [
  { id: "m1", name: "가상 개발자", email: "admin@sample.example", role: "admin", joinedAt: new Date(Date.now() - 72 * HOUR).toISOString() },
  { id: "m2", name: "가상 담당자 A", email: "staff-a@sample.example", role: "general", joinedAt: new Date(Date.now() - 48 * HOUR).toISOString() },
  { id: "m3", name: "가상 담당자 B", email: "staff-b@sample.example", role: "general", joinedAt: new Date(Date.now() - 24 * HOUR).toISOString() },
  { id: "m4", name: "가상 경영", email: "exec@sample.example", role: "executive", joinedAt: new Date(Date.now() - 12 * HOUR).toISOString() },
];

export const getMembers = (): Member[] => (store.__members ??= seedMembers());

export function setMemberRole(id: string, role: Role): string | null {
  const result = changeRole(getMembers(), id, role);
  if (!result.error) store.__members = result.members;
  return result.error;
}
