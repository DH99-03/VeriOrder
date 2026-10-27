-- 행 단위 보안(RLS). 기준: docs/ERD-rules.md 6절.
-- 쓰기는 서버 함수(서버 키)가 하고 화면(로그인 사용자)은 읽기 위주다. 정책이 없는 동작은 거부된다.
-- 경영(executive)은 표를 직접 읽지 못하고 market_readings와 읽기 전용 뷰만 본다(FR-028).

-- 브라우저의 공개 키(anon)로는 어떤 표에도 닿지 못하게 한다.
revoke all on all tables in schema public from anon;
-- 토큰 표는 로그인 사용자도 못 읽는다(서버 키만).
revoke all on mail_connection_secrets from authenticated;
-- 서버만 쓰는 표는 로그인 사용자의 쓰기 권한 자체를 회수한다(정책과 이중으로 막는다).
revoke insert, update, delete on
  mail_messages, mail_attachments, requests, request_events, extractions,
  orders, order_versions, order_items, outbound_mails, market_readings
from authenticated;

do $$
declare
  t text;
begin
  foreach t in array array[
    'profiles', 'company_settings', 'customers', 'customer_senders', 'products', 'product_aliases',
    'product_units', 'product_market_map', 'mail_connections', 'mail_connection_secrets', 'mail_messages',
    'mail_attachments', 'requests', 'request_events', 'extractions', 'request_lines', 'orders',
    'order_versions', 'order_items', 'market_readings', 'outbound_mails'
  ] loop
    execute format('alter table %I enable row level security', t);
  end loop;

  -- 일반(영업지원팀)과 관리자(점검용)는 업무 표를 읽는다.
  foreach t in array array[
    'company_settings', 'customers', 'customer_senders', 'products', 'product_aliases', 'product_units',
    'product_market_map', 'mail_messages', 'mail_attachments', 'requests', 'request_events', 'extractions',
    'request_lines', 'orders', 'order_versions', 'order_items', 'outbound_mails'
  ] loop
    execute format(
      'create policy %I on %I for select to authenticated using (app_role() in (''general'', ''admin''))',
      t || '_read', t);
  end loop;

  -- 일반은 기준 자료를 직접 입력한다(F10).
  foreach t in array array[
    'customers', 'customer_senders', 'products', 'product_aliases', 'product_units', 'product_market_map'
  ] loop
    execute format(
      'create policy %I on %I for all to authenticated using (app_role() = ''general'') with check (app_role() = ''general'')',
      t || '_general_write', t);
  end loop;
end;
$$;

-- 회원: 본인 읽기, 관리자는 전체 읽기와 역할 변경
create policy profiles_read on profiles for select to authenticated
  using (id = auth.uid() or app_role() = 'admin');
create policy profiles_admin_update on profiles for update to authenticated
  using (app_role() = 'admin') with check (app_role() = 'admin');

-- 회사 설정은 일반만 고친다
create policy company_settings_general_update on company_settings for update to authenticated
  using (app_role() = 'general') with check (app_role() = 'general');

-- 담당자가 확인 화면에서 고친 줄
create policy request_lines_general_write on request_lines for all to authenticated
  using (app_role() = 'general') with check (app_role() = 'general');

-- 메일 연결: 일반은 본인 연결만 읽고 해제한다(연결 만들기는 토큰을 다루므로 서버가 한다). 관리자는 점검용 읽기.
create policy mail_connections_read on mail_connections for select to authenticated
  using ((app_role() = 'general' and profile_id = auth.uid()) or app_role() = 'admin');
create policy mail_connections_disconnect on mail_connections for delete to authenticated
  using (app_role() = 'general' and profile_id = auth.uid());

-- 시세·환율은 로그인한 모든 역할이 읽는다(서버만 쓴다)
create policy market_readings_read on market_readings for select to authenticated
  using (app_role() is not null);
