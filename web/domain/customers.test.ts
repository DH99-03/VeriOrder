import assert from "node:assert/strict";
import { test } from "node:test";
import { customerFromDb, lookupByName } from "./customers.ts";

const row = {
  name: "가상식당",
  currency: "KRW",
  delivery_address: "가상시 가상구 샘플로 1",
  order_format: "본문 텍스트",
  customer_senders: [{ address: "order@gasang-sikdang.example" }],
};

test("DB의 거래처 한 줄이 연락 정보로 바뀐다", () => {
  assert.deepEqual(customerFromDb(row), {
    name: "가상식당",
    senderAddresses: ["order@gasang-sikdang.example"],
    deliveryAddress: "가상시 가상구 샘플로 1",
    orderFormat: "본문 텍스트",
    currency: "KRW",
  });
});

test("비어 있는 배송지와 주문 형식은 미입력으로 보인다", () => {
  const info = customerFromDb({ ...row, delivery_address: null, order_format: "  ", customer_senders: null });
  assert.equal(info.deliveryAddress, "배송지 미입력");
  assert.equal(info.orderFormat, "주문 형식 미입력");
  assert.deepEqual(info.senderAddresses, []);
});

test("이름으로 거래처를 찾고 없는 이름과 미식별은 null이다", () => {
  const customerOf = lookupByName([customerFromDb(row)]);
  assert.equal(customerOf("가상식당")?.currency, "KRW");
  assert.equal(customerOf("없는 거래처"), null);
  assert.equal(customerOf(null), null);
});
