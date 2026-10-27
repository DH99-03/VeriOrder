-- 함수와 트리거. 요청 상태는 transition_request로만 바꾼다(ERD-rules 5절, spec 3-5 전이표).
-- 오류 메시지의 앞부분(영문 코드)은 서버 코드가 한글 안내로 바꾸는 열쇠다.

-- 지금 로그인한 사람의 역할. RLS 정책과 함수가 쓴다.
create function app_role() returns user_role
language sql stable security definer set search_path = public as $$
  select role from profiles where id = auth.uid()
$$;

-- 처음 구글로 로그인하면 회원 한 줄을 만든다(역할은 일반). 다시 로그인해도 줄이 늘지 않는다(FR-025).
create function handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into profiles (id, email, name)
  values (
    new.id,
    coalesce(new.email, ''),
    coalesce(new.raw_user_meta_data ->> 'name', new.raw_user_meta_data ->> 'full_name')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function handle_new_user();

create function touch_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger requests_touch_updated_at
  before update on requests
  for each row execute function touch_updated_at();

-- 요청 기록은 추가만 한다. 서버 키(RLS 우회)로도 고치거나 지울 수 없다(FR-023).
create function forbid_event_change() returns trigger
language plpgsql as $$
begin
  raise exception 'append_only: 요청 기록은 고치거나 지울 수 없습니다.';
end;
$$;

create trigger request_events_append_only
  before update or delete on request_events
  for each row execute function forbid_event_change();

-- 접수된 요청은 항상 기록의 첫 줄(없음 → 신청)과 함께 생긴다.
create function log_request_created() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into request_events (request_id, from_status, to_status, actor_id, actor_role, reason)
  values (new.id, null, new.status, null, 'system', '접수');
  return new;
end;
$$;

create trigger requests_log_created
  after insert on requests
  for each row execute function log_request_created();

-- 상태 변경. 허용 전이: 신청→승인·반려(일반), 승인→처리 중(시스템), 처리 중→완료(시스템).
-- 로그인 없이(서버 키로) 부르면 시스템으로 본다. 익명(publishable 키)은 실행 권한이 없다.
create function transition_request(p_request_id uuid, p_to request_status, p_reason text default null)
returns requests
language plpgsql security definer set search_path = public as $$
declare
  v_uid uuid := auth.uid();
  v_req requests;
  v_actor actor_role;
  v_needed actor_role;
  v_rows int;
  v_order_no text;
begin
  select * into v_req from requests where id = p_request_id;
  if not found then
    raise exception 'not_found: 요청을 찾을 수 없습니다.' using errcode = 'P0002';
  end if;

  if v_uid is null then
    v_actor := 'system';
  else
    select role::text::actor_role into v_actor from profiles where id = v_uid;
    if v_actor is null then
      raise exception 'forbidden: 회원 정보가 없습니다.' using errcode = '42501';
    end if;
  end if;

  v_needed := case
    when v_req.status = 'requested' and p_to in ('approved', 'rejected') then 'general'
    when v_req.status = 'approved' and p_to = 'processing' then 'system'
    when v_req.status = 'processing' and p_to = 'done' then 'system'
  end;
  if v_needed is null then
    raise exception 'invalid_transition: % 에서 % 로는 바꿀 수 없습니다.', v_req.status, p_to using errcode = '22023';
  end if;
  if v_actor <> v_needed then
    raise exception 'forbidden: 이 역할은 % 에서 % 로 바꿀 수 없습니다.', v_req.status, p_to using errcode = '42501';
  end if;
  if p_to = 'rejected' and length(btrim(coalesce(p_reason, ''))) = 0 then
    raise exception 'reason_required: 반려에는 사유가 필요합니다.' using errcode = '22023';
  end if;
  if p_to = 'done' then
    select order_no into v_order_no from orders where request_id = p_request_id;
    if v_order_no is null then
      raise exception 'order_required: 주문 번호 없이는 완료할 수 없습니다.' using errcode = '22023';
    end if;
  end if;

  -- 읽은 뒤 다른 쪽이 먼저 바꿨으면 0줄이 바뀌어 거부된다(한 건은 한 담당자만)
  update requests set
    status = p_to,
    approved_by = case when p_to in ('approved', 'rejected') then v_uid else approved_by end,
    reject_reason = case when p_to = 'rejected' then p_reason else reject_reason end,
    failure_reason = case when p_to = 'done' then null else failure_reason end
  where id = p_request_id and status = v_req.status
  returning * into v_req;
  get diagnostics v_rows = row_count;
  if v_rows <> 1 then
    raise exception 'concurrent_change: 다른 곳에서 먼저 바뀌었습니다. 다시 확인해 주세요.' using errcode = '40001';
  end if;

  insert into request_events (request_id, from_status, to_status, actor_id, actor_role, reason, detail)
  select p_request_id, e.prev, p_to, v_uid, v_actor, p_reason,
         case when p_to = 'done' then jsonb_build_object('order_no', v_order_no) end
  from (select case p_to
          when 'approved' then 'requested' when 'rejected' then 'requested'
          when 'processing' then 'approved' when 'done' then 'processing'
        end::request_status as prev) e;

  return v_req;
end;
$$;

-- 처리 중 등록이 실패하면 상태는 '처리 중'에 두고 사유만 남긴다(spec Q-2, 시스템만).
create function record_processing_failure(p_request_id uuid, p_reason text)
returns requests
language plpgsql security definer set search_path = public as $$
declare
  v_req requests;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 시스템만 실패를 기록할 수 있습니다.' using errcode = '42501';
  end if;
  if length(btrim(coalesce(p_reason, ''))) = 0 then
    raise exception 'reason_required: 실패 사유가 필요합니다.' using errcode = '22023';
  end if;

  update requests set failure_reason = p_reason
  where id = p_request_id and status = 'processing'
  returning * into v_req;
  if not found then
    raise exception 'invalid_transition: 처리 중인 요청만 실패를 기록할 수 있습니다.' using errcode = '22023';
  end if;

  insert into request_events (request_id, from_status, to_status, actor_id, actor_role, reason)
  values (p_request_id, 'processing', 'processing', null, 'system', p_reason);
  return v_req;
end;
$$;

-- 실행 권한: 익명 접근을 막는다. 로그인 사용자와 서버 키만 부른다.
revoke all on function transition_request(uuid, request_status, text) from public, anon;
revoke all on function record_processing_failure(uuid, text) from public, anon, authenticated;
revoke all on function handle_new_user() from public, anon, authenticated;
revoke all on function app_role() from public, anon;
grant execute on function transition_request(uuid, request_status, text) to authenticated, service_role;
grant execute on function record_processing_failure(uuid, text) to service_role;
grant execute on function app_role() to authenticated, service_role;
