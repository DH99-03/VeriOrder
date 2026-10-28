import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "승인 대기함" };

export default async function Page() {
  await requireAccess("/approvals");
  return <ComingSoon title="승인 대기함" screen="S-05" piece="12 sjh/settings-queue" />;
}
