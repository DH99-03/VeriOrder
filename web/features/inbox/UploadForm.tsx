import { uploadEml } from "./actions";

const NOTICES = {
  accepted: { text: "접수했어요. 목록 맨 위에서 확인하세요.", urgent: false },
  duplicate: { text: "이미 접수된 메일이에요. 새 접수 건을 만들지 않았어요.", urgent: false },
  invalid: { text: ".eml 파일(1MB 이하, 보낸 사람과 Message-ID가 있는 메일)을 올려 주세요.", urgent: true },
  taken: { text: "다른 담당자가 이미 접수한 메일이에요. 새 접수 건을 만들지 않았어요.", urgent: false },
  login: { text: "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 올려 주세요.", urgent: true },
  forbidden: { text: "메일 올리기는 영업지원팀(일반) 계정만 할 수 있어요. 계정 역할을 확인해 주세요.", urgent: true },
  failed: { text: "메일을 접수하지 못했어요. 잠시 뒤 다시 올려 보세요. 계속되면 관리자에게 알려 주세요.", urgent: true },
} as const;

export function UploadForm({ result }: { result?: string }) {
  const notice = result && result in NOTICES ? NOTICES[result as keyof typeof NOTICES] : null;
  return (
    <details id="upload" className="upload" open={Boolean(notice?.urgent)}>
      <summary>.eml 올리기</summary>
      <form action={uploadEml}>
        <label htmlFor="eml">주문 메일 파일(.eml)</label>
        <div className="upload-row">
          <input id="eml" name="eml" type="file" accept=".eml,message/rfc822" required />
          <button type="submit" className="button-quiet">올리기</button>
        </div>
      </form>
      {notice && (
        <p role={notice.urgent ? "alert" : "status"} className={notice.urgent ? "notice notice-error" : "notice"}>
          {notice.text}
        </p>
      )}
    </details>
  );
}
