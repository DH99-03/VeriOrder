import { diffLines, FIELD_LABEL, type ReviewDetail } from "../../domain/review";

// 수정 메일의 변경 전후. 바뀐 칸 목록을 위에 두고 이전 메일과 수정 메일의 원문을 나란히 보인다. 이전 값은 지우지 않고 "대체됨"으로 남는다.
export function Compare({ detail, previousText }: { detail: ReviewDetail; previousText: string }) {
  if (detail.verdict.kind !== "revision") return null;
  const changes = diffLines(detail.verdict.before, detail.lines);
  const nowText = detail.chunks.filter((c) => c.kind !== "header").map((c) => c.text).join(" ");
  return (
    <section aria-labelledby="compare-title" className="panel">
      <h2 id="compare-title">변경 전후</h2>
      {changes.length === 0 ? (
        <p>바뀐 값이 없어요.</p>
      ) : (
        <>
          <p>
            <strong>바뀐 칸 {changes.length}곳</strong>
          </p>
          <ul className="changes">
            {changes.map((c) => (
              <li key={`${c.productName}-${c.field}`}>
                {c.productName} · {FIELD_LABEL[c.field]}: <del>{c.before ?? "없음"}</del> → <ins>{c.after}</ins>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="cols">
        <div className="box-text">
          <span className="muted">이전 메일</span>
          <p>{previousText}</p>
        </div>
        <div className="box-text">
          <span className="muted">수정 메일</span>
          <p>{nowText}</p>
        </div>
      </div>
      <p className="muted">이전 값은 지우지 않고 승인하면 &ldquo;대체됨&rdquo;으로 남아요. 원문에 없는 칸은 그대로예요.</p>
    </section>
  );
}
