-- 합의 사실(예: 단가 인상 합의) 표. 기준: uj-checklist B-13, FR-014(대체됨), FR-030(챗봇은 저장값과 근거 메일로 답한다).
-- 담당자가 근거 메일을 보고 확인한 값만 들어간다. AI·챗봇은 기록하지 못한다(CLAUDE.md 6-3).
-- 값이 바뀌면 이전 줄은 지우지 않고 '대체됨'으로 남긴다(주문 버전과 같은 방식).

create type agreement_kind as enum ('unit_price', 'quantity', 'delivery_date', 'other');

create table agreements (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references customers (id),
  product_id uuid references products (id), -- 상품과 무관한 합의(납기 조건 등)는 null
  kind agreement_kind not null,
  value_number numeric check (value_number >= 0), -- 단가·수량
  value_date date, -- 납기 등
  unit text,
  currency text,
  summary text not null check (length(btrim(summary)) > 0), -- 담당자가 쓴 한 줄 설명
  effective_from date,
  state version_state not null default 'current',
  superseded_by uuid references agreements (id) deferrable initially deferred,
  source_mail_id uuid not null references mail_messages (id), -- 챗봇 답의 근거 메일 링크
  request_id uuid references requests (id),
  evidence jsonb not null default '{}', -- 메일 안의 근거 위치 {source, location}
  recorded_by uuid not null references profiles (id),
  created_at timestamptz not null default now(),
  constraint agreement_has_value check (kind = 'other' or value_number is not null or value_date is not null),
  constraint superseded_has_successor check ((state = 'superseded') = (superseded_by is not null))
);

-- 거래처·상품·종류마다 유효한 합의는 하나뿐이다
create unique index agreements_one_current_idx on agreements
  (customer_id, coalesce(product_id, '00000000-0000-0000-0000-000000000000'::uuid), kind)
  where state = 'current';
create index agreements_lookup_idx on agreements (customer_id, product_id, kind, created_at desc);

-- 값은 고치거나 지울 수 없고, 대체될 때 state와 superseded_by만 바뀐다.
create function guard_agreement_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'append_only: 합의 사실은 지울 수 없습니다.';
  end if;
  if (to_jsonb(new) - 'state' - 'superseded_by') <> (to_jsonb(old) - 'state' - 'superseded_by') then
    raise exception 'append_only: 합의 사실의 값은 고칠 수 없습니다. 새 합의로 대체해 주세요.';
  end if;
  if old.state = 'superseded' and new.state <> 'superseded' then
    raise exception 'append_only: 대체된 합의는 다시 유효로 돌릴 수 없습니다.';
  end if;
  return new;
end;
$$;

create trigger agreements_guard
  before update or delete on agreements
  for each row execute function guard_agreement_change();

-- 일반(담당자)만 기록한다. 같은 거래처·상품·종류의 유효한 합의가 있으면 '대체됨'으로 바꾸고 새 줄을 더한다.
create function record_agreement(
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

  update agreements set state = 'superseded', superseded_by = v_new
  where state = 'current' and customer_id = p_customer_id and kind = p_kind
    and product_id is not distinct from p_product_id;

  insert into agreements (id, customer_id, product_id, kind, value_number, value_date, unit, currency, summary,
                          effective_from, source_mail_id, request_id, evidence, recorded_by)
  values (v_new, p_customer_id, p_product_id, p_kind, p_value_number, p_value_date, p_unit, p_currency, p_summary,
          p_effective_from, p_source_mail_id, p_request_id, coalesce(p_evidence, '{}'), v_uid)
  returning * into v_row;
  return v_row;
end;
$$;

revoke all on function record_agreement(uuid, uuid, agreement_kind, numeric, date, text, text, text, date, uuid, uuid, jsonb)
  from public, anon;
grant execute on function record_agreement(uuid, uuid, agreement_kind, numeric, date, text, text, text, date, uuid, uuid, jsonb)
  to authenticated;

-- 읽기: 일반(담당자)과 관리자(점검용). 쓰기는 위 함수만. 챗봇은 서버가 이 표를 읽어 답한다.
alter table agreements enable row level security;
create policy agreements_read on agreements for select to authenticated
  using (app_role() in ('general', 'admin'));
revoke all on agreements from anon;
revoke insert, update, delete on agreements from authenticated;
