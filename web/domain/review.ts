// 원문 대조 확인(S-03)과 변경 전후(S-04)의 순수 규칙. 추출값은 원문 그대로의 문자열이고 계산은 하지 않는다(spec FR-009).
export type EvidenceKind = "header" | "body" | "xlsx" | "pdf";
export type Evidence = { kind: EvidenceKind; location: string };
export type Field = { value: string | null; evidence: Evidence | null; ambiguous: boolean };
export type Chunk = Evidence & { text: string };

export const LINE_FIELDS = ["productName", "quantity", "unit", "unitPrice"] as const;
export type LineField = (typeof LINE_FIELDS)[number];
export const FIELD_LABEL: Record<LineField, string> = {
  productName: "품명",
  quantity: "수량",
  unit: "단위",
  unitPrice: "단가",
};

// 단가는 원문에 없어도 계약 단가로 검증하므로 필수가 아니다. 품명·수량·단위가 비면 등록할 수 없다(EC-3).
const REQUIRED: readonly LineField[] = ["productName", "quantity", "unit"];

export type LineCheck = { level: "ok" | "warn" | "unknown"; message: string; deviationPct?: number };
// 추천 단위는 거래처 이력이 근거일 때만 있다. 미리 선택하지 않고 제안으로만 보인다(spec SC-003).
export type UnitSuggestion = { unit: string; basis: string };
export type ReviewLine = Record<LineField, Field> & { check: LineCheck; unitSuggestion?: UnitSuggestion };
export type BeforeLine = Record<LineField, string | null>;

export type Verdict =
  | { kind: "unknown" } // 실제 DB를 읽을 때: 판정이 저장되어 있지 않다
  | { kind: "new" }
  | { kind: "duplicate"; orderNo: string }
  | { kind: "revision"; orderNo: string; before: BeforeLine[] };

export type ReviewDetail = {
  itemId: string;
  customerName: string | null;
  senderAddress?: string; // 거래처를 식별하지 못했을 때 보이는 발신 주소
  header: { poNumber: Field; shipTo: Field; desiredDate: Field };
  chunks: Chunk[];
  lines: ReviewLine[];
  verdict: Verdict;
  unknowns: string[]; // "이 데이터로는 알 수 없는 것"(CLAUDE.md 6-1)
};

export type Edits = Record<string, string>;
export const editKey = (lineIndex: number, field: LineField) => `${lineIndex}.${field}`;
export const evidenceKey = (e: Evidence) => `${e.kind}:${e.location}`;

const valueOf = (detail: ReviewDetail, i: number, field: LineField, edits: Edits) =>
  (edits[editKey(i, field)] ?? detail.lines[i][field].value ?? "").trim();

export type Issue = { label: string; reason: string };

// 추출 결과에서 담당자가 확인할 곳을 모은다. 화면 맨 위에 보인다(FR-010).
export function issuesOf(detail: ReviewDetail): Issue[] {
  const issues: Issue[] = [];
  detail.lines.forEach((line, i) => {
    const name = line.productName.value ?? `${i + 1}번째 줄`;
    for (const field of REQUIRED) {
      if (line[field].value === null) issues.push({ label: `${name} · ${FIELD_LABEL[field]}`, reason: "원문에 없음" });
      else if (line[field].ambiguous) issues.push({ label: `${name} · ${FIELD_LABEL[field]}`, reason: "근거가 불확실" });
    }
  });
  return issues;
}

// 승인할 수 없는 이유. 비어 있어야 승인할 수 있다(spec 3-5: 필수 값 채움, 거래처 확정).
// shortcut: 거래처 선택 목록은 회사 설정의 거래처 대신 가상 거래처 3곳(fixtures/catalog)을 고정으로 쓴다.
export const KNOWN_CUSTOMERS = ["가상식당", "가상급식센터", "가상수입식품"] as const;

// 아직 비어 있거나 불확실한 값의 수. 담당자가 채우면 줄어든다("누락·불확실 N곳").
export function remainingIssues(detail: ReviewDetail, edits: Edits = {}): number {
  let count = 0;
  detail.lines.forEach((line, i) => {
    for (const field of REQUIRED) {
      const typed = edits[editKey(i, field)];
      const empty = valueOf(detail, i, field, edits) === "";
      if (empty || (line[field].ambiguous && typed === undefined)) count += 1;
    }
  });
  return count;
}

export function approvalBlockers(detail: ReviewDetail, edits: Edits = {}, customer: string | null = detail.customerName): string[] {
  const blockers: string[] = [];
  if (customer === null || customer === "") blockers.push("거래처를 선택해야 해요");
  if (detail.lines.length === 0) blockers.push("읽은 주문 줄이 없습니다");
  detail.lines.forEach((_, i) => {
    for (const field of REQUIRED) {
      if (valueOf(detail, i, field, edits) === "") blockers.push(`${i + 1}번째 줄 ${FIELD_LABEL[field]} 입력 필요`);
    }
  });
  return blockers;
}

// 담당자가 고친 값을 줄에 반영한다. 근거 위치는 그대로 두고, 직접 채운 값은 근거가 없다.
export function applyEdits(detail: ReviewDetail, edits: Edits): ReviewLine[] {
  return detail.lines.map((line, i) => {
    const next = { ...line };
    for (const field of LINE_FIELDS) {
      const typed = edits[editKey(i, field)];
      if (typed !== undefined && typed.trim() !== (line[field].value ?? "")) {
        next[field] = { value: typed.trim() || null, evidence: line[field].evidence, ambiguous: false };
      }
    }
    return next;
  });
}

// 위험한 건: 단가 편차가 허용 범위를 벗어난 줄이 있으면 승인 전에 한 번 더 확인한다. 낯선 발신자(거래처 미식별)는 승인할 수 없다.
export function riskMessage(detail: ReviewDetail): string | null {
  const worst = detail.lines.map((l) => l.check.deviationPct ?? 0).sort((a, b) => b - a)[0] ?? 0;
  return worst > 0 ? `단가가 ${Math.round(worst)}% 높아요` : null;
}

export type Change = { productName: string; field: LineField; before: string | null; after: string };

// 새 메일에서 읽은 값이 있고 이전 값과 다른 칸만 변경으로 본다. 원문에 없는 칸은 "그대로"로 둔다(이전 값은 지우지 않는다, FR-014).
export function diffLines(before: readonly BeforeLine[], after: readonly ReviewLine[]): Change[] {
  const changes: Change[] = [];
  for (const line of after) {
    const name = line.productName.value;
    const prior = before.find((b) => b.productName === name);
    if (!name || !prior) continue;
    for (const field of LINE_FIELDS) {
      const now = line[field].value;
      if (field !== "productName" && now !== null && now !== prior[field]) {
        changes.push({ productName: name, field, before: prior[field], after: now });
      }
    }
  }
  return changes;
}

// 화면에서 받은 폼 값(밖에서 온 값)을 줄별 입력값으로 바꾼다.
export function editsFromForm(get: (name: string) => string | null, lineCount: number): Edits {
  const edits: Edits = {};
  for (let i = 0; i < lineCount; i++) {
    for (const field of LINE_FIELDS) {
      const raw = get(`l${i}_${field}`);
      if (raw !== null) edits[editKey(i, field)] = raw;
    }
  }
  return edits;
}
