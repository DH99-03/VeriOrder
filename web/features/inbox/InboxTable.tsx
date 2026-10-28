"use client";

import Link from "next/link";
import { useState } from "react";
import { DelayedForm } from "../../components/DelayedForm";
import type { SortDir, SortKey } from "../../domain/inbox";
import { AI_STAGE_LABEL, REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { approveRequest } from "../review/actions";
import type { ExpandView, RowView } from "./rows";
import "./inbox.css";

const UNITS = ["kg", "개", "박스"];

// 단순한 건(단위만 빈 건)은 펼친 자리에서 승인까지 끝낸다. 추천 단위는 미리 선택하지 않고 제안으로만 보인다.
function SimpleApprove({ id, expand }: { id: string; expand: ExpandView }) {
  const [unit, setUnit] = useState("");
  const only = expand.lines[0];
  return (
    <DelayedForm action={approveRequest} validate={() => (unit ? null : "단위가 빠졌어요. 단위를 골라 주세요.")}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="l0_productName" value={only.productName} />
      <input type="hidden" name="l0_quantity" value={only.quantity} />
      <input type="hidden" name="l0_unit" value={unit} />
      <input type="hidden" name="l0_unitPrice" value={only.unitPrice} />
      <div className="chips" role="group" aria-label="단위 선택">
        {UNITS.map((u) => (
          <button key={u} type="button" className="chip-button" aria-pressed={unit === u} onClick={() => setUnit(u)}>
            {u}
          </button>
        ))}
        {expand.unitSuggestion && (
          <button type="button" className="chip-button chip-suggest" onClick={() => setUnit(expand.unitSuggestion!.unit)}>
            추천: {expand.unitSuggestion.unit}
          </button>
        )}
      </div>
      <div className="actions" style={{ justifyContent: "flex-start" }}>
        <button type="submit" className="button">
          승인 후 다음 <kbd>Ctrl+Enter</kbd>
        </button>
        <Link href={`/inbox/${encodeURIComponent(id)}`} className="button-quiet">
          원문 대조 화면 열기
        </Link>
      </div>
    </DelayedForm>
  );
}

function Panel({ row }: { row: RowView }) {
  const e = row.expand;
  if (!e) {
    return (
      <div className="expand-panel">
        <p className="muted">이 건은 원문 대조 자료가 아직 없어요. 메일에서 값을 읽으면 여기에 원문이 보여요.</p>
      </div>
    );
  }
  return (
    <div className="expand-panel">
      <div className="box-text">
        <span className="muted">원문 전체</span>
        <p>{e.body}</p>
      </div>
      <p>
        <strong>판단 근거</strong> · {e.why}
      </p>
      <p className="muted">이 데이터로는 알 수 없는 것: {e.unknown}</p>
      {e.simple ? (
        <SimpleApprove id={row.id} expand={e} />
      ) : (
        <Link href={`/inbox/${encodeURIComponent(row.id)}`} className="button">
          자세히 보기
        </Link>
      )}
    </div>
  );
}

export type TableSort = { key: SortKey | null; dir: SortDir; base: string };

// 정렬 가능한 열 제목: 누르면 오름차순 → 내림차순 → 기본 순서로 돈다(링크라서 키보드로도 된다).
function SortHead({ label, k, sort }: { label: string; k: SortKey; sort: TableSort }) {
  const active = sort.key === k;
  const next = !active ? "asc" : sort.dir === "asc" ? "desc" : null;
  const params = new URLSearchParams(sort.base);
  if (next) {
    params.set("s", k);
    params.set("d", next);
  }
  const arrow = !active ? "↕" : sort.dir === "asc" ? "↑" : "↓";
  return (
    <th aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}>
      <Link href={`/inbox${params.size ? `?${params}` : ""}`} className="sort-link">
        {label} <span aria-hidden="true">{arrow}</span>
      </Link>
    </th>
  );
}

export function InboxTable({ rows, sort }: { rows: RowView[]; sort: TableSort }) {
  const [openId, setOpenId] = useState<string | null>(null);
  const toggle = (id: string) => setOpenId((cur) => (cur === id ? null : id));
  return (
    <table className="table table-list">
      <thead>
        <tr>
          <SortHead label="거래처" k="customer" sort={sort} />
          <th>메일 제목</th>
          <th>출처</th>
          <th>품목</th>
          <th>수량</th>
          <th>단위</th>
          <th>요청 상태</th>
          <th>AI 단계</th>
          <SortHead label="받은 시각" k="time" sort={sort} />
        </tr>
      </thead>
      <tbody>
        {rows.flatMap((row) => {
          const open = openId === row.id;
          const cls = row.need ? "row-need" : row.status === "done" ? "row-done" : undefined;
          return [
            <tr
              key={row.id}
              data-row
              tabIndex={0}
              className={cls}
              aria-expanded={open}
              onClick={(e) => !(e.target as HTMLElement).closest("a,button") && toggle(row.id)}
              onKeyDown={(e) => e.target === e.currentTarget && e.key === "Enter" && toggle(row.id)}
            >
              <td data-label="거래처">{row.customer ?? "거래처 미식별"}</td>
              <td data-label="메일 제목">
                <span className="clamp">{row.subject}</span>
                {row.judgement && (
                  <span className="tag">
                    {row.judgement.low ? "판정 확신 낮음" : row.judgement.label} · {row.judgement.basis}
                  </span>
                )}
              </td>
              <td data-label="출처">
                {row.source}
                <span className="muted small"> · {row.format}</span>
              </td>
              <td data-label="품목">{row.product || <span className="muted">추출 전</span>}</td>
              <td data-label="수량">{row.quantity}</td>
              <td data-label="단위">{row.unit ? row.unit : row.product ? <span className="empty-cell">비어 있음</span> : null}</td>
              <td data-label="요청 상태">
                <span className={`status-bar status-${row.status}`}>
                  {row.icon && <span aria-hidden="true">{row.icon} </span>}
                  {REQUEST_STATUS_LABEL[row.status]}
                </span>
              </td>
              <td data-label="AI 단계">
                <span className={`ai-pill ai-pill-${row.stage}`}>{row.need && row.reason ? `⚠ ${row.reason}` : AI_STAGE_LABEL[row.stage]}</span>
              </td>
              <td data-label="받은 시각" className="nowrap">{row.time}</td>
            </tr>,
            open && (
              <tr key={`${row.id}-open`} className="expand-row">
                <td colSpan={9}>
                  <Panel row={row} />
                </td>
              </tr>
            ),
          ];
        })}
      </tbody>
    </table>
  );
}
