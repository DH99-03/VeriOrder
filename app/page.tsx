import { redirect } from "next/navigation";
import { firstScreen } from "@/web/domain/access";
import { getRole } from "@/web/data/devSession";

export default async function Home() {
  const role = await getRole();
  redirect(role ? firstScreen(role) : "/login");
}
