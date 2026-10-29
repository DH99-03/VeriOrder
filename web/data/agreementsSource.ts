import type { SavedAgreement } from "../domain/agreement";
import { toSavedAgreements, type DbAgreementRow } from "../domain/agreementsFromDb";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";
import { getAgreements } from "./mockAgreements";

export type AgreementsLoad = { agreements: SavedAgreement[]; testData: boolean; error: string | null };

const SELECT = "id,kind,value_number,value_date,unit,currency,summary,effective_from,state,request_id,evidence,created_at,customers(name),products(name)";
const LOAD_ERROR = "저장한 합의를 읽지 못했어요. 새로고침해도 같으면 관리자에게 알려 주세요.";

// 이 접수 건에서 저장한 합의. 로그인한 사용자의 권한(RLS)으로 읽어 본인이 기록한 것만 돌아온다(코드에서 따로 거르지 않는다).
// 시험 자료는 DB를 쓸 수 없을 때만 쓴다(inboxSource의 inboxMode와 같은 기준).
export async function loadAgreements(requestId: string): Promise<AgreementsLoad> {
  if ((await inboxMode()) === "mock") return { agreements: getAgreements(requestId), testData: true, error: null };
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("agreements").select(SELECT).eq("request_id", requestId).order("created_at", { ascending: true });
  if (error) return { agreements: [], testData: false, error: LOAD_ERROR };
  return { agreements: toSavedAgreements((data ?? []) as unknown as DbAgreementRow[]), testData: false, error: null };
}
