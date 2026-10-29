"use server";

import { redirect } from "next/navigation";
import { needsAttention, sortInbox } from "../../domain/inbox";
import { applyEdits, approvalBlockers, editsFromForm, KNOWN_CUSTOMERS } from "../../domain/review";
import { buildRegisterBody, decideResultFor } from "../../domain/registerBody";
import { inboxMode, loadInbox } from "../../data/inboxSource";
import { addDraft, approveDraft } from "../../data/mockPanels";
import { approve, getReview, reject } from "../../data/mockReview";
import { loadCatalog, loadReview } from "../../data/reviewSource";
import { postJson } from "../../infra/serverApi";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : null;
};

const here = (id: string) => `/inbox/${encodeURIComponent(id)}`;

// 다음 "확인 필요" 건(접수함 정렬 순서)을 찾는다. 없으면 접수함으로 돌아간다.
async function nextNeedPath(currentId: string): Promise<string> {
  const { items } = await loadInbox();
  const next = sortInbox(items).find((i) => i.id !== currentId && needsAttention(i) && i.status === "requested");
  return next ? here(next.id) : "/inbox";
}

// 서버 함수가 거부한 결과를 확인 화면 안내 코드로. 없는 건·남의 건(404)은 있는지도 알리지 않고 접수함으로 보낸다.
function failure(id: string, result: string): never {
  redirect(result === "gone" ? "/inbox" : `${here(id)}?result=${result}`);
}

// 실제 DB: 신청 → 승인(서버 함수 request_decide) → 주문 등록(request_register, 처리 중 → 완료). 환산·검증은 서버가 다시 한다.
// 승인까지만 되고 등록이 실패한 건은 상태가 "승인"에 남으므로, 고친 뒤 다시 누르면 승인은 건너뛰고 등록만 다시 보낸다.
async function approveFromDb(id: string, formData: FormData): Promise<never> {
  const loaded = await loadReview(id);
  if (!loaded?.detail) redirect("/inbox");
  const { item, detail, customers, customerId } = loaded;
  if (item.status === "done" || item.status === "rejected") failure(id, "closed");

  const edits = editsFromForm((name) => text(formData, name), detail.lines.length);
  const customer = detail.customerName !== null ? customers.find((c) => c.id === customerId) : customers.find((c) => c.name === text(formData, "customer"));
  if (!customer || approvalBlockers(detail, edits, customer.name).length > 0) failure(id, "blocked");

  const catalog = await loadCatalog();
  if (!catalog) failure(id, "failed"); // 상품 목록을 못 읽은 것을 "품목을 못 찾았어요"로 오해하게 하지 않는다
  const built = buildRegisterBody(
    {
      requestId: id,
      customerId: customer.id,
      currency: customer.currency,
      header: { poNumber: detail.header.poNumber.value, shipTo: detail.header.shipTo.value, desiredDate: detail.header.desiredDate.value },
      lines: applyEdits(detail, edits),
    },
    catalog,
  );
  if (!built.ok) failure(id, "invalid-lines");

  if (item.status === "requested") {
    const decided = await postJson("/api/request_decide", { request_id: id, action: "approve" });
    const result = decideResultFor(decided.status, "approved");
    if (result !== "approved") failure(id, result);
  }
  const registered = await postJson("/api/request_register", built.body);
  const result = decideResultFor(registered.status, "approved");
  // 승인은 이미 됐으므로 등록 단계의 404를 접수함으로 조용히 보내지 않고 이 화면에서 이유를 보인다.
  if (result !== "approved") failure(id, result === "gone" ? "failed" : result);
  const orderNo = (registered.body as { order?: { order_number?: unknown } } | null)?.order?.order_number;
  const query = new URLSearchParams({ result: "approved", order: typeof orderNo === "string" ? orderNo : "" });
  redirect(`${await nextNeedPath(id)}?${query}`);
}

async function rejectFromDb(id: string, reason: string): Promise<never> {
  if (!reason) redirect(`${here(id)}?result=reason`);
  const decided = await postJson("/api/request_decide", { request_id: id, action: "reject", reason });
  const result = decideResultFor(decided.status, "rejected");
  if (result !== "rejected") failure(id, result);
  redirect(`${await nextNeedPath(id)}?result=rejected`);
}

// 승인은 서버가 필수 값을 다시 확인한다. 화면에서 막는 것만으로는 부족하다(FR-024).
export async function approveRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  if ((await inboxMode()) === "db") return approveFromDb(id, formData);
  const detail = getReview(id);
  if (!detail) redirect("/inbox");
  const edits = editsFromForm((name) => text(formData, name), detail.lines.length);
  const chosen = text(formData, "customer");
  const customer = detail.customerName ?? ((KNOWN_CUSTOMERS as readonly string[]).includes(chosen ?? "") ? chosen : null);
  if (approvalBlockers(detail, edits, customer).length > 0) redirect(`${here(id)}?result=blocked`);
  const { result, orderNo } = approve(id, applyEdits(detail, edits), customer ?? undefined);
  if (result !== "approved") redirect(`${here(id)}?result=${result}`);
  // 승인하면 다음 확인 필요 건으로 자동 이동하고, 도착한 화면에서 완료 토스트를 보인다.
  const query = new URLSearchParams({ result: "approved", order: orderNo ?? "" });
  redirect(`${await nextNeedPath(id)}?${query}`);
}

// 반려는 사유가 있어야만 된다(FR-012).
export async function rejectRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const reason = (text(formData, "reason") ?? "").trim();
  if ((await inboxMode()) === "db") return rejectFromDb(id, reason);
  const result = reason ? reject(id, reason) : "reason";
  redirect(result === "rejected" ? `${await nextNeedPath(id)}?result=rejected` : `${here(id)}?result=${result}`);
}

// 질문 메일 초안은 승인 대기함에 올라간다. "발송 승인"을 누르면 그 자리에서 승인하고, "나중에 승인"이면 대기함에 남는다(B-18).
export async function submitQuestionMail(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  // shortcut: 승인 대기함(발송 메일)은 아직 가짜 저장소라 실제 접수 건에는 쓰지 않는다. 승인 대기함을 DB로 바꿀 때 연결한다.
  if ((await inboxMode()) === "db") redirect(`${here(id)}?result=mail-unavailable`);
  const intent = text(formData, "intent");
  const subject = (text(formData, "subject") ?? "").trim();
  const body = (text(formData, "body") ?? "").trim();
  if (!getReview(id) || !subject || !body) redirect(`${here(id)}?result=draft-invalid`);
  const draftId = addDraft(id, subject, body);
  if (intent === "approve") approveDraft(draftId);
  redirect(`${here(id)}?result=${intent === "approve" ? "mail-sent" : "mail-saved"}`);
}
