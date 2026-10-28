import { connection } from "next/server";
import { sortInbox, summarize } from "@/web/domain/inbox";
import { getInboxItems } from "@/web/data/mockInbox";
import { requireAccess } from "@/web/features/auth/guard";
import { InboxList } from "@/web/features/inbox/InboxList";
import { SummaryBar } from "@/web/features/inbox/SummaryBar";
import { UploadForm } from "@/web/features/inbox/UploadForm";

export const metadata = { title: "접수함" };

export default async function Page({ searchParams }: PageProps<"/inbox">) {
  await requireAccess("/inbox");
  await connection(); // 현재 시각(오늘 요약)은 요청 때마다 계산한다
  const { result } = await searchParams;
  const items = getInboxItems();
  return (
    <section>
      <h1>접수함</h1>
      <p className="muted">
        내 접수함입니다. 내가 올린 메일과 내가 연결한 Gmail로 온 메일만 보입니다. (시험 자료)
      </p>
      <SummaryBar summary={summarize(items, new Date())} />
      <UploadForm result={typeof result === "string" ? result : undefined} />
      <InboxList items={sortInbox(items)} />
    </section>
  );
}
