-- 표와 제약. 기준: docs/ERD.md, docs/ERD-rules.md 7절. 적용한 뒤에는 고치지 않고 새 파일로 더한다.
-- 상태 값은 영어 코드로 저장하고 화면에서 한국어로 보인다.

create type user_role as enum ('general', 'admin', 'executive');
create type actor_role as enum ('general', 'admin', 'executive', 'system');
create type request_status as enum ('requested', 'approved', 'rejected', 'processing', 'done');
create type ai_stage as enum ('classified', 'extracted', 'needs_review', 'awaiting_reply');
create type mail_source as enum ('upload', 'gmail');
create type connection_status as enum ('connected', 'expired', 'revoked');
create type extraction_status as enum ('ok', 'failed');
create type version_state as enum ('current', 'superseded');
create type reading_status as enum ('read', 'empty', 'failed');
create type outbound_kind as enum ('question', 'reply');
create type outbound_status as enum ('pending', 'approved', 'sent', 'failed', 'rejected');

-- 사람 (Supabase 로그인 사용자와 같은 id)
create table profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  name text,
  role user_role not null default 'general',
  created_at timestamptz not null default now()
);

-- 회사 설정과 기준 자료. 값이 정해지지 않은 칸은 null(미설정)로 둔다.
create table company_settings (
  id int primary key check (id = 1),
  tolerance_pct numeric check (tolerance_pct >= 0),
  baseline_days int check (baseline_days > 0),
  market_adapter text,
  updated_by uuid references profiles (id),
  updated_at timestamptz not null default now()
);
insert into company_settings (id) values (1);

create table customers (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  currency text not null default 'KRW',
  delivery_address text,
  order_format text check (order_format in ('body', 'xlsx', 'pdf'))
);

-- 발신 주소가 정확히 일치할 때만 거래처로 식별한다(FR-006)
create table customer_senders (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references customers (id) on delete cascade,
  address text not null unique
);

create table products (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  category text,
  base_unit text not null,
  contract_price numeric check (contract_price >= 0)
);

create table product_aliases (
  id uuid primary key default gen_random_uuid(),
  product_id uuid not null references products (id) on delete cascade,
  alias text not null unique
);

create table product_units (
  id uuid primary key default gen_random_uuid(),
  product_id uuid not null references products (id) on delete cascade,
  unit text not null,
  factor numeric not null check (factor > 0), -- 0으로 곱하면 환산이 무의미해 ERD의 "0 이상"보다 엄격하게 둔다
  unique (product_id, unit)
);

create table product_market_map (
  id uuid primary key default gen_random_uuid(),
  product_id uuid not null references products (id) on delete cascade,
  source text not null,
  item_code text not null,
  market_unit text not null,
  factor_to_base numeric not null check (factor_to_base > 0),
  unique (product_id, source, item_code)
);

-- 메일 연결과 원문
create table mail_connections (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references profiles (id) on delete cascade,
  provider text not null default 'gmail' check (provider = 'gmail'),
  account_email text not null,
  status connection_status not null default 'connected',
  history_id text,
  connected_at timestamptz not null default now(),
  last_checked_at timestamptz
);

-- 서버만 읽는다. 암호화 방식은 미결정(ERD-rules 9절 3번)
create table mail_connection_secrets (
  connection_id uuid primary key references mail_connections (id) on delete cascade,
  refresh_token_encrypted text not null
);

create table mail_messages (
  id uuid primary key default gen_random_uuid(),
  message_id text not null unique, -- '<'와 '>'를 뗀 형태
  source mail_source not null,
  connection_id uuid references mail_connections (id) on delete set null,
  from_address text not null,
  subject text,
  in_reply_to text,
  body_text text not null default '',
  raw_path text,
  received_at timestamptz, -- 메일 Date 헤더. 없거나 읽을 수 없으면 null
  created_at timestamptz not null default now()
);

create table mail_attachments (
  id uuid primary key default gen_random_uuid(),
  mail_message_id uuid not null references mail_messages (id) on delete cascade,
  filename text not null,
  mime_type text,
  size_bytes int check (size_bytes >= 0),
  storage_path text,
  readable boolean not null default true
);

