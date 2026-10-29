import { formatReceivedAt } from "./inbox.ts";

// 보낼 메일함의 "새 메일 쓰기"에서 접수 건을 고르는 선택지. 메일은 접수 건 하나에 딸려 올라가고 받는 사람은 그 접수 건 메일의 발신 주소다.
export const SUBJECT_PREVIEW = 30;

type ComposeSource = { id: string; subject: string; customerName: string | null; receivedAt: string };

export function composeOptions(items: readonly ComposeSource[]): { id: string; label: string }[] {
  return items.map((item) => {
    const subject = item.subject.trim() === "" ? "(제목 없음)" : item.subject.length > SUBJECT_PREVIEW ? `${item.subject.slice(0, SUBJECT_PREVIEW)}…` : item.subject;
    return { id: item.id, label: `${item.customerName ?? "거래처 미식별"} · ${subject} · ${formatReceivedAt(item.receivedAt)}` };
  });
}
