"use client";

import {
  editKey,
  FIELD_LABEL,
  LINE_FIELDS,
  type Edits,
  type Evidence,
  type LineField,
  type ReviewDetail,
} from "../../domain/review";

const UNITS = ["kg", "개", "박스"];

type Props = {
  detail: ReviewDetail;
  edits: Edits;
  canDecide: boolean;
  onEdit: (key: string, value: string) => void;
  onPick: (evidence: Evidence | null, label: string) => void;
};

// 값을 누르면(칸에 포커스) 그 값의 근거 카드가 표 아래에 펼쳐진다. 문제 칸은 빨강 점선이고, 추천 단위는 미리 선택하지 않고 제안으로만 보인다.
export function ValuesTable({ detail, edits, canDecide, onEdit, onPick }: Props) {
  const current = (i: number, field: LineField) => (edits[editKey(i, field)] ?? detail.lines[i][field].value ?? "").trim();
  return (
    <table className="table values">
      <thead>
        <tr>
          {LINE_FIELDS.map((f) => (
            <th key={f}>{f === "productName" ? "품목" : FIELD_LABEL[f]}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {detail.lines.map((line, i) => (
          <tr key={i}>
            {LINE_FIELDS.map((field) => {
              const value = current(i, field);
              const problem = value === "" && field !== "unitPrice";
              const label = `${i + 1}번째 줄 ${FIELD_LABEL[field]}`;
              return (
                <td key={field} data-label={FIELD_LABEL[field]}>
                  <input
                    id={`l${i}_${field}`}
                    name={`l${i}_${field}`}
                    aria-label={label}
                    className={problem ? "cell cell-problem" : "cell"}
                    defaultValue={line[field].value ?? ""}
                    placeholder={problem ? "비어 있음" : "원문에 없음"}
                    aria-invalid={problem}
                    readOnly={!canDecide}
                    onFocus={() => onPick(line[field].evidence, `${label} ${value || "(비어 있음)"}`)}
                    onChange={(e) => onEdit(editKey(i, field), e.target.value)}
                  />
                  {field === "unit" && canDecide && value === "" && (
                    <div className="chips" role="group" aria-label="단위 선택">
                      {UNITS.map((u) => (
                        <button key={u} type="button" className="chip-button" onClick={() => setUnit(i, u, onEdit)}>
                          {u}
                        </button>
                      ))}
                      {line.unitSuggestion && (
                        <button type="button" className="chip-button chip-suggest" onClick={() => setUnit(i, line.unitSuggestion!.unit, onEdit)}>
                          추천: {line.unitSuggestion.unit}
                        </button>
                      )}
                    </div>
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// 단위 칩을 누르면 입력칸 값도 같이 바꾼다(입력칸은 직접 고칠 수도 있다).
function setUnit(i: number, unit: string, onEdit: Props["onEdit"]) {
  const input = document.getElementById(`l${i}_unit`) as HTMLInputElement | null;
  if (input) input.value = unit;
  onEdit(editKey(i, "unit"), unit);
}
