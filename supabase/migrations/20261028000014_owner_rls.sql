-- 개별 접수함: 일반(영업지원팀)은 본인 접수 건과 거기에 딸린 주문·합의·메일만 본다.
-- 기준: docs/IA.md 8장 개별 접수함(지현 결정 2026-10-28), 팀 합의 전. 합의 사실도 개별로 둔 것은 IA 6번 결정과 남은 질문 (1)을 따른 임시 기준이다.
-- 모든 DB가 비어 있어(확인함: requests 0줄) 소유자 열을 not null로 바로 더한다. 데이터가 있는 DB에는 먼저 채우는 단계가 필요하다.

alter table requests add column owner_id uuid not null references profiles (id);
create index requests_owner_idx on requests (owner_id, created_at desc);

-- 소유자 확인 함수. 표마다 정책에 풀어 쓰면 길어지고 RLS가 겹쳐 느려지므로 security definer로 한 번에 센다.
create function owns_request(p_request_id uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select app_role() = 'general'
    and exists (select 1 from requests where id = p_request_id and owner_id = auth.uid());
$$;
create function owns_mail(p_mail_id uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select app_role() = 'general'
    and exists (select 1 from requests where mail_message_id = p_mail_id and owner_id = auth.uid());
$$;
create function owns_order(p_order_id uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select app_role() = 'general'
    and exists (select 1 from orders o join requests r on r.id = o.request_id
                where o.id = p_order_id and r.owner_id = auth.uid());
$$;
create function owns_order_version(p_version_id uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select app_role() = 'general'
    and exists (select 1 from order_versions v join orders o on o.id = v.order_id
                join requests r on r.id = o.request_id
                where v.id = p_version_id and r.owner_id = auth.uid());
$$;
revoke all on function owns_request(uuid), owns_mail(uuid), owns_order(uuid), owns_order_version(uuid) from public, anon;
grant execute on function owns_request(uuid), owns_mail(uuid), owns_order(uuid), owns_order_version(uuid)
  to authenticated, service_role;

-- 3번(rls)의 "일반과 관리자가 모두 읽는다" 정책을 본인 것만 읽도록 바꾼다.
-- 관리자 열람 범위는 미결정(IA 남은 질문 (2))이라, 집계와 요청 기록에 필요한 requests·request_events만 읽게 남기고
-- 메일 본문·추출·주문·합의는 관리자에게서 거둔다. 팀이 정하면 이 파일 아래쪽 정책만 고친다.
drop policy mail_messages_read on mail_messages;
drop policy mail_attachments_read on mail_attachments;
drop policy requests_read on requests;
drop policy request_events_read on request_events;
drop policy extractions_read on extractions;
drop policy request_lines_read on request_lines;
drop policy request_lines_general_write on request_lines;
drop policy orders_read on orders;
drop policy order_versions_read on order_versions;
drop policy order_items_read on order_items;
drop policy outbound_mails_read on outbound_mails;
drop policy agreements_read on agreements;

create policy requests_read on requests for select to authenticated
  using ((app_role() = 'general' and owner_id = auth.uid()) or app_role() = 'admin');
create policy request_events_read on request_events for select to authenticated
  using (owns_request(request_id) or app_role() = 'admin');
create policy mail_messages_read on mail_messages for select to authenticated using (owns_mail(id));
create policy mail_attachments_read on mail_attachments for select to authenticated using (owns_mail(mail_message_id));
create policy extractions_read on extractions for select to authenticated using (owns_request(request_id));
create policy request_lines_read on request_lines for select to authenticated using (owns_request(request_id));
create policy request_lines_owner_write on request_lines for all to authenticated
  using (owns_request(request_id)) with check (owns_request(request_id));
create policy orders_read on orders for select to authenticated using (owns_order(id));
create policy order_versions_read on order_versions for select to authenticated using (owns_order(order_id));
create policy order_items_read on order_items for select to authenticated using (owns_order_version(order_version_id));
create policy outbound_mails_read on outbound_mails for select to authenticated using (owns_request(request_id));
create policy agreements_read on agreements for select to authenticated
  using (app_role() = 'general' and recorded_by = auth.uid());

-- 소유자는 바꿀 수 없고, 상태 변경은 소유자 본인(또는 서버)만 한다. transition_request 본문을 다시 쓰지 않고 트리거로 막는다.
create function guard_request_owner() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.owner_id is distinct from old.owner_id then
    raise exception 'forbidden: 접수 건의 담당자는 바꿀 수 없습니다.' using errcode = '42501';
  end if;
  if new.status is distinct from old.status and auth.uid() is not null and auth.uid() is distinct from old.owner_id then
    raise exception 'forbidden: 다른 담당자의 접수 건은 처리할 수 없습니다.' using errcode = '42501';
  end if;
  return new;
end;
$$;
create trigger requests_guard_owner before update on requests
  for each row execute function guard_request_owner();

-- 같은 주문의 버전은 같은 담당자의 요청이 만든 것이어야 한다(주문 수정이 다른 담당자의 접수 건으로 새는 것을 막는다).
create function guard_order_version_owner() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select owner_id from requests where id = new.from_request_id)
     is distinct from
     (select r.owner_id from orders o join requests r on r.id = o.request_id where o.id = new.order_id) then
    raise exception 'forbidden: 다른 담당자의 접수 건으로 주문을 바꿀 수 없습니다.' using errcode = '42501';
  end if;
  return new;
end;
$$;
create trigger order_versions_guard_owner before insert on order_versions
  for each row execute function guard_order_version_owner();

-- 합의 사실: 담당자마다 따로 유효한 한 줄을 갖는다. 대체는 본인 것만 한다.
drop index agreements_one_current_idx;
create unique index agreements_one_current_idx on agreements
  (recorded_by, customer_id, coalesce(product_id, '00000000-0000-0000-0000-000000000000'::uuid), kind)
  where state = 'current';

create or replace function record_agreement(
  p_customer_id uuid, p_product_id uuid, p_kind agreement_kind,
  p_value_number numeric, p_value_date date, p_unit text, p_currency text,
  p_summary text, p_effective_from date, p_source_mail_id uuid,
  p_request_id uuid default null, p_evidence jsonb default '{}'
) returns agreements
language plpgsql security definer set search_path = public as $$
declare
  v_uid uuid := auth.uid();
  v_new uuid := gen_random_uuid();
  v_row agreements;
begin
  if v_uid is null or app_role() is distinct from 'general' then
    raise exception 'forbidden: 합의 사실은 담당자(일반)만 기록할 수 있습니다.' using errcode = '42501';
  end if;
  if p_request_id is not null and not owns_request(p_request_id) then
    raise exception 'forbidden: 본인의 접수 건에서만 합의 사실을 기록할 수 있습니다.' using errcode = '42501';
  end if;

  update agreements set state = 'superseded', superseded_by = v_new
  where state = 'current' and recorded_by = v_uid and customer_id = p_customer_id and kind = p_kind
    and product_id is not distinct from p_product_id;

  insert into agreements (id, customer_id, product_id, kind, value_number, value_date, unit, currency, summary,
                          effective_from, source_mail_id, request_id, evidence, recorded_by)
  values (v_new, p_customer_id, p_product_id, p_kind, p_value_number, p_value_date, p_unit, p_currency, p_summary,
          p_effective_from, p_source_mail_id, p_request_id, coalesce(p_evidence, '{}'), v_uid)
  returning * into v_row;
  return v_row;
end;
$$;

revoke all on function guard_request_owner(), guard_order_version_owner() from public, anon, authenticated;

-- 접수 함수(13번 이전의 12번 add_request)가 담당자를 받는다. p_request.owner_id가 없거나 회원이 아니면 접수하지 않는다.
-- 서버 키로 부르므로 접수하는 사람(업로드한 사람, Gmail을 연결한 사람)의 id를 어댑터가 넘겨야 한다.
create or replace function add_request(p_request jsonb) returns requests
language plpgsql security definer set search_path = public as $$
declare
  v_row requests;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 요청을 접수할 수 있습니다.' using errcode = '42501';
  end if;

  insert into mail_messages (id, message_id, source, from_address, subject, in_reply_to, body_text, raw_path, received_at, created_at)
  values ((p_request ->> 'mail_id')::uuid, p_request ->> 'message_id', (p_request ->> 'source')::mail_source,
          p_request ->> 'from_address', p_request ->> 'subject', p_request ->> 'in_reply_to',
          coalesce(p_request ->> 'body_text', ''), p_request ->> 'raw_path',
          (p_request ->> 'received_at')::timestamptz, (p_request ->> 'accepted_at')::timestamptz);

  insert into requests (id, mail_message_id, owner_id, status, ai_stage, created_at)
  values ((p_request ->> 'request_id')::uuid, (p_request ->> 'mail_id')::uuid, (p_request ->> 'owner_id')::uuid,
          (p_request ->> 'status')::request_status, (p_request ->> 'ai_stage')::ai_stage,
          (p_request ->> 'accepted_at')::timestamptz)
  returning * into v_row;
  return v_row;
exception
  when unique_violation then raise exception 'duplicate_message: 같은 메일이 이미 접수되어 있습니다.' using errcode = '23505';
  when foreign_key_violation then raise exception 'invalid_reference: 접수하는 담당자를 찾을 수 없습니다.' using errcode = '23503';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow then
    raise exception 'invalid_input: 접수 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;
