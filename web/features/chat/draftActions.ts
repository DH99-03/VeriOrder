"use server";

import { postJson } from "../../infra/serverApi";

export type SaveDraftResult = { ok: true } | { ok: false; message: string };

const FAILURE: Record<number, string> = {
  400: "초안의 제목이나 본문이 올바르지 않아 저장하지 못했어요. 비어 있지 않은지 확인해 주세요.",
  401: "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 저장해 주세요.",
  403: "메일 초안은 영업지원팀(일반) 계정만 저장할 수 있어요. 계정 역할을 확인해 주세요.",
  404: "접수 건을 찾을 수 없어요. 접수 건 화면에서 다시 요청해 주세요.",
};

// 챗봇 창에서 "저장"을 누르면 초안을 보낼 메일함에 '보내기 전'으로 올린다. 발송하지 않고, 보낼지는 보낼 메일함에서 정한다.
export async function saveDraft(requestId: string, subject: string, body: string): Promise<SaveDraftResult> {
  const { status } = await postJson("/api/outbound_save", { request_id: requestId, subject, body, created_by: "chatbot" });
  if (status === 200) return { ok: true };
  return { ok: false, message: FAILURE[status] ?? "저장하지 못했어요. 잠시 뒤 다시 시도해 주세요. 초안은 아직 보낼 메일함에 올라가지 않았어요." };
}
