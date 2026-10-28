"use client";

import { useState } from "react";
import {
  approvalBlockers,
  editKey,
  evidenceKey,
  FIELD_LABEL,
  issuesOf,
  LINE_FIELDS,
  type Edits,
  type Evidence,
  type EvidenceKind,
  type ReviewDetail,
} from "../../domain/review";

const KIND_LABEL: Record<EvidenceKind, string> = { header: "메일 머리글", body: "본문", xlsx: "엑셀", pdf: "PDF" };
const CHECK_LABEL = { ok: "정상", warn: "경고", unknown: "확인 못 함" } as const;

type Props = { detail: ReviewDetail; canDecide: boolean; approveAction: (formData: FormData) => Promise<void> };

export function ReviewBoard({ detail, canDecide, approveAction }: Props) {
  const [edits, setEdits] = useState<Edits>({});
  const [active, setActive] = useState<Evidence | null>(null);
  const issues = issuesOf(detail);
  const blockers = approvalBlockers(detail, edits);

  const show = (evidence: Evidence) => {
    setActive(evidence);
    document.getElementById(`chunk-${evidenceKey(evidence)}`)?.scrollIntoView({ block: "nearest" });
  };

  return (
    <form action={approveAction}>
      <input type="hidden" name="id" value={detail.itemId} />
      <section aria-labelledby="issues-title" className={issues.length > 0 ? "issues" : "issues issues-clear"}>
        <h2 id="issues-title">확인 필요 {issues.length}곳</h2>
        {issues.length === 0 ? (
          <p>비어 있거나 불확실한 값이 없습니다. 그래도 원문과 비교해 확인하세요.</p>
        ) : (
          <ul>
            {issues.map((issue) => (
              <li key={issue.label}>
                <strong>{issue.label}</strong> — {issue.reason}
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="review-grid">
        <section aria-labelledby="source-title">
          <h2 id="source-title">원문</h2>
          <ol className="chunks">
            {detail.chunks.map((chunk) => (
              <li
                key={evidenceKey(chunk)}
                id={`chunk-${evidenceKey(chunk)}`}
                className={active && evidenceKey(active) === evidenceKey(chunk) ? "chunk chunk-active" : "chunk"}
              >
                <span className="chunk-label">
                  {KIND_LABEL[chunk.kind]} · {chunk.location}
                  {active && evidenceKey(active) === evidenceKey(chunk) && " (선택한 근거)"}
                </span>
                {chunk.text}
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="values-title">
          <h2 id="values-title">추출값 {canDecide && <span className="muted">(값을 고칠 수 있습니다)</span>}</h2>
          <p className="muted">
            거래처: {detail.customerName ?? "식별하지 못함 (담당자가 골라야 합니다)"}
          </p>
          {detail.lines.map((line, i) => (
            <fieldset key={i} className="line">
              <legend>{i + 1}번째 줄</legend>
              {LINE_FIELDS.map((field) => {
                const key = editKey(i, field);
                const current = (edits[key] ?? line[field].value ?? "").trim();
                const missing = current === "" && field !== "unitPrice";
                return (
                  <div key={field} className="line-field">
                    <label htmlFor={`l${i}_${field}`}>{FIELD_LABEL[field]}</label>
                    <input
                      id={`l${i}_${field}`}
                      name={`l${i}_${field}`}
                      defaultValue={line[field].value ?? ""}
                      placeholder={missing ? "확인 필요" : "원문에 없음"}
                      aria-invalid={missing}
                      readOnly={!canDecide}
                      onChange={(e) => setEdits((prev) => ({ ...prev, [key]: e.target.value }))}
                    />
                    {line[field].evidence ? (
                      <button
                        type="button"
                        className="button-quiet evidence-button"
                        aria-pressed={active !== null && evidenceKey(active) === evidenceKey(line[field].evidence!)}
                        onClick={() => show(line[field].evidence!)}
                      >
                        근거 보기
                      </button>
                    ) : (
                      <span className="muted">근거 없음</span>
                    )}
                  </div>
                );
              })}
              <p className={`check check-${line.check.level}`}>
                <strong>검증 {CHECK_LABEL[line.check.level]}</strong> · {line.check.message}
              </p>
            </fieldset>
          ))}
          <p className="muted">이 데이터로는 알 수 없는 것: {detail.unknowns.join(", ")}</p>
        </section>
      </div>

      {canDecide && (
        <div className="decision">
          {blockers.length > 0 && (
            <ul id="blockers" role="status" className="blockers">
              {blockers.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          )}
          <button type="submit" className="button" disabled={blockers.length > 0} aria-describedby="blockers">
            등록 승인
          </button>
        </div>
      )}
    </form>
  );
}
