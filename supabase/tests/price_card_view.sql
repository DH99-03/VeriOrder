-- 단가 카드 뷰의 읽는 조건 시험. 마이그레이션 …000017이 적용된 DB에서 돌린다.
-- 끝에서 일부러 오류를 내서 모든 시험 자료를 되돌린다(DB에 남지 않는다). 결과는 오류 메시지의 RESULT 줄에 나온다.
-- 기대값: 일반A=1 A열=20개 일반B=1 경영=2 관리자=0
do $t$
declare
  a uuid := gen_random_uuid(); b uuid := gen_random_uuid(); e uuid := gen_random_uuid(); ad uuid := gen_random_uuid();
  c uuid := gen_random_uuid(); p uuid := gen_random_uuid();
  m1 uuid := gen_random_uuid(); m2 uuid := gen_random_uuid();
  r1 uuid := gen_random_uuid(); r2 uuid := gen_random_uuid();
  o1 uuid := gen_random_uuid(); o2 uuid := gen_random_uuid();
  v1 uuid := gen_random_uuid(); v2 uuid := gen_random_uuid();
  n int; q numeric; u text; res text := '';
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
  insert into mail_messages (id, message_id, source, from_address) values (m1, 'pv-m1', 'upload', 'x@y'), (m2, 'pv-m2', 'upload', 'x@y');
  insert into requests (id, mail_message_id, owner_id) values (r1, m1, a), (r2, m2, b);
  insert into orders (id, request_id, order_no, idempotency_key, customer_id) values (o1, r1, 'T-1', 'k1', c), (o2, r2, 'T-2', 'k2', c);
  insert into order_versions (id, order_id, version, from_request_id, header) values (v1, o1, 1, r1, '{}'), (v2, o2, 1, r2, '{}');
  insert into order_items (order_version_id, line_no, product_id, quantity, unit, base_quantity, unit_price_krw) values
    (v1, 1, p, 20, '개', 8, 21200), (v2, 1, p, 5, '박스', 5, 3000);

  set local role authenticated;
  perform set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  select count(*) into n from price_card_view; res := res || ' 일반A=' || n;
  select quantity, unit into q, u from price_card_view; res := res || ' A열=' || q || u;
  perform set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  select count(*) into n from price_card_view; res := res || ' 일반B=' || n;
  perform set_config('request.jwt.claims', json_build_object('sub', e, 'role', 'authenticated')::text, true);
  select count(*) into n from price_card_view; res := res || ' 경영=' || n;
  perform set_config('request.jwt.claims', json_build_object('sub', ad, 'role', 'authenticated')::text, true);
  select count(*) into n from price_card_view; res := res || ' 관리자=' || n;
  reset role;
  raise exception 'RESULT:%', res;
end
$t$;
