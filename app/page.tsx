import { redirect } from "next/navigation";
import { landingFor } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { getRole } from "@/web/data/devSession";

export default async function Home() {
  const role = await getRole();
  redirect(role ? landingFor(role, await isMobileClient()) : "/login");
}
