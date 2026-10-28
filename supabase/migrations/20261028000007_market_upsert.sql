-- 시세·환율 저장 함수. 기준: ERD 4-7, FR-033·034, 조각 16(시세 수집).
-- 서버(서버 키)만 부른다. 로그인 사용자는 시세를 쓰지 못한다(화면은 읽기만).
-- 같은 (출처, 품목, 기준일)을 다시 받으면 덮어쓰되, 못 읽음·내용 없음이 이미 읽은 값을 지우지 못한다(FR-034).

create function upsert_market_reading(
  p_source text, p_item_code text, p_as_of date, p_status reading_status,
  p_value numeric, p_unit text, p_raw jsonb default null
) returns market_readings
language plpgsql security definer set search_path = public as $$
declare
  v_row market_readings;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 시세는 서버만 저장할 수 있습니다.' using errcode = '42501';
  end if;
  -- 0원이나 음수를 읽은 값으로 저장하지 않는다. 그런 값은 호출하는 쪽이 못 읽음으로 보낸다.
  if p_status = 'read' and (p_value is null or p_value <= 0) then
    raise exception 'invalid_value: 읽은 값은 0보다 커야 합니다.' using errcode = '22023';
  end if;

  insert into market_readings (source, item_code, value, unit, as_of, status, raw, fetched_at)
  values (p_source, p_item_code, case when p_status = 'read' then p_value end, p_unit, p_as_of, p_status, p_raw, now())
  on conflict (source, item_code, as_of) do update set
    value = excluded.value, unit = excluded.unit, status = excluded.status,
    raw = excluded.raw, fetched_at = excluded.fetched_at
  where excluded.status = 'read' or market_readings.status <> 'read'
  returning * into v_row;

  if not found then
    -- 이미 읽은 값이 있어 덮어쓰지 않았다. 기존 줄을 돌려준다.
    select * into v_row from market_readings
    where source = p_source and item_code = p_item_code and as_of = p_as_of;
  end if;
  return v_row;
end;
$$;

revoke all on function upsert_market_reading(text, text, date, reading_status, numeric, text, jsonb)
  from public, anon, authenticated;
grant execute on function upsert_market_reading(text, text, date, reading_status, numeric, text, jsonb)
  to service_role;
