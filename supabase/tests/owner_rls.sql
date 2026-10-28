-- 개별 접수함 규칙 시험. 마이그레이션 …000014이 적용된 DB에서 돌린다.
-- 끝에서 일부러 오류를 내서 모든 시험 자료를 되돌린다(DB에 남지 않는다). 결과는 오류 메시지의 RESULT 줄에 나온다.
-- 기대값: 접수=허용 담당자없는접수=막힘 A보는요청=2 A보는메일=2 A보는추출=1 A가B건승인=막힘 A가A건승인=허용 A합의=기록 A가B건합의=막힘
--        소유자변경=막힘 B보는요청=1 B보는합의=0 관리자요청=3 관리자기록=4 관리자메일=0 관리자합의=0
do $t$
declare
  a uuid := gen_random_uuid(); b uuid := gen_random_uuid(); ad uuid := gen_random_uuid();
  c uuid := gen_random_uuid(); m1 uuid := gen_random_uuid(); m2 uuid := gen_random_uuid();
  r1 uuid := gen_random_uuid(); r2 uuid := gen_random_uuid();
  n int; res text := ''; msg text;
begin
  insert into auth.users (id, email, instance_id, aud, role) values
    (a, 'a@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (b, 'b@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (ad, 'ad@x.test', gen_random_uuid(), 'authenticated', 'authenticated');
  update profiles set role = 'admin' where id = ad;
  insert into customers (id, name) values (c, '시험 거래처');
  insert into mail_messages (id, message_id, source, from_address) values (m1, 'm1', 'upload', 'x@y'), (m2, 'm2', 'upload', 'x@y');
  insert into requests (id, mail_message_id, owner_id) values (r1, m1, a), (r2, m2, b);
  insert into extractions (request_id, raw_json, status) values (r1, '{}', 'ok'), (r2, '{}', 'ok');

  perform add_request(jsonb_build_object('request_id', gen_random_uuid(), 'mail_id', gen_random_uuid(), 'message_id', 'm3',
    'source', 'upload', 'from_address', 'x@y', 'accepted_at', now(), 'status', 'requested', 'ai_stage', 'classified', 'owner_id', a));
  res := res || ' 접수=허용';
  begin
    perform add_request(jsonb_build_object('request_id', gen_random_uuid(), 'mail_id', gen_random_uuid(), 'message_id', 'm4',
      'source', 'upload', 'from_address', 'x@y', 'accepted_at', now(), 'status', 'requested', 'ai_stage', 'classified'));
    res := res || ' 담당자없는접수=허용(실패)';
  exception when others then res := res || ' 담당자없는접수=막힘'; end;

  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  select count(*) into n from requests; res := res || ' A보는요청=' || n;
  select count(*) into n from mail_messages; res := res || ' A보는메일=' || n;
  select count(*) into n from extractions; res := res || ' A보는추출=' || n;
  begin perform transition_request(r2, 'approved'); res := res || ' A가B건승인=허용(실패)';
  exception when others then res := res || ' A가B건승인=막힘'; end;
  perform transition_request(r1, 'approved'); res := res || ' A가A건승인=허용';
  perform record_agreement(c, null, 'other', null, null, null, null, '시험 합의', null, m1, r1);
  res := res || ' A합의=기록';
  begin perform record_agreement(c, null, 'other', null, null, null, null, 'B건', null, m2, r2); res := res || ' A가B건합의=허용(실패)';
  exception when others then res := res || ' A가B건합의=막힘'; end;
  begin update requests set owner_id = a where id = r1; res := res || ' 소유자변경=허용(실패)';
  exception when others then res := res || ' 소유자변경=막힘'; end;

  perform set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  select count(*) into n from requests; res := res || ' B보는요청=' || n;
  select count(*) into n from agreements; res := res || ' B보는합의=' || n;

  perform set_config('request.jwt.claims', json_build_object('sub', ad, 'role', 'authenticated')::text, true);
  select count(*) into n from requests; res := res || ' 관리자요청=' || n;
  select count(*) into n from request_events; res := res || ' 관리자기록=' || n;
  select count(*) into n from mail_messages; res := res || ' 관리자메일=' || n;
  select count(*) into n from agreements; res := res || ' 관리자합의=' || n;
  raise exception 'RESULT:%', res;
end;
$t$;
