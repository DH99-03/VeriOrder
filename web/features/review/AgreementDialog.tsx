"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { createPortal } from "react-dom";
import { AGREEMENT_KINDS, CURRENCIES, suggestKind, validateAgreement, type AgreementErrors, type AgreementInput } from "../../domain/agreement";
import { unitsOf } from "../../data/mockCatalog";
import { saveAgreementAction, type AgreementResult } from "./agreementActions";

type Props = {
  requestId: string;
  customer: string | null;
  products: string[];
  evidence: { source: string; location: string; quote: string };
  pickedLabel: string;
  unitsByProduct?: Record<string, string[]>; // 실제 DB의 품목별 단위 목록. 없으면(시험 자료) 가짜 목록
};

const today = () => new Date().toISOString().slice(0, 10);

// "합의로 저장": 담당자가 근거를 보고 확인한 값만 저장한다. 입력 → 확인 → 저장 순서이고, 저장한 값은 고치거나 지울 수 없다.
export function AgreementDialog({ requestId, customer, products, evidence, pickedLabel, unitsByProduct }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const router = useRouter();
  const [mounted, setMounted] = useState(false);
  const [pending, startTransition] = useTransition();
  const [step, setStep] = useState<"form" | "confirm" | "done">("form");
  const [errors, setErrors] = useState<AgreementErrors>({});
  const [result, setResult] = useState<AgreementResult | null>(null);
  const [input, setInput] = useState<AgreementInput>(() => blank(pickedLabel, evidence));

  const set = <K extends keyof AgreementInput>(key: K, value: AgreementInput[K]) => setInput((p) => ({ ...p, [key]: value }));
  const units = unitsByProduct?.[input.productName] ?? unitsOf(input.productName);
  const needsNumber = input.kind === "unit_price" || input.kind === "quantity";

  // 창은 승인 폼 밖(body)에 그린다. 폼 안에 두면 폼이 겹치고, 창 안에서 Enter를 눌러도 승인 폼이 제출될 수 있다.
  useEffect(() => {
    if (mounted && ref.current && !ref.current.open) ref.current.showModal();
  }, [mounted]);

  function open() {
    // 근거 카드에서 누른 값에 맞춰 종류만 제안하고(담당자가 바꿀 수 있다), 단위·값은 미리 채우지 않는다.
    setInput(blank(pickedLabel, evidence));
    setErrors({});
    setResult(null);
    setStep("form");
    if (ref.current) ref.current.showModal();
    else setMounted(true);
  }

  function review() {
    const found = validateAgreement(input);
    setErrors(found);
    if (Object.keys(found).length === 0) setStep("confirm");
  }

  function save() {
    startTransition(async () => {
      const outcome = await saveAgreementAction(requestId, input);
      setResult(outcome);
      if (outcome.ok) {
        setStep("done");
        router.refresh();
      } else if (outcome.errors) {
        setErrors(outcome.errors);
        setStep("form");
      }
    });
  }

  const err = (field: keyof AgreementErrors) => errors[field] && <span role="alert" className="field-error">{errors[field]}</span>;

  return (
    <>
      <button type="button" className="button-quiet" onClick={open} disabled={customer === null} title={customer === null ? "거래처를 먼저 확인해 주세요" : undefined}>
        합의로 저장
      </button>
      {mounted &&
        createPortal(
      <dialog ref={ref} className="dialog agreement-dialog" aria-labelledby={`agr-title-${requestId}`}>
        <strong id={`agr-title-${requestId}`}>합의로 저장</strong> <span className="chip chip-test">시험 자료 · 실제 서버에는 저장하지 않아요</span>
        <p className="muted small">주문서에 없는 협의(할인·특약 등)를 남길 때만 쓰는 선택 기능이에요. 승인한 주문의 단가·수량·납기는 챗봇이 자동으로 알아요.</p>
        <p className="muted small">
          {customer} · 근거: {evidence.source === "body" ? "메일 본문" : evidence.source} · {evidence.location} &ldquo;{evidence.quote}&rdquo;
        </p>

        {step === "form" && (
          <form onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); review(); }} noValidate>
            <div className="agreement-grid">
              <div className="field">
                <label htmlFor="agr-kind">합의 종류</label>
                <select id="agr-kind" value={input.kind} onChange={(e) => set("kind", e.target.value as AgreementInput["kind"])} aria-invalid={!!errors.kind}>
                  <option value="">종류를 고르세요</option>
                  {Object.entries(AGREEMENT_KINDS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
                {err("kind")}
              </div>
              <div className="field">
                <label htmlFor="agr-product">품목</label>
                <select id="agr-product" value={input.productName} onChange={(e) => setInput((p) => ({ ...p, productName: e.target.value, unit: "" }))}>
                  <option value="">품목과 관계없음</option>
                  {products.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
              {needsNumber && (
                <>
                  <div className="field">
                    <label htmlFor="agr-number">{input.kind === "unit_price" ? "합의 단가(숫자)" : "합의 수량(숫자)"}</label>
                    <input id="agr-number" inputMode="decimal" value={input.valueNumber} onChange={(e) => set("valueNumber", e.target.value)} aria-invalid={!!errors.valueNumber} />
                    {err("valueNumber")}
                  </div>
                  <div className="field">
                    <label htmlFor="agr-unit">단위 (목록에서 고르세요)</label>
                    <select id="agr-unit" value={input.unit} onChange={(e) => set("unit", e.target.value)} aria-invalid={!!errors.unit}>
                      <option value="">단위를 고르세요</option>
                      {units.map((u) => <option key={u} value={u}>{u}</option>)}
                    </select>
                    {err("unit")}
                  </div>
                </>
              )}
              {input.kind === "unit_price" && (
                <div className="field">
                  <label htmlFor="agr-currency">통화</label>
                  <select id="agr-currency" value={input.currency} onChange={(e) => set("currency", e.target.value)} aria-invalid={!!errors.currency}>
                    <option value="">통화를 고르세요</option>
                    {CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                  {err("currency")}
                </div>
              )}
              {input.kind === "delivery_date" && (
                <div className="field">
                  <label htmlFor="agr-date">납기 날짜</label>
                  <input id="agr-date" type="date" value={input.valueDate} onChange={(e) => set("valueDate", e.target.value)} aria-invalid={!!errors.valueDate} />
                  {err("valueDate")}
                </div>
              )}
              <div className="field">
                <label htmlFor="agr-from">합의 적용일</label>
                <input id="agr-from" type="date" value={input.effectiveFrom} onChange={(e) => set("effectiveFrom", e.target.value)} aria-invalid={!!errors.effectiveFrom} />
                {err("effectiveFrom")}
              </div>
            </div>
            <div className="field">
              <label htmlFor="agr-summary">한 줄 설명 (필수, 300자 이하)</label>
              <input id="agr-summary" value={input.summary} onChange={(e) => set("summary", e.target.value)} placeholder="예: 양파 단가 1,400원으로 인상" aria-invalid={!!errors.summary} />
              {err("summary")}
            </div>
            <p className="muted small">내가 접수한 건에서 저장한 합의만 보여요(접수함이 개별이라서, 팀 결정 대기).</p>
            <div className="actions">
              <button type="button" className="button-quiet" onClick={() => ref.current?.close()}>닫기</button>
              <button type="submit" className="button">확인하기</button>
            </div>
          </form>
        )}

        {step === "confirm" && (
          <div>
            <dl className="agreement-summary">
              <div><dt>종류</dt><dd>{input.kind && AGREEMENT_KINDS[input.kind]}</dd></div>
              <div><dt>품목</dt><dd>{input.productName || "품목과 관계없음"}</dd></div>
              {needsNumber && <div><dt>값</dt><dd>{input.valueNumber} {input.unit}{input.kind === "unit_price" ? ` · ${input.currency}` : ""}</dd></div>}
              {input.kind === "delivery_date" && <div><dt>납기</dt><dd>{input.valueDate}</dd></div>}
              <div><dt>적용일</dt><dd>{input.effectiveFrom}</dd></div>
              <div><dt>설명</dt><dd>{input.summary}</dd></div>
            </dl>
            <p role="alert" className="notice notice-error">저장한 값은 고치거나 지울 수 없어요. 바꾸려면 새로 저장하고, 이전 값은 &lsquo;대체됨&rsquo;으로 남아요.</p>
            {result && !result.ok && <p role="alert" className="notice notice-error">{result.text}</p>}
            <div className="actions">
              <button type="button" className="button-quiet" onClick={() => setStep("form")} disabled={pending}>다시 고치기</button>
              <button type="button" className="button" onClick={save} disabled={pending}>{pending ? "저장하는 중…" : "합의로 저장"}</button>
            </div>
          </div>
        )}

        {step === "done" && (
          <div>
            <p role="status" className="notice">{result?.text}</p>
            <div className="actions">
              <button type="button" className="button" onClick={() => ref.current?.close()}>닫기</button>
            </div>
          </div>
        )}
      </dialog>,
          document.body,
        )}
    </>
  );
}

function blank(pickedLabel: string, evidence: { source: string; location: string }): AgreementInput {
  return { kind: suggestKind(pickedLabel), productName: "", valueNumber: "", valueDate: "", unit: "", currency: "", summary: "", effectiveFrom: today(), evidence: { source: evidence.source, location: evidence.location } };
}
