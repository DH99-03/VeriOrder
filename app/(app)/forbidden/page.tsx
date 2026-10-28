import Link from "next/link";
import { redirect } from "next/navigation";
import { firstScreen } from "@/web/domain/access";
import { getRole } from "@/web/data/devSession";

export const metadata = { title: "권한 없음" };

export default async function Page() {
  const role = await getRole();
  if (!role) redirect("/login");
  return (
    <section>
      <h1>이 화면을 볼 권한이 없습니다</h1>
      <p className="muted">현재 역할로는 열 수 없는 주소입니다. 내용은 보내지 않았습니다.</p>
      <p>
        <Link href={firstScreen(role)}>내 첫 화면으로 가기</Link>
      </p>
    </section>
  );
}
