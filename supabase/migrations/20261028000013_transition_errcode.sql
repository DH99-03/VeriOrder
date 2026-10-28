-- 11번과 같은 이유: SQLSTATE 40001로 끝나는 함수는 실제 DB(Supabase REST)에서 오류 응답 대신 오래 멈춘다(amend_order에서 재현).
-- transition_request의 concurrent_change도 40001이라 같은 코드(P0001, HTTP 400)로 바꾼다. 그 밖의 내용은 2번 마이그레이션과 같다.
-- 주의: 40001 자리에서 실제로 멈추는지는 이 함수로는 재현하지 못했다(동시에 부르는 두 요청이 필요하다). 같은 코드라서 같은 위험으로 보고 미리 바꾼다.
create or replace function transition_request(p_request_id uuid, p_to request_status, p_reason text default null)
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
    raise exception 'concurrent_change: 다른 곳에서 먼저 바뀌었습니다. 다시 확인해 주세요.' using errcode = 'P0001';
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
