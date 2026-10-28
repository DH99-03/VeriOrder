import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "관리자" };

export default async function Page() {
  await requireAccess("/admin");
  return <ComingSoon title="관리자" screen="S-08" piece="12 sjh/settings-queue" />;
}
