"use server";

import { redirect } from "next/navigation";
import { inboxMode } from "../../data/inboxSource";
import { startOutcomeFor } from "../../domain/mailConnect";
import { createSupabaseServer } from "../../infra/supabase";
import { postJson } from "../../infra/serverApi";
import { requireAccess } from "../auth/guard";

const HERE = "/settings/mail";

// "Gmail 연결": 서버 함수가 구글 동의 화면 주소를 주면 그 주소로 이동한다. 돌아오는 길은 구글이 서버 함수(/api/gmail_connect_callback)를 부르고,
// 서버가 연결을 저장한 뒤 이 화면의 ?gmail= 값으로 되돌려 보낸다. 토큰은 브라우저 코드로 내려가지 않는다(쿠키를 서버 동작이 읽는다).
export async function startGmailConnect() {
  await requireAccess("/settings");
  if ((await inboxMode()) !== "db") redirect(`${HERE}?gmail=mock`);
  const { status, body } = await postJson("/api/gmail_connect_start", undefined);
  const outcome = startOutcomeFor(status, body);
  if (outcome.kind === "go") redirect(outcome.url);
  redirect(`${HERE}?gmail=${outcome.code}`);
}

// 연결 해제: 내 연결 줄을 지운다(행 단위 권한이 본인 것만 허용). 열쇠 줄은 함께 사라진다. 이미 접수한 메일은 그대로 남는다.
export async function disconnectGmail(formData: FormData) {
  await requireAccess("/settings");
  const id = formData.get("id");
  if ((await inboxMode()) !== "db" || typeof id !== "string") redirect(`${HERE}?gmail=disconnect-failed`);
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("mail_connections").delete().eq("id", id).select("id");
  redirect(`${HERE}?gmail=${!error && (data?.length ?? 0) > 0 ? "disconnected" : "disconnect-failed"}`);
}
