-- 사용자별 Gmail 연결 시험. 마이그레이션 …000015가 적용된 DB에서 돌린다.
-- 끝에서 일부러 오류를 내서 모든 시험 자료를 되돌린다(DB에 남지 않는다). 결과는 오류 메시지의 RESULT 줄에 나온다.
-- 기대값: 연결=1 목록=1 열쇠복호화=맞음 다시연결줄수=1 열쇠교체=맞음 목록열쇠읽기=막힘 expired뒤목록=0 평문노출=없음
do $t$
declare
  a uuid := gen_random_uuid();
  conn uuid; again uuid; n int; tok text; res text := '';
begin
  insert into auth.users (id, email, instance_id, aud, role) values (a, 'a@x.test', gen_random_uuid(), 'authenticated', 'authenticated');

  conn := save_mail_connection(a, 'Demo@X.test', 'token-one');
  select count(*) into n from mail_connections where profile_id = a;
  res := res || ' 연결=' || n;

  select count(*) into n from list_pollable_mail_connections() where profile_id = a;
  res := res || ' 목록=' || n;
  select refresh_token into tok from list_pollable_mail_connections() where profile_id = a;
  res := res || ' 열쇠복호화=' || case when tok = 'token-one' then '맞음' else '틀림' end;

  again := save_mail_connection(a, 'demo@x.test', 'token-two');
  select count(*) into n from mail_connections where profile_id = a;
  res := res || ' 다시연결줄수=' || n || (case when again = conn then '' else '(id 달라짐)' end);
  select refresh_token into tok from list_pollable_mail_connections() where profile_id = a;
  res := res || ' 열쇠교체=' || case when tok = 'token-two' then '맞음' else '틀림' end;

  -- 저장 표에는 열쇠가 아니라 Vault id만 있어야 한다
  select count(*) into n from mail_connection_secrets where refresh_token_encrypted in ('token-one', 'token-two');
  res := res || ' 평문노출=' || case when n = 0 then '없음' else '있음(실패)' end;

  -- 사용자 토큰으로는 부를 수 없다
  perform set_config('request.jwt.claim.sub', a::text, true);
  begin
    perform * from list_pollable_mail_connections();
    res := res || ' 목록열쇠읽기=허용(실패)';
  exception when others then res := res || ' 목록열쇠읽기=막힘'; end;
  perform set_config('request.jwt.claim.sub', '', true);

  perform mark_mail_connection(conn, 'expired', now());
  select count(*) into n from list_pollable_mail_connections() where profile_id = a;
  res := res || ' expired뒤목록=' || n;

  raise exception 'RESULT:%', res;
end
$t$;
