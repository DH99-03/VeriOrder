import { cache } from "react";
import type { CompanySettings } from "../domain/settings";
import { settingsFromDb, settingsToDb, type DbSettingsRow, type SettingsView } from "../domain/settingsFromDb";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";
import { getSettings, saveSettings } from "./mockPanels";
import { getAuthUser } from "./session";

export type SettingsLoad = { settings: SettingsView | null; testData: boolean; error: string | null };

const COLUMNS = "tolerance_pct,baseline_days,market_adapter";
const LOAD_ERROR = "회사 설정을 불러오지 못했어요. 잠시 뒤 다시 열어 보세요. 계속되면 관리자에게 알려 주세요.";

// 회사 설정은 회사에 한 줄(id=1)이다. 로그인한 사용자 권한으로 읽고 쓰므로 누가 볼 수 있고 고칠 수 있는지는 DB의 행 단위 권한이 정한다.
// 가짜 자료는 접수함과 같은 조건(시험 자료 모드)에서만 쓴다.
export const loadSettings = cache(async (): Promise<SettingsLoad> => {
  if ((await inboxMode()) === "mock") return { settings: getSettings(), testData: true, error: null };
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("company_settings").select(COLUMNS).eq("id", 1).maybeSingle();
  if (error || !data) return { settings: null, testData: false, error: LOAD_ERROR };
  return { settings: settingsFromDb(data as DbSettingsRow), testData: false, error: null };
});

// 저장에 성공하면 true. 권한이 없으면 DB가 오류 없이 0줄을 고치므로 고친 줄 수로 성공을 판단한다.
export async function storeSettings(value: CompanySettings): Promise<boolean> {
  if ((await inboxMode()) === "mock") {
    saveSettings(value);
    return true;
  }
  const supabase = (await createSupabaseServer())!;
  const user = await getAuthUser();
  const { data, error } = await supabase
    .from("company_settings")
    .update({ ...settingsToDb(value), updated_by: user?.id ?? null, updated_at: new Date().toISOString() })
    .eq("id", 1)
    .select("id");
  return !error && (data ?? []).length === 1;
}
