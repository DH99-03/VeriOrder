import assert from "node:assert/strict";
import { test } from "node:test";
import { addVersion, currentVersion, diffVersions, listOrders, ordersToCsv, safeCsvText, type Order, type OrderItemView } from "./orders.ts";

const item = (productName: string, quantity: string, unitPrice: string | null = "1,200"): OrderItemView => ({
  productName,
  quantity,
  unit: "박스",
  unitPrice,
});
const order: Order = {
  id: "o1",
  orderNo: "ORD-1",
  customerName: "가상식당",
  poNumber: null,
  versions: [{ version: 1, state: "current", createdAt: "2026-10-28T00:00:00.000Z", fromRequestId: "r1", items: [item("양파", "2")] }],
};

test("새 버전을 더하면 이전 버전은 지워지지 않고 대체됨으로 남는다", () => {
  const next = addVersion(order, [item("양파", "3")], { createdAt: "2026-10-28T01:00:00.000Z", fromRequestId: "r2" });
  assert.deepEqual(next.versions.map((v) => [v.version, v.state]), [[1, "superseded"], [2, "current"]]);
  assert.equal(next.versions[0].items[0].quantity, "2");
  assert.equal(currentVersion(next)?.version, 2);
});

test("버전 비교는 바뀐 칸만 보여 준다", () => {
  assert.deepEqual(diffVersions([item("양파", "2")], [item("양파", "3")]), [
    { productName: "양파", field: "quantity", before: "2", after: "3" },
  ]);
  assert.deepEqual(diffVersions([item("양파", "2")], [item("양파", "2")]), []);
});

test("내보내기는 현재 버전의 품목을 한 줄씩 내보내고 따옴표를 막는다", () => {
  const csv = ordersToCsv([{ ...order, customerName: '가상"식당' }]);
  assert.equal(csv.startsWith("﻿"), true);
  const rows = csv.trim().split("\r\n");
  assert.equal(rows.length, 2);
  assert.match(rows[1], /"가상""식당"/);
});

test("내보내기는 수식으로 읽힐 값 앞에 '를 붙인다(CSV 수식 주입 방어)", () => {
  assert.equal(safeCsvText('=HYPERLINK("http://evil.example","클릭")'), `'=HYPERLINK("http://evil.example","클릭")`);
  for (const bad of ["+cmd|calc", "-1+2", "@SUM(A1)", "\t=1", "\r=1"]) assert.equal(safeCsvText(bad), `'${bad}`);
  for (const ok of ["양파", "ORD-1", "1,200", "-1,200", "-3.5", "", "a=b"]) assert.equal(safeCsvText(ok), ok);

  const csv = ordersToCsv([{ ...order, poNumber: '=HYPERLINK("x")', versions: [{ ...order.versions[0], items: [item("+cmd|calc", "1", "-1,200")] }] }]);
  const row = csv.trim().split("\r\n")[1];
  assert.match(row, /"'=HYPERLINK\(""x""\)"/);
  assert.match(row, /"'\+cmd\|calc"/);
  assert.match(row, /"-1,200"/);
  assert.doesNotMatch(row, /"=|"\+cmd/);
});

test("새 품목과 빠진 품목도 변경으로 보인다", () => {
  const changes = diffVersions([item("양파", "2")], [item("대파", "1")]);
  assert.deepEqual(changes.map((c) => [c.productName, c.before, c.after]), [
    ["대파", null, "1"],
    ["양파", "2", null],
  ]);
});

test("주문 목록은 최근 등록 순이고 품목·거래처로 찾을 수 있다", () => {
  const older: Order = { ...order, id: "o0", orderNo: "ORD-0", customerName: "가상급식센터", versions: [{ ...order.versions[0], createdAt: "2026-10-27T00:00:00.000Z", items: [item("당근", "1")] }] };
  assert.deepEqual(listOrders([older, order]).map((o) => o.orderNo), ["ORD-1", "ORD-0"]);
  assert.deepEqual(listOrders([older, order], " 당근 ").map((o) => o.orderNo), ["ORD-0"]);
  assert.deepEqual(listOrders([older, order], "없는말"), []);
});
