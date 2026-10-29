// 접수함 패널에 추출값이 없을 때 쓰는 원문 카드. 본문이 비었으면 그렇다고 알려서 빈 칸을 원문처럼 보이지 않는다.
// read는 AI가 이미 읽었는가(성공한 추출 기록)이고, hasProduct는 목록에 읽은 품목이 보이는가다.
export function MailBodyPreview({ body, read, hasProduct }: { body: string | null; read: boolean; hasProduct: boolean }) {
  const notice = !read
    ? "AI가 아직 값을 읽지 않았어요(추출 전). 받은 메일 원문이에요."
    : hasProduct
      ? "받은 메일 원문이에요. 정리한 값과 근거는 \"자세히 보기\"에서 확인해요."
      : "AI가 읽었지만 주문 품목을 찾지 못했어요. 원문을 확인해 주세요.";
  return (
    <div className="mail-body">
      <p className="muted small">{notice}</p>
      {body ? <pre className="mail-body-text">{body}</pre> : <p className="muted">메일 본문이 비어 있어요.</p>}
    </div>
  );
}
