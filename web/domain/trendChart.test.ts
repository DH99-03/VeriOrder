import assert from "node:assert/strict";
import { test } from "node:test";
import { trendShape, trendSummary, type TrendPoint } from "./trendChart.ts";

const p = (day: string, deviationPct: number): TrendPoint => ({ day, deviationPct });

test("점이 둘보다 적으면 그림도 글도 없다", () => {
  assert.equal(trendShape([], 10, 120, 40), null);
  assert.equal(trendShape([p("2026-10-01", 3)], 10, 120, 40), null);
  assert.equal(trendSummary([p("2026-10-01", 3)], 10), null);
});

test("0선은 가운데이고 편차가 큰 날이 위쪽(작은 y)에 그려진다", () => {
  const shape = trendShape([p("a", -10), p("b", 0), p("c", 10)], null, 120, 40)!;
  assert.equal(shape.zeroY, 20);
  const ys = shape.line.split(" ").map((pt) => Number(pt.split(",")[1]));
  assert.ok(ys[2] < ys[1] && ys[1] < ys[0], "값이 클수록 y가 작다");
  assert.equal(shape.bandTop, null);
});

test("허용 오차 띠는 0선 위아래 대칭이고 그림 안에 들어온다", () => {
  const shape = trendShape([p("a", 2), p("b", -3)], 10, 120, 40)!;
  assert.ok(shape.bandTop !== null && shape.bandBottom !== null);
  assert.equal(Math.round((shape.zeroY - shape.bandTop!) * 10), Math.round((shape.bandBottom! - shape.zeroY) * 10));
  assert.ok(shape.bandTop! >= 0 && shape.bandBottom! <= 40);
});

test("편차가 허용 오차보다 커도 선이 그림 밖으로 나가지 않는다", () => {
  const shape = trendShape([p("a", 80), p("b", -90)], 10, 120, 40)!;
  for (const pt of shape.line.split(" ")) {
    const [x, y] = pt.split(",").map(Number);
    assert.ok(x >= 0 && x <= 120 && y >= 0 && y <= 40, pt);
  }
});

test("글은 처음과 끝 값과 허용 오차 밖인 날 수를 말한다", () => {
  const text = trendSummary([p("2026-10-01", 4.2), p("2026-10-02", 12.5), p("2026-10-03", 8)], 10)!;
  assert.match(text, /2026-10-01부터 2026-10-03까지 3일/);
  assert.match(text, /\+4\.2%에서 \+8\.0%/);
  assert.match(text, /밖인 날이 1일/);
  assert.match(trendSummary([p("a", 1), p("b", 2)], 10)!, /허용 오차 안에 계속/);
  assert.doesNotMatch(trendSummary([p("a", 1), p("b", 2)], null)!, /허용 오차/);
});
