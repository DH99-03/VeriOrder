-- 화면이 읽는 표의 "내 것만 보이는지" 시험. 마이그레이션 …000014 이후의 DB에서 돌린다(owner_rls.sql이 덮지 않는 표와 역할).
-- 끝에서 일부러 오류를 내서 모든 시험 자료를 되돌린다(DB에 남지 않는다). 결과는 오류 메시지의 RESULT 줄에 나온다.
-- 기대값(역할마다 같은 표 9개를 센다: 요청 메일 첨부 줄 주문 버전 품목 발송 기록):
--   A: 요청=1 메일=1 첨부=1 줄=1 주문=1 버전=1 품목=1 발송=1 기록=1, B건줄수정=막힘 B건줄추가=막힘 B건발송수정=막힘 B건주문수정=막힘
--   B: 위와 같은 9개가 모두 1
--   경영: 9개가 모두 0, 고객기준자료=0
--   관리자: 요청=DB 전체(시험 자료 2건 + 이미 있는 접수 건 수) 기록=요청과 같은 수, 나머지(메일 첨부 줄 주문 버전 품목 발송)=0
--   (2026-10-28 개발 DB 실행 결과: 요청=15 기록=15는 기존 13건 + 시험 2건)
--   로그인 없음(anon): 요청읽기=막힘
do $t$
declare
  a uuid := gen_random_uuid(); b uuid := gen_random_uuid(); e uuid := gen_random_uuid(); ad uuid := gen_random_uuid();
  c uuid := gen_random_uuid(); p uuid := gen_random_uuid();
  m1 uuid := gen_random_uuid(); m2 uuid := gen_random_uuid();
  r1 uuid := gen_random_uuid(); r2 uuid := gen_random_uuid();
  o1 uuid := gen_random_uuid(); o2 uuid := gen_random_uuid();
  v1 uuid := gen_random_uuid(); v2 uuid := gen_random_uuid();
  res text := ''; n int;
begin
  insert into auth.users (id, email, instance_id, aud, role) values
    (a, 'a@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (b, 'b@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (e, 'e@x.test', gen_random_uuid(), 'authenticated', 'authenticated'),
    (ad, 'ad@x.test', gen_random_uuid(), 'authenticated', 'authenticated');
  update profiles set role = 'executive' where id = e;
  update profiles set role = 'admin' where id = ad;
  insert into customers (id, name) values (c, '시험 거래처');
  insert into products (id, name, base_unit) values (p, '시험 양파', 'kg');
  insert into mail_messages (id, message_id, source, from_address) values (m1, 'sr-m1', 'upload', 'x@y'), (m2, 'sr-m2', 'upload', 'x@y');
  insert into requests (id, mail_message_id, owner_id) values (r1, m1, a), (r2, m2, b);
  insert into mail_attachments (mail_message_id, filename) values (m1, 'a.pdf'), (m2, 'b.pdf');
  insert into request_lines (request_id, line_no, raw_name) values (r1, 1, '양파'), (r2, 1, '양파');
  insert into orders (id, request_id, order_no, idempotency_key, customer_id) values (o1, r1, 'SR-1', 'sr-k1', c), (o2, r2, 'SR-2', 'sr-k2', c);
  insert into order_versions (id, order_id, version, from_request_id, header) values (v1, o1, 1, r1, '{}'), (v2, o2, 1, r2, '{}');
  insert into order_items (order_version_id, product_id, quantity, unit, base_quantity, line_no) values (v1, p, 1, 'kg', 1, 1), (v2, p, 1, 'kg', 1, 1);
  insert into outbound_mails (request_id, kind, to_address, body, created_by) values (r1, 'question', 'x@y', '질문', a), (r2, 'question', 'x@y', '질문', b);

  -- 일반 A
  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  res := res || ' A:' || (select format('요청=%s 메일=%s 첨부=%s 줄=%s 주문=%s 버전=%s 품목=%s 발송=%s 기록=%s',
    (select count(*) from requests), (select count(*) from mail_messages), (select count(*) from mail_attachments),
    (select count(*) from request_lines), (select count(*) from orders), (select count(*) from order_versions),
    (select count(*) from order_items), (select count(*) from outbound_mails), (select count(*) from request_events)));
  update request_lines set raw_name = '침범' where request_id = r2; get diagnostics n = row_count;
  res := res || case when n = 0 then ' B건줄수정=막힘' else ' B건줄수정=허용(실패)' end;
  begin insert into request_lines (request_id, line_no, raw_name) values (r2, 2, '침범'); res := res || ' B건줄추가=허용(실패)';
  exception when others then res := res || ' B건줄추가=막힘'; end;
  begin update outbound_mails set status = 'approved' where request_id = r2; get diagnostics n = row_count;
    res := res || case when n = 0 then ' B건발송수정=막힘' else ' B건발송수정=허용(실패)' end;
  exception when others then res := res || ' B건발송수정=막힘'; end;
  begin update orders set po_number = '침범' where id = o2; get diagnostics n = row_count;
    res := res || case when n = 0 then ' B건주문수정=막힘' else ' B건주문수정=허용(실패)' end;
  exception when others then res := res || ' B건주문수정=막힘'; end;

  -- 일반 B
  perform set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  res := res || ' | B:' || (select format('요청=%s 메일=%s 첨부=%s 줄=%s 주문=%s 버전=%s 품목=%s 발송=%s 기록=%s',
    (select count(*) from requests), (select count(*) from mail_messages), (select count(*) from mail_attachments),
    (select count(*) from request_lines), (select count(*) from orders), (select count(*) from order_versions),
    (select count(*) from order_items), (select count(*) from outbound_mails), (select count(*) from request_events)));

  -- 경영(읽기 전용): 업무 표는 아무것도 못 본다. 분석 화면은 단가 카드 뷰만 쓴다(price_card_view.sql이 시험)
  perform set_config('request.jwt.claims', json_build_object('sub', e, 'role', 'authenticated')::text, true);
  res := res || ' | 경영:' || (select format('요청=%s 메일=%s 첨부=%s 줄=%s 주문=%s 버전=%s 품목=%s 발송=%s 기록=%s 고객기준자료=%s',
    (select count(*) from requests), (select count(*) from mail_messages), (select count(*) from mail_attachments),
    (select count(*) from request_lines), (select count(*) from orders), (select count(*) from order_versions),
    (select count(*) from order_items), (select count(*) from outbound_mails), (select count(*) from request_events),
    (select count(*) from customers)));

  -- 관리자: 요청 건수와 요청 기록만 본다(메일·주문 내용은 못 본다)
  perform set_config('request.jwt.claims', json_build_object('sub', ad, 'role', 'authenticated')::text, true);
  res := res || ' | 관리자:' || (select format('요청=%s 메일=%s 첨부=%s 줄=%s 주문=%s 버전=%s 품목=%s 발송=%s 기록=%s',
    (select count(*) from requests), (select count(*) from mail_messages), (select count(*) from mail_attachments),
    (select count(*) from request_lines), (select count(*) from orders), (select count(*) from order_versions),
    (select count(*) from order_items), (select count(*) from outbound_mails), (select count(*) from request_events)));

  -- 로그인 없음
  reset role;
  set local role anon;
  begin select count(*) into n from requests; res := res || ' | anon요청읽기=허용(실패,' || n || '줄)';
  exception when others then res := res || ' | anon요청읽기=막힘'; end;

  reset role;
  raise exception 'RESULT:%', res;
end;
$t$;
