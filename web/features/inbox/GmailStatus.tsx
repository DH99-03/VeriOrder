import "./inbox.css";

// 새 메일 확인 결과는 읽음 / 내용 없음 / 못 읽음 세 경우로 구분하고 받은 시각을 붙인다(CLAUDE.md 6-1).
// shortcut: 실제 Gmail 수신(동현 조각 19)과 연결하기 전이라 "읽음, 새 메일 없음"으로 고정해 보인다.
// 시험 자료를 보일 때만 쓴다. 실제 DB를 읽을 때는 확인한 값이 없어 보이지 않는다.
export function GmailStatus({ checkedAt }: { checkedAt: string }) {
  return (
    <p className="gmail" role="status">
      ✉ Gmail 연결됨 · 받은 시각 {checkedAt} · 새 메일이 없어요 (읽음) <span className="muted">· 시험 자료</span>
    </p>
  );
}

export function GmailFailed({ lastReadAt }: { lastReadAt: string }) {
  return (
    <p className="gmail gmail-bad" role="alert">
      ⚠ Gmail을 못 읽었어요 · 마지막으로 읽은 시각 {lastReadAt} · .eml 올리기는 계속 쓸 수 있어요
    </p>
  );
}
