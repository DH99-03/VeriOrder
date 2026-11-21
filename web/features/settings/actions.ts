"use server";

import { redirect } from "next/navigation";
import { storeSettings } from "../../data/settingsSource";
import { validateSettings } from "../../domain/settings";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : null;
};

// 일반(영업지원팀)만 회사 설정을 입력한다. 값은 서버가 다시 검증한다(밖에서 온 값).
export async function saveCompanySettings(formData: FormData) {
  await requireAccess("/settings");
  const result = validateSettings({
    tolerancePct: text(formData, "tolerancePct"),
    baselineDays: text(formData, "baselineDays"),
    marketAdapter: text(formData, "marketAdapter"),
  });
  if (!result.ok) {
    const query = new URLSearchParams({ result: "invalid" });
    result.errors.forEach((e) => query.append("e", e));
    redirect(`/settings?${query}`);
  }
  const saved = await storeSettings(result.value);
  redirect(`/settings?result=${saved ? "saved" : "failed"}`);
}
