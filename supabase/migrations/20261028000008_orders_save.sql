-- 주문 저장(조각 22의 DB 쪽). 한솔의 도메인 약속(OrderRepository: add, save_amendment)을 DB가 그대로 받는다.
-- 규칙(중복 등록 판단, 바뀐 곳 비교, 내용 검사)은 도메인 코드가 하고, DB는 "한 번에 저장(원자성)", "번호 유일",
-- "유효 버전은 하나", "읽은 뒤 바뀌었으면 거부"만 지킨다. 서버 키 전용이다.
-- 오류 메시지의 앞부분(영문 코드)은 transition_request와 같은 방식으로 연결 코드가 한글 안내로 바꾸는 열쇠다.

-- 버전마다 헤더를 둔다. 수정 메일로 납기·납품지가 바뀌어도 이전 값이 남는다(FR-014).
-- orders의 헤더 칸은 현재 버전의 사본이며 이 함수들만 갱신한다(사용자는 쓰기 권한이 없다).
alter table order_versions add column header jsonb not null default '{}'::jsonb
  constraint order_versions_header_is_object check (jsonb_typeof(header) = 'object');
alter table order_versions alter column header drop default;

-- 도메인의 항목은 순서가 있는 목록이다(바뀐 곳 비교가 순서까지 본다). DB도 순서를 보존한다.
alter table order_items add column line_no int not null default 1 constraint order_items_line_no_positive check (line_no >= 1);
alter table order_items alter column line_no drop default;
alter table order_items add constraint order_items_unique_line unique (order_version_id, line_no);

create sequence order_no_seq;

-- 주문 번호 예약. 도메인의 new_order_number가 부른다. 번호는 중간이 비어도 된다(취소된 시도).
create function next_order_no() returns text
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 주문 번호를 만들 수 있습니다.' using errcode = '42501';
  end if;
  return 'SO-' || lpad(nextval('order_no_seq')::text, 6, '0');
end;
$$;

-- 버전 하나(헤더와 항목)를 저장한다. add_order와 amend_order가 함께 쓴다.
-- p_version: { version, from_request_id, created_at, header{po_number, ship_to, desired_date, currency},
--              items[{product_id, quantity, unit, base_quantity, unit_price, unit_price_krw, fx_rate, fx_as_of, checks}] }
create function _insert_order_version(p_order_id uuid, p_version jsonb) returns void
language plpgsql security definer set search_path = public as $$
declare
  v_id uuid;
begin
  if jsonb_typeof(p_version -> 'items') is distinct from 'array' or jsonb_array_length(p_version -> 'items') = 0 then
    raise exception 'invalid_input: 주문 항목이 없습니다.' using errcode = '22023';
  end if;

  insert into order_versions (order_id, version, state, from_request_id, created_at, header)
  values (p_order_id, (p_version ->> 'version')::int, 'current', (p_version ->> 'from_request_id')::uuid,
          (p_version ->> 'created_at')::timestamptz, p_version -> 'header')
  returning id into v_id;

  insert into order_items (order_version_id, line_no, product_id, quantity, unit, base_quantity,
                           unit_price, unit_price_krw, fx_rate, fx_as_of, checks)
  select v_id, t.n, (t.item ->> 'product_id')::uuid, (t.item ->> 'quantity')::numeric, t.item ->> 'unit',
         (t.item ->> 'base_quantity')::numeric, (t.item ->> 'unit_price')::numeric, (t.item ->> 'unit_price_krw')::numeric,
         (t.item ->> 'fx_rate')::numeric, (t.item ->> 'fx_as_of')::date, coalesce(t.item -> 'checks', '{}'::jsonb)
  from jsonb_array_elements(p_version -> 'items') with ordinality as t (item, n);
end;
$$;

-- 새 주문 한 건(주문 + 1번 버전 + 항목)을 한 번에 저장한다. 도메인이 정한 id·번호·등록 키를 그대로 받는다.
-- p_order: { order_id, order_no, idempotency_key, request_id, customer_id, version{...위 모양, version은 1} }
create function add_order(p_order jsonb) returns orders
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

  insert into orders (id, request_id, order_no, idempotency_key, customer_id, po_number, ship_to, desired_date, currency, current_version)
  values ((p_order ->> 'order_id')::uuid, (p_order ->> 'request_id')::uuid, p_order ->> 'order_no', p_order ->> 'idempotency_key',
          (p_order ->> 'customer_id')::uuid, v_version -> 'header' ->> 'po_number', v_version -> 'header' ->> 'ship_to',
          (v_version -> 'header' ->> 'desired_date')::date, v_version -> 'header' ->> 'currency', 1)
  returning * into v_row;
  perform _insert_order_version(v_row.id, v_version);
  return v_row;
exception
  -- 등록 키, 요청, 주문 번호, id 중 하나라도 이미 있다(동시에 들어온 요청 포함)
  when unique_violation then raise exception 'duplicate_order: 같은 주문이 이미 있습니다.' using errcode = '23505';
  when foreign_key_violation then raise exception 'invalid_reference: 요청, 거래처 또는 상품을 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow or numeric_value_out_of_range then
    raise exception 'invalid_input: 주문 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;

-- 주문에 새 버전을 더한다. 이전 유효 버전은 지우지 않고 '대체됨'으로 바꾼다. 읽은 뒤 바뀌었으면 거부한다.
-- p_expected_version: 호출한 쪽이 읽은 현재 버전 번호. p_version.version은 그 다음 번호여야 한다.
create function amend_order(p_order_id uuid, p_expected_version int, p_version jsonb) returns orders
language plpgsql security definer set search_path = public as $$
declare
  v_row orders;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 주문을 수정할 수 있습니다.' using errcode = '42501';
  end if;
  -- 같은 주문을 동시에 고치는 두 요청을 한 줄로 세운다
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

  -- 유효한 버전은 하나뿐이라(부분 유일 색인) 이전 버전을 먼저 '대체됨'으로 바꾼다
  update order_versions set state = 'superseded' where order_id = p_order_id and state = 'current';
  perform _insert_order_version(p_order_id, p_version);
  update orders set current_version = p_expected_version + 1,
    po_number = p_version -> 'header' ->> 'po_number', ship_to = p_version -> 'header' ->> 'ship_to',
    desired_date = (p_version -> 'header' ->> 'desired_date')::date, currency = p_version -> 'header' ->> 'currency'
  where id = p_order_id returning * into v_row;
  return v_row;
exception
  when foreign_key_violation then raise exception 'invalid_reference: 요청 또는 상품을 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow or numeric_value_out_of_range then
    raise exception 'invalid_input: 주문 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;

revoke all on function next_order_no() from public, anon, authenticated;
revoke all on function _insert_order_version(uuid, jsonb) from public, anon, authenticated, service_role;
revoke all on function add_order(jsonb) from public, anon, authenticated;
revoke all on function amend_order(uuid, int, jsonb) from public, anon, authenticated;
grant execute on function next_order_no() to service_role;
grant execute on function add_order(jsonb) to service_role;
grant execute on function amend_order(uuid, int, jsonb) to service_role;

-- 메일 원문(.eml)과 첨부를 둘 저장소. 비공개이고 사용자용 정책이 없어 서버 키만 접근한다(ERD-rules 8절).
-- 경로: {mail_message_id}/original.eml, 첨부는 {mail_message_id}/{파일이름}
insert into storage.buckets (id, name, public) values ('mail-raw', 'mail-raw', false) on conflict (id) do nothing;
