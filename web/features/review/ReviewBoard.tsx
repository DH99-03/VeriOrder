"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { DelayedForm } from "../../components/DelayedForm";
import {
  approvalBlockers,
  evidenceKey,
  issuesOf,
  KNOWN_CUSTOMERS,
  remainingIssues,
  riskMessage,
  type Edits,
  type Evidence,
  type EvidenceKind,
  type ReviewDetail,
} from "../../domain/review";
import { desiredDateNote } from "../../domain/registerBody";
import { approveRequest, rejectRequest } from "./actions";
import { AgreementDialog } from "./AgreementDialog";
import { Compare } from "./Compare";
import { QuestionMail } from "./QuestionMail";
import { ValuesTable } from "./ValuesTable";
import "./review.css";

const KIND_LABEL: Record<EvidenceKind, string> = { header: "메일 머리글", body: "메일 본문", xlsx: "엑셀", pdf: "PDF" };

type Props = { detail: ReviewDetail; canDecide: boolean; retry?: boolean; previousText: string; progress: { index: number; total: number } | null; customers?: readonly string[]; unitsByProduct?: Record<string, string[]> };
type Picked = { evidence: Evidence | null; label: string };

const isTyping = (el: EventTarget | null) => el instanceof HTMLElement && ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);

export function ReviewBoard({ detail, canDecide, retry = false, previousText, progress, customers = KNOWN_CUSTOMERS, unitsByProduct }: Props) {
  const [edits, setEdits] = useState<Edits>({});
  const [customer, setCustomer] = useState("");
  const [picked, setPicked] = useState<Picked | null>(null);
  const [tab, setTab] = useState<"check" | "compare">("check");
  const rejectRef = useRef<HTMLDetailsElement>(null);

  const chosen = detail.customerName ?? (customer || null);
  const blockers = approvalBlockers(detail, edits, chosen);
  // 빈 값·불확실 값에 거래처 미확정도 더한다. 아래 "승인 전에 확인할 곳"과 숫자가 같아야 한다.
  const remaining = remainingIssues(detail, edits) + (chosen ? 0 : 1);
  const isRevision = detail.verdict.kind === "revision";
  const activeKey = picked?.evidence ? evidenceKey(picked.evidence) : null;
  const quote = picked?.evidence ? detail.chunks.find((c) => evidenceKey(c) === activeKey) : undefined;

  useEffect(() => {
    if (!canDecide) return;
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return; // 창이 열려 있으면 승인·반려 단축키를 쓰지 않는다
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        document.getElementById("approve-button")?.click();
        return;
      }
      if (isTyping(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "a") document.getElementById("approve-button")?.click();
      if (e.key === "r" && rejectRef.current) {
        e.preventDefault();
        rejectRef.current.open = true;
        rejectRef.current.querySelector("textarea")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canDecide]);

  const showSource = () => activeKey && document.getElementById(`chunk-${activeKey}`)?.scrollIntoView({ block: "nearest" });

  return (
    <div>
      <div className="review-top">
        <Link href="/inbox" className="button-quiet">목록으로</Link>
        {progress && <span className="muted" aria-label={`확인 필요 ${progress.total}건 중 ${progress.index}번째`}>확인 필요 {progress.index}/{progress.total}</span>}
      </div>

      {detail.customerName === null && (
        <div className="banner" role="alert">
          ⚠ 등록되지 않은 발신 주소예요. 거래처를 선택해야 승인할 수 있어요{detail.senderAddress ? ` · 발신: ${detail.senderAddress}` : ""}
        </div>
      )}

      {isRevision && (
        <div className="tabs" role="tablist" aria-label="확인 화면 탭">
          <button type="button" role="tab" aria-selected={tab === "check"} onClick={() => setTab("check")}>확인</button>
          <button type="button" role="tab" aria-selected={tab === "compare"} onClick={() => setTab("compare")}>비교</button>
        </div>
      )}

      <div hidden={tab !== "check"}>
        <DelayedForm
          id="approve-form"
          action={approveRequest}
          risk={riskMessage(detail)}
          validate={() => (blockers.length > 0 ? `승인할 수 없어요. ${blockers.join(" · ")}` : null)}
        >
          <input type="hidden" name="id" value={detail.itemId} />
          {detail.customerName === null && canDecide && (
            <div className="field">
              <label htmlFor="customer">거래처 선택</label>
              <select id="customer" name="customer" value={customer} onChange={(e) => setCustomer(e.target.value)} aria-invalid={!customer}>
                <option value="">거래처를 선택하세요 (자동으로 정하지 않아요)</option>
                {customers.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
          )}
          <div className="review-grid">
            <section aria-labelledby="source-title">
              <h2 id="source-title">원문</h2>
              <div className="tabs" role="tablist" aria-label="원문 탭">
                <button type="button" role="tab" aria-selected="true">메일 본문</button>
              </div>
              <ol className="chunks">
                {detail.chunks.map((chunk) => (
                  <li key={evidenceKey(chunk)} id={`chunk-${evidenceKey(chunk)}`} className={activeKey === evidenceKey(chunk) ? "chunk chunk-active" : "chunk"}>
                    <span className="chunk-label">
                      {KIND_LABEL[chunk.kind]} · {chunk.location}
                      {activeKey === evidenceKey(chunk) && " (선택한 근거)"}
                    </span>
                    {chunk.text}
                  </li>
                ))}
              </ol>
              <p className="muted small">원문은 읽어 낸 글자로 보여요.</p>
            </section>

            <section aria-labelledby="values-title">
              <h2 id="values-title">
                추출값 {remaining > 0 ? <span className="pill pill-alert">누락·불확실 {remaining}곳</span> : <span className="pill">누락·불확실 없음</span>}
              </h2>
              {canDecide && desiredDateNote(detail.header.desiredDate.value) && <p className="muted small" role="status">{desiredDateNote(detail.header.desiredDate.value)}</p>}
              <p className="muted">거래처: {chosen ?? "식별하지 못함"}{canDecide && " · 값을 누르면 근거가 아래에 펼쳐져요"}</p>
              <ValuesTable detail={detail} edits={edits} canDecide={canDecide} onEdit={(k, v) => setEdits((p) => ({ ...p, [k]: v }))} onPick={(evidence, label) => setPicked({ evidence, label })} />
              {picked && (
                <div className="evidence-card" aria-live="polite">
                  <strong>{picked.label}의 근거</strong>
                  {picked.evidence && quote ? (
                    <>
                      <p>
                        {KIND_LABEL[picked.evidence.kind]} · {picked.evidence.location} · &ldquo;{quote.text}&rdquo;
                      </p>
                      <div className="actions" style={{ justifyContent: "flex-start" }}>
                        <button type="button" className="button-quiet" onClick={showSource}>원문에서 보기</button>
                        <AgreementDialog
                          requestId={detail.itemId}
                          customer={chosen}
                          products={[...new Set(detail.lines.map((l) => l.productName.value).filter((v): v is string => !!v))]}
                          evidence={{ source: picked.evidence.kind, location: picked.evidence.location, quote: quote.text }}
                          pickedLabel={picked.label}
                          unitsByProduct={unitsByProduct}
                        />
                      </div>
                    </>
                  ) : (
                    <p>원문에서 찾지 못한 값이에요(근거 없음). 직접 입력하면 처리 기록에 남아요.</p>
                  )}
                </div>
              )}
              {detail.lines.map((line, i) => (
                <p key={i} className={`check check-${line.check.level}`}>
                  <strong>{i + 1}번째 줄 검증</strong> · {line.check.message}
                </p>
              ))}
              <p className="muted">이 데이터로는 알 수 없는 것: {detail.unknowns.join(", ")}</p>
            </section>
          </div>
        </DelayedForm>
      </div>

      <div hidden={tab !== "compare"}>
        <Compare detail={detail} previousText={previousText} />
      </div>

      {canDecide ? (
        <div className="bottom-bar">
          <span className="muted grow" role="status">{blockers.length > 0 ? `${retry ? "등록 전" : "승인 전"}에 확인할 곳 ${blockers.length}곳` : retry ? "다시 등록할 수 있어요" : "승인할 수 있어요"}</span>
          {!retry && <QuestionMail id={detail.itemId} customer={chosen ?? "거래처"} missing={issuesOf(detail).map((i) => i.label)} />}
          {!retry && (
          <details ref={rejectRef} className="more-menu">
            <summary className="button-quiet" aria-label="더보기 (반려)">⋯</summary>
            <form action={rejectRequest} className="more-panel">
              <input type="hidden" name="id" value={detail.itemId} />
              <div className="field">
                <label htmlFor="reason">반려 사유 (필수)</label>
                <textarea id="reason" name="reason" rows={2} required />
              </div>
              <button type="submit" className="button-quiet">반려 <kbd>R</kbd></button>
            </form>
          </details>
          )}
          <button id="approve-button" type="submit" form="approve-form" className="button">
            {retry ? "등록 다시 시도" : "승인 후 다음"} <kbd>Ctrl+Enter</kbd>
          </button>
        </div>
      ) : (
        <p className="muted">반려·완료된 건은 열람만 할 수 있어요. 고칠 내용은 새로 신청하세요.</p>
      )}
    </div>
  );
}
