import { ComingSoon } from "@/web/components/ComingSoon";
import { requireAccess } from "@/web/features/auth/guard";

export const metadata = { title: "주문" };

export default async function Page() {
  await requireAccess("/orders");
  return <ComingSoon title="주문 목록·상세" screen="S-10" piece="21 sjh/orders-screen" />;
}
