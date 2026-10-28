-- 8번(주문 저장)의 독립 검토에서 나온 수정. 8번은 적용한 뒤라 고치지 않고 함수를 바꿔 끼운다(create or replace, 권한은 그대로).
-- 주의: 8번의 order_items.line_no 추가는 기존 항목이 있는 DB에서는 유일 제약이 실패할 수 있다(모든 항목이 1번이 됨).
-- 지금은 모든 DB가 비어 있어 문제가 없다. 데이터가 있는 DB에는 8번을 적용하지 않는다.

-- 항목의 checks는 객체여야 한다(도메인의 dict[str, str]).
alter table order_items add constraint order_items_checks_is_object check (jsonb_typeof(checks) = 'object');

-- 새 주문의 1번 버전은 그 주문의 요청이 만든 것이어야 한다. 거래처가 요청의 거래처와 같은지는 강제하지 않는다
-- (요청의 거래처는 접수 뒤 담당자가 고르는 값이라 도메인이 검사한다).
create or replace function add_order(p_order jsonb) returns orders
language plpgsql security definer set search_path = public as $$
declare
  v_version jsonb := p_order -> 'version';
  v_row orders;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 주문을 저장할 수 있습니다.' using errcode = '42501';
  end if;
  if coalesce((v_version ->> 'version')::int, 0) <> 1 then
    raise exception 'invalid_input: 새 주문의 첫 버전 번호는 1이어야 합니다.' using errcode = '22023';
  end if;
  if (v_version ->> 'from_request_id') is distinct from (p_order ->> 'request_id') then
    raise exception 'invalid_input: 첫 버전을 만든 요청이 주문의 요청과 다릅니다.' using errcode = '22023';
  end if;

  insert into orders (id, request_id, order_no, idempotency_key, customer_id, po_number, ship_to, desired_date, currency, current_version)
  values ((p_order ->> 'order_id')::uuid, (p_order ->> 'request_id')::uuid, p_order ->> 'order_no', p_order ->> 'idempotency_key',
          (p_order ->> 'customer_id')::uuid, v_version -> 'header' ->> 'po_number', v_version -> 'header' ->> 'ship_to',
          (v_version -> 'header' ->> 'desired_date')::date, v_version -> 'header' ->> 'currency', 1)
  returning * into v_row;
  perform _insert_order_version(v_row.id, v_version);
  return v_row;
exception
  when unique_violation then raise exception 'duplicate_order: 같은 주문이 이미 있습니다.' using errcode = '23505';
  when foreign_key_violation then raise exception 'invalid_reference: 요청, 거래처 또는 상품을 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow or numeric_value_out_of_range then
    raise exception 'invalid_input: 주문 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;

-- 읽은 버전이 없으면(null) 비교가 건너뛰어지므로 먼저 거부한다. 유일 제약 위반도 동시 수정으로 본다.
create or replace function amend_order(p_order_id uuid, p_expected_version int, p_version jsonb) returns orders
language plpgsql security definer set search_path = public as $$
declare
  v_row orders;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 주문을 수정할 수 있습니다.' using errcode = '42501';
  end if;
  if p_expected_version is null then
    raise exception 'invalid_input: 읽은 버전 번호가 필요합니다.' using errcode = '22023';
  end if;
  select * into v_row from orders where id = p_order_id for update;
  if not found then
    raise exception 'not_found: 주문을 찾을 수 없습니다.' using errcode = 'P0002';
  end if;
  if v_row.current_version <> p_expected_version then
    raise exception 'concurrent_change: 읽은 뒤 다른 수정으로 바뀌었습니다. 다시 확인해 주세요.' using errcode = '40001';
  end if;
  if coalesce((p_version ->> 'version')::int, 0) <> p_expected_version + 1 then
    raise exception 'invalid_input: 새 버전 번호는 현재 번호 다음이어야 합니다.' using errcode = '22023';
  end if;

  update order_versions set state = 'superseded' where order_id = p_order_id and state = 'current';
  perform _insert_order_version(p_order_id, p_version);
  update orders set current_version = p_expected_version + 1,
    po_number = p_version -> 'header' ->> 'po_number', ship_to = p_version -> 'header' ->> 'ship_to',
    desired_date = (p_version -> 'header' ->> 'desired_date')::date, currency = p_version -> 'header' ->> 'currency'
  where id = p_order_id returning * into v_row;
  return v_row;
exception
  when unique_violation then raise exception 'concurrent_change: 같은 버전이 이미 있습니다. 다시 확인해 주세요.' using errcode = '40001';
  when foreign_key_violation then raise exception 'invalid_reference: 요청 또는 상품을 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow or numeric_value_out_of_range then
    raise exception 'invalid_input: 주문 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;
