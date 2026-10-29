import { composeMail } from "./actions";

// 새 메일 쓰기: 접수 건을 고르고 제목·본문을 적어 저장하면 아래 "보내기 전" 목록에 올라간다. 보내기는 거기서 정한다.
// 메일은 접수 건 하나에 딸려야 하므로 접수 건과 무관한 메일은 쓸 수 없다. 평소 초안은 챗봇이 써 주고, 이 양식은 직접 쓸 때만 쓴다.
export function ComposeMail({ options }: { options: { id: string; label: string }[] }) {
  return (
    <details className="compose-mail">
      <summary className="button-quiet">새 메일 쓰기</summary>
      {options.length === 0 ? (
        <p className="muted">메일을 쓸 접수 건이 없어요. 접수함에서 주문 메일이 들어온 뒤에 쓸 수 있어요.</p>
      ) : (
        <form action={composeMail} className="mail-edit">
          <div className="field">
            <label htmlFor="compose-request">접수 건 (받는 사람은 그 메일을 보낸 주소예요)</label>
            <select id="compose-request" name="request_id" required defaultValue="">
              <option value="" disabled>접수 건을 골라 주세요</option>
              {options.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="compose-subject">제목</label>
            <input id="compose-subject" name="subject" required maxLength={200} />
          </div>
          <div className="field">
            <label htmlFor="compose-body">본문</label>
            <textarea id="compose-body" name="body" rows={6} required maxLength={5000} />
          </div>
          <button type="submit" className="button">보낼 메일함에 저장</button>
        </form>
      )}
    </details>
  );
}
