import { uploadEml } from "./actions";

const NOTICES = {
  accepted: { text: "접수했습니다. 목록 맨 위에서 확인하세요.", urgent: false },
  duplicate: { text: "이미 접수된 메일입니다. 새 접수 건을 만들지 않았습니다.", urgent: false },
  invalid: {
    text: ".eml 파일(1MB 이하, 보낸 사람과 Message-ID가 있는 메일)을 올려 주세요.",
    urgent: true,
  },
} as const;

export function UploadForm({ result }: { result?: string }) {
  const notice = result && result in NOTICES ? NOTICES[result as keyof typeof NOTICES] : null;
  return (
    <form action={uploadEml} className="upload">
      <label htmlFor="eml">주문 메일 올리기 (.eml 파일)</label>
      <div className="upload-row">
        <input id="eml" name="eml" type="file" accept=".eml,message/rfc822" required />
        <button type="submit" className="button upload-button">올리기</button>
      </div>
      {notice && (
        <p role={notice.urgent ? "alert" : "status"} className={notice.urgent ? "notice notice-error" : "notice"}>
          {notice.text}
        </p>
      )}
    </form>
  );
}
