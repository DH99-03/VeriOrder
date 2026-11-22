"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { MAX_EML_BYTES, parseEmlHeaders } from "../../domain/inbox";
import { sampleLimitReached, sampleOrderMail } from "../../domain/sampleOrderMail";
import { uploadResultFor, type UploadResult } from "../../domain/uploadResult";
import { addUploadedMail } from "../../data/mockInbox";
import { inboxMode } from "../../data/inboxSource";
import { recentSampleTimes } from "../../data/sampleQuota";
import { ACCESS_TOKEN_COOKIE } from "../../infra/accessTokenCookie";
import { apiUrl } from "../../infra/apiOrigin";
import { requireAccess } from "../auth/guard";

// 실제 DB를 쓸 때: 로그인 쿠키의 토큰을 머리글에 실어 서버 함수에 원문을 그대로 보낸다. 접수·추출·판정은 서버가 하고 소유자는 올린 사람이 된다.
async function uploadToServer(raw: ArrayBuffer): Promise<UploadResult> {
  const token = (await cookies()).get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) return "login";
  try {
    const response = await fetch(await apiUrl("/api/mail_upload"), {
      method: "POST",
      headers: { "Content-Type": "message/rfc822", Authorization: `Bearer ${token}` },
      body: raw,
      cache: "no-store",
      signal: AbortSignal.timeout(60_000), // 추출 모델 호출이 끼어 있어 오래 걸릴 수 있다
    });
    return uploadResultFor(response.status, await response.json().catch(() => null));
  } catch {
    return "failed";
  }
}

// 밖에서 온 파일은 여기서 걸러 받는다(.eml, 크기, 보낸 사람·Message-ID). 결과는 주소로 알려 화면이 안내한다.
export async function uploadEml(formData: FormData) {
  await requireAccess("/inbox");
  const file = formData.get("eml");
  let result: UploadResult = "invalid";
  if (file instanceof File && file.name.toLowerCase().endsWith(".eml") && file.size > 0 && file.size <= MAX_EML_BYTES) {
    if ((await inboxMode()) === "db") {
      result = await uploadToServer(await file.arrayBuffer());
    } else {
      const mail = parseEmlHeaders(await file.text());
      if (mail) result = addUploadedMail(mail);
    }
  }
  redirect(`/inbox?result=${result}`);
}

// "샘플 주문 메일로 체험": 가상 주문 메일 한 통을 만들어 파일 업로드와 같은 길로 접수한다(심사·시연용, 파일을 내려받지 않아도 된다).
export async function uploadSampleEml() {
  await requireAccess("/inbox");
  const now = new Date();
  const text = sampleOrderMail(crypto.randomUUID(), now);
  let result: UploadResult = "invalid";
  if ((await inboxMode()) === "db") {
    const recent = await recentSampleTimes(now);
    if (recent === null) result = "failed";
    else if (sampleLimitReached(recent, now)) result = "limited";
    else result = await uploadToServer(new TextEncoder().encode(text).buffer as ArrayBuffer);
  } else {
    const mail = parseEmlHeaders(text);
    if (mail) result = addUploadedMail(mail);
  }
  redirect(`/inbox?result=${result}`);
}
