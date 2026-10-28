-- 단가 카드가 "기본 단위당 단가"를 만들려면 주문 수량과 단위가 필요하다(단가 ÷ (기본 단위 수량 ÷ 주문 수량)).
-- 뷰에 끝 열 quantity, unit을 더한다. create or replace view는 기존 열의 이름·순서를 바꾸지 못하고 끝에 더하기만 된다.
-- 읽는 조건(역할 검사)은 4번 마이그레이션과 같다. 이 파일은 아직 DB에 적용하지 않았다(적용은 동현이 한다).
create or replace view price_card_view as
select
  c.id as customer_id,
  c.name as customer_name,
  p.id as product_id,
  p.name as product_name,
  p.base_unit,
  o.order_no,
  v.created_at as ordered_at,
  i.base_quantity,
  i.unit_price_krw,
  i.fx_as_of,
  i.checks,
  i.quantity,
  i.unit
from order_items i
join order_versions v on v.id = i.order_version_id and v.state = 'current'
join orders o on o.id = v.order_id
join customers c on c.id = o.customer_id
join products p on p.id = i.product_id
-- 개별 접수함(마이그레이션 14): 일반은 본인 접수 건의 주문만, 경영은 읽기 전용이라 전체를 본다. 관리자는 분석을 보지 않는다(IA).
-- 뷰는 소유자 권한이라 RLS를 건너뛰므로 여기서 직접 걸러야 한다. 이전 조건(general, admin, executive 모두 전체)이 일반에게 남의 단가를 열어 두었다.
where app_role() = 'executive' or owns_order(o.id);
