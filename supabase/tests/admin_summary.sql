-- 관리자 요청 집계 뷰(admin_request_summary) 시험. 마이그레이션 …000018 이후의 DB에서 돌린다.
-- 끝에서 일부러 오류를 내서 모든 시험 자료를 되돌린다(DB에 남지 않는다). 결과는 오류 메시지의 RESULT 줄에 나온다.
-- 기대값(B는 시험 전 DB 전체 요청 수. 시험 자료는 5건: requested 2, approved 1, rejected 1, processing 1):
--   관리자: 합계=B+5 합산=합계 기타=0 오늘>=5 (상태별 숫자를 더하면 합계와 같다)
--   일반(시험 요청 5건의 주인): 합계=5 합산=5
--   경영: 합계=0
--   로그인 없음(anon): 읽기=막힘
--   쓰기(관리자도): 막힘
do $t$
declare
  a uuid := gen_random_uuid(); e uuid := gen_random_uuid(); ad uuid := gen_random_uuid();
  m uuid[] := array[gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid()];
  states text[] := array['requested', 'requested', 'approved', 'rejected', 'processing'];
  base int; res text := ''; s record; i int;
begin
  insert into auth.users (id, email, instance_id, aud, role) values
    (a, 'a@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (e, 'e@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (ad, 'ad@x.test', gen_random_uuid(), 'authenticated', 'authenticated');
  update profiles set role = 'executive' where id = e;
  update profiles set role = 'admin' where id = ad;
  select count(*) into base from requests;

  for i in 1..5 loop
    insert into mail_messages (id, message_id, source, from_address) values (m[i], 'as-m' || i, 'upload', 'x@y');
    -- 반려는 사유가 있어야 저장된다(reject_needs_reason)
    insert into requests (id, mail_message_id, owner_id, status, reject_reason)
      values (gen_random_uuid(), m[i], a, states[i]::request_status, case when states[i] = 'rejected' then '시험 사유' end);
  end loop;

  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', ad, 'role', 'authenticated')::text, true);
  select * into s from admin_request_summary;
  res := res || format(' 관리자:합계=%s(기대 %s) 합산=%s 기타=%s 오늘=%s',
    s.total, base + 5, s.requested + s.approved + s.rejected + s.processing + s.done + s.other, s.other, s.today);
  begin insert into admin_request_summary (total) values (1); res := res || ' 관리자쓰기=허용(실패)';
  exception when others then res := res || ' 관리자쓰기=막힘'; end;

  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  select * into s from admin_request_summary;
  res := res || format(' | 일반:합계=%s 합산=%s', s.total, s.requested + s.approved + s.rejected + s.processing + s.done + s.other);

  perform set_config('request.jwt.claims', json_build_object('sub', e, 'role', 'authenticated')::text, true);
  select * into s from admin_request_summary;
  res := res || format(' | 경영:합계=%s', s.total);

  reset role;
  set local role anon;
  begin perform 1 from admin_request_summary; res := res || ' | anon읽기=허용(실패)';
  exception when others then res := res || ' | anon읽기=막힘'; end;

  reset role;
  raise exception 'RESULT:%', res;
end;
$t$;
