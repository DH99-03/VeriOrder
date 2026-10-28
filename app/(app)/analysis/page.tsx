import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "분석" };

export default async function Page() {
  await requireAccess("/analysis");
  return <ComingSoon title="분석" screen="S-09" piece="18 kdh/analysis-screen" />;
}
