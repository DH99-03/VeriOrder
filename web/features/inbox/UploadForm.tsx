import { Icon } from "../../components/Icon";
import { uploadEml, uploadSampleEml } from "./actions";
import { UploadClose } from "./UploadClose";

const NOTICES = {
  accepted: { text: "접수했어요. 목록 맨 위에서 확인하세요.", urgent: false },
  duplicate: { text: "이미 접수된 메일이에요. 새 접수 건을 만들지 않았어요.", urgent: false },
  invalid: { text: ".eml 파일(1MB 이하, 보낸 사람과 Message-ID가 있는 메일)을 올려 주세요.", urgent: true },
  taken: { text: "다른 담당자가 이미 접수한 메일이에요. 새 접수 건을 만들지 않았어요.", urgent: false },
  login: { text: "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 올려 주세요.", urgent: true },
  forbidden: { text: "메일 올리기는 영업지원팀(일반) 계정만 할 수 있어요. 계정 역할을 확인해 주세요.", urgent: true },
  failed: { text: "메일을 접수하지 못했어요. 잠시 뒤 다시 올려 보세요. 계속되면 관리자에게 알려 주세요.", urgent: true },
  limited: { text: "샘플 주문 메일은 10분에 3통까지 만들 수 있어요. 잠시 뒤 다시 눌러 주세요.", urgent: false },
} as const;

// 버튼 아래 작은 팝오버(폭 270px): 버튼을 다시 누르거나 X, Esc로 닫힌다. 올린 결과(접수했어요 등)는 팝오버 밖에 보여서 닫혀도 보인다.
// 오류가 났을 때만 팝오버를 열어 둔다(다시 올릴 수 있게).
export function UploadForm({ result }: { result?: string }) {
  const notice = result && result in NOTICES ? NOTICES[result as keyof typeof NOTICES] : null;
  return (
    <div className="upload-wrap">
      <details id="upload" className="upload" open={notice?.urgent === true}>
        <summary className="button-quiet" aria-controls="upload-pop">.eml 올리기 <Icon name="chevron" /></summary>
        <div id="upload-pop" role="dialog" aria-label=".eml 올리기" className="upload-pop">
          <div className="upload-pop-head">
            <strong>.eml 올리기</strong>
            <UploadClose />
          </div>
          <form action={uploadSampleEml} className="upload-sample">
            <button type="submit" className="button">샘플 주문 메일로 체험</button>
            <p className="muted small">가상 거래처의 주문 메일 한 통을 만들어 바로 접수해요. 파일이 없어도 돼요(10분에 3통까지).</p>
          </form>
          <p className="muted small">또는 파일을 고르거나 끌어다 놓으세요. 올리면 자동으로 닫히고 &ldquo;접수했어요&rdquo;가 나와요.</p>
          <form action={uploadEml}>
            <label htmlFor="eml">주문 메일 파일(.eml)</label>
            <div className="upload-row">
              <input id="eml" name="eml" type="file" accept=".eml,message/rfc822" required />
              <button type="submit" className="button">올리기</button>
            </div>
          </form>
          <p className="muted small">Esc로 닫혀요.</p>
        </div>
      </details>
      {notice && (
        <p role={notice.urgent ? "alert" : "status"} className={notice.urgent ? "notice notice-error" : "notice"}>
          {notice.text}
        </p>
      )}
    </div>
  );
}
