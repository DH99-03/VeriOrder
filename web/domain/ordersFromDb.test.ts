import assert from "node:assert/strict";
import { test } from "node:test";
import { currentVersion, diffVersions, listOrders, ordersToCsv } from "./orders.ts";
import { ordersTruncationNotice, toOrder, toOrders, type DbOrderRow } from "./ordersFromDb.ts";

const item = (line_no: number, name: string | null, quantity: number | string, unit: string, unit_price: number | string | null) => ({
  line_no,
  quantity,
  unit,
  unit_price,
  products: name === null ? null : { name },
});

const row = (over: Partial<DbOrderRow> = {}): DbOrderRow => ({
  id: "o1",
  order_no: "ORD-0001",
  po_number: "PO-1",
  customers: { name: "가상식당" },
  order_versions: [
    { version: 2, state: "current", created_at: "2026-10-28T03:00:00Z", from_request_id: "r2", order_items: [item(1, "양파", "100", "kg", "1200")] },
    { version: 1, state: "superseded", created_at: "2026-10-28T01:00:00Z", from_request_id: "r1", order_items: [item(2, "대파", 10, "kg", 2500.5), item(1, "양파", "50.50", "kg", 1200)] },
  ],
  ...over,
});

test("DB 행을 주문으로 바꾼다: 버전은 오래된 순, 품목은 줄 번호 순", () => {
  const order = toOrder(row());
  assert.equal(order.orderNo, "ORD-0001");
  assert.equal(order.customerName, "가상식당");
  assert.equal(order.poNumber, "PO-1");
  assert.deepEqual(order.versions.map((v) => [v.version, v.state, v.fromRequestId]), [[1, "superseded", "r1"], [2, "current", "r2"]]);
  assert.deepEqual(order.versions[0].items.map((i) => i.productName), ["양파", "대파"]);
});

test("수량은 불필요한 0을 없애고 단가는 천 단위 쉼표로 보인다(계산하지 않는다)", () => {
  const items = toOrder(row()).versions[0].items;
  assert.equal(items[0].quantity, "50.5");
  assert.equal(items[0].unitPrice, "1,200");
  assert.equal(items[1].unitPrice, "2,500.5");
  assert.equal(toOrder(row({ order_versions: [{ version: 1, state: "current", created_at: "x", from_request_id: "r", order_items: [item(1, "양파", "3", "박스", null)] }] })).versions[0].items[0].unitPrice, null);
});

test("대체된 이전 버전은 지우지 않고 그대로 남고 현재 버전은 하나다", () => {
  const order = toOrder(row());
  assert.equal(order.versions.length, 2);
  assert.equal(currentVersion(order)?.version, 2);
  const changes = diffVersions(order.versions[0].items, order.versions[1].items);
  assert.ok(changes.some((c) => c.productName === "양파" && c.before === "50.5" && c.after === "100"));
  assert.ok(changes.some((c) => c.productName === "대파" && c.after === null), "빠진 품목도 변경으로 보인다");
});

test("거래처·상품·버전이 비어 있어도 깨지지 않고 알아볼 수 있는 문구를 쓴다", () => {
  const order = toOrder(row({ customers: null, order_versions: [{ version: 1, state: "current", created_at: "x", from_request_id: "r", order_items: [item(1, null, 1, "kg", 1)] }] }));
  assert.equal(order.customerName, "(거래처 없음)");
  assert.equal(order.versions[0].items[0].productName, "(상품 없음)");
  assert.deepEqual(toOrder(row({ order_versions: null })).versions, []);
});

test("목록은 현재 버전의 등록 시각이 최근인 주문이 먼저다", () => {
  const older = row({ id: "o0", order_no: "ORD-0000", order_versions: [{ version: 1, state: "current", created_at: "2026-10-27T00:00:00Z", from_request_id: "r0", order_items: [] }] });
  assert.deepEqual(listOrders(toOrders([older, row()])).map((o) => o.id), ["o1", "o0"]);
});

test("읽은 건수보다 전체가 많을 때만 잘렸다는 안내가 나온다", () => {
  assert.equal(ordersTruncationNotice(null, 200), null);
  assert.equal(ordersTruncationNotice(200, 200), null);
  assert.match(ordersTruncationNotice(250, 200)!, /최근 200건만.*전체 250건/);
});

test("내보내기 파일은 잘렸을 때만 맨 아래에 안내 한 줄이 붙는다", () => {
  const order = toOrder(row());
  assert.equal(ordersToCsv([order]).includes("최근"), false);
  const csv = ordersToCsv([order], ordersTruncationNotice(250, 200));
  assert.match(csv.trimEnd().split("\r\n").at(-1)!, /최근 200건만.*전체 250건/);
});
