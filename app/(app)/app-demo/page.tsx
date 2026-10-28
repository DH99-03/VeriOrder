import { getCustomerInfo } from "@/web/data/mockCustomers";
import { getInboxItems } from "@/web/data/mockInbox";
import { getReview } from "@/web/data/mockReview";
import { requireAccess } from "@/web/features/auth/guard";
import { buildRows } from "@/web/features/inbox/rows";

export const metadata = { title: "앱 화면 시연" };

function Phone({ title, src }: { title: string; src: string }) {
  return (
    <figure className="phone-wrap">
      <div className="phone">
        <div className="phone-status" aria-hidden="true">
          <span>9:41</span>
        </div>
        <iframe src={src} title={title} loading="lazy" />
      </div>
      <figcaption className="muted small">{title}</figcaption>
    </figure>
  );
}

// 앱 화면 시연(일반 역할): 폰 폭(390px)에서 실제 화면이 어떻게 보이는지 폰 틀 3개에 보인다. 발표용이며 화면은 실제 앱 화면 그대로다(시험 자료).
export default async function Page() {
  await requireAccess("/app-demo");
  // 세 번째 폰: 단위 선택이 열린 행(단위만 빈 단순한 건 중 첫 건)
  const rows = buildRows(getInboxItems(), getReview, getCustomerInfo);
  const simple = rows.find((r) => r.expand?.simple && r.status === "requested");
  const openSrc = simple ? `/inbox?open=${encodeURIComponent(simple.id)}` : "/inbox";
  return (
    <section>
      <h1>앱 화면 시연</h1>
      <p className="muted">같은 웹을 폰 폭(390px)에서 열면 이렇게 앱처럼 보여요. 아래 화면은 실제로 동작해요. (시험 자료)</p>
      <div className="phone-demo">
        <Phone title="1 · 홈 (바로가기, 최근 접수)" src="/home" />
        <Phone title="2 · 접수함 목록" src="/inbox" />
        <Phone title="3 · 단위 선택이 열린 행" src={openSrc} />
      </div>
    </section>
  );
}