-- 요청 카드 = 주문 메일 한 통
create table requests (
  id uuid primary key default gen_random_uuid(),
  mail_message_id uuid not null unique references mail_messages (id),
  customer_id uuid references customers (id),
  status request_status not null default 'requested',
  ai_stage ai_stage not null default 'classified', -- 요청 상태와 별도 칸(FR-023)
  approved_by uuid references profiles (id),
  reject_reason text,
  failure_reason text,
  header jsonb, -- { po_number, ship_to, desired_date, currency } 각 { value, source, ambiguous }
  header_edited_by uuid references profiles (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint reject_needs_reason check (status <> 'rejected' or length(btrim(coalesce(reject_reason, ''))) > 0)
);
create index requests_status_created_idx on requests (status, created_at);

create table request_events (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references requests (id),
  from_status request_status, -- 처음 접수는 null
  to_status request_status not null,
  actor_id uuid references profiles (id), -- 시스템이 바꾸면 null
  actor_role actor_role not null,
  reason text,
  detail jsonb,
  created_at timestamptz not null default now()
);
create index request_events_request_idx on request_events (request_id, created_at);

create table extractions (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references requests (id),
  raw_json jsonb not null, -- 추출 JSON을 형식 그대로. 지우거나 고치지 않는다
  model text,
  status extraction_status not null,
  created_at timestamptz not null default now()
);

create table request_lines (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references requests (id),
  line_no int not null check (line_no >= 1),
  raw_name text not null,
  quantity numeric check (quantity >= 0),
  unit_price numeric check (unit_price >= 0),
  unit text,
  product_id uuid references products (id),
  evidence jsonb not null default '{}',
  ambiguous_fields text[] not null default '{}',
  edited_by uuid references profiles (id),
  unique (request_id, line_no)
);

-- 주문
create table orders (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null unique references requests (id),
  order_no text not null unique,
  idempotency_key text not null unique,
  customer_id uuid not null references customers (id),
  po_number text,
  ship_to text,
  desired_date date,
  currency text not null default 'KRW',
  current_version int not null default 1
);

create table order_versions (
  id uuid primary key default gen_random_uuid(),
  order_id uuid not null references orders (id),
  version int not null check (version >= 1),
  state version_state not null default 'current',
  from_request_id uuid not null references requests (id),
  created_at timestamptz not null default now(),
  unique (order_id, version)
);
-- 한 주문에서 유효한 버전은 하나뿐이다. 대체된 버전은 지우지 않는다(FR-014)
create unique index order_versions_one_current_idx on order_versions (order_id) where state = 'current';

create table order_items (
  id uuid primary key default gen_random_uuid(),
  order_version_id uuid not null references order_versions (id),
  product_id uuid not null references products (id),
  quantity numeric not null check (quantity >= 0),
  unit text not null,
  base_quantity numeric not null check (base_quantity >= 0), -- 환산은 코드가 한다
  unit_price numeric check (unit_price >= 0),
  unit_price_krw numeric check (unit_price_krw >= 0),
  fx_rate numeric check (fx_rate > 0),
  fx_as_of date,
  checks jsonb not null default '{}'
);

-- 시세·환율. 못 읽음·내용 없음도 줄로 남긴다(FR-034)
create table market_readings (
  id uuid primary key default gen_random_uuid(),
  source text not null,
  item_code text not null,
  value numeric,
  unit text not null,
  as_of date not null, -- 기준일. 요청한 날짜와 다를 수 있어 fetched_at과 따로 둔다
  fetched_at timestamptz not null default now(),
  status reading_status not null,
  raw jsonb,
  unique (source, item_code, as_of),
  constraint read_needs_value check (status <> 'read' or value is not null)
);
create index market_readings_latest_idx on market_readings (source, item_code, as_of desc);

-- 승인 대기 메일. 승인 전에는 발송 0건(SC-007)
create table outbound_mails (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references requests (id),
  kind outbound_kind not null,
  to_address text not null,
  subject text,
  body text not null,
  created_by text not null, -- 'ai', 'chatbot' 또는 사람 id
  status outbound_status not null default 'pending',
  approved_by uuid references profiles (id),
  approved_at timestamptz,
  sent_at timestamptz,
  failure_reason text
);
