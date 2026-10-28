import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "접수함" };

export default async function Page() {
  await requireAccess("/inbox");
  return <ComingSoon title="접수함" screen="S-02" piece="6 sjh/inbox-upload" />;
}
