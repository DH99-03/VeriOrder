import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "회사 설정" };

export default async function Page() {
  await requireAccess("/settings");
  return <ComingSoon title="회사 설정" screen="S-07" piece="12 sjh/settings-queue" />;
}
