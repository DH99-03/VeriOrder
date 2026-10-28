import assert from "node:assert/strict";
import { test } from "node:test";
import { pipelineStages, rejectedCount } from "./pipeline.ts";

test("단계 막대는 신청 → 승인 → 처리 중 → 완료 순서로 건수와 전체 대비 비율을 센다", () => {
  const items = [{ status: "requested" }, { status: "requested" }, { status: "done" }, { status: "rejected" }] as const;
  const stages = pipelineStages(items);
  assert.deepEqual(stages.map((s) => s.label), ["신청", "승인", "처리 중", "완료"]);
  assert.deepEqual(stages.map((s) => s.count), [2, 0, 0, 1]);
  assert.deepEqual(stages.map((s) => s.pct), [50, 0, 0, 25]);
  assert.equal(rejectedCount(items), 1);
});

test("건이 없으면 비율은 0이고 나누기 오류가 나지 않는다", () => {
  assert.deepEqual(pipelineStages([]).map((s) => s.pct), [0, 0, 0, 0]);
});
