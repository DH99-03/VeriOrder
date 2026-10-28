"use server";

import { redirect } from "next/navigation";
import { MAX_EML_BYTES, parseEmlHeaders } from "../../domain/inbox";
import { addUploadedMail } from "../../data/mockInbox";
import { requireAccess } from "../auth/guard";

// 밖에서 온 파일은 여기서 걸러 받는다(.eml, 크기, 보낸 사람·Message-ID). 결과는 주소로 알려 화면이 안내한다.
export async function uploadEml(formData: FormData) {
  await requireAccess("/inbox");
  const file = formData.get("eml");
  let result: "accepted" | "duplicate" | "invalid" = "invalid";
  if (file instanceof File && file.name.toLowerCase().endsWith(".eml") && file.size > 0 && file.size <= MAX_EML_BYTES) {
    const mail = parseEmlHeaders(await file.text());
    if (mail) result = addUploadedMail(mail);
  }
  redirect(`/inbox?result=${result}`);
}
