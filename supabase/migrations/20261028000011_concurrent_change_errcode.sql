-- 실제 DB(Supabase REST)에 겨뤄 보니 SQLSTATE 40001(serialization_failure)로 끝나는 함수 호출은 오류 응답 대신 20초 넘게 멈춘다
-- (서버나 중간 계층이 40001을 "다시 시도할 오류"로 보고 재시도하는 것으로 보인다. 원인은 확인하지 못했고 현상만 재현했다).
-- 읽은 뒤 바뀜(concurrent_change)은 재시도가 아니라 사용자에게 알릴 오류라서 일반 오류 코드(P0001, HTTP 400)로 바꾼다.
-- 오류 메시지 앞부분('concurrent_change')은 그대로라 연결 코드는 앞부분으로 구별한다.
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
    raise exception 'concurrent_change: 읽은 뒤 다른 수정으로 바뀌었습니다. 다시 확인해 주세요.' using errcode = 'P0001';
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
  when unique_violation then raise exception 'concurrent_change: 같은 버전이 이미 있습니다. 다시 확인해 주세요.' using errcode = 'P0001';
  when foreign_key_violation then raise exception 'invalid_reference: 요청 또는 상품을 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow or numeric_value_out_of_range then
    raise exception 'invalid_input: 주문 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;
