-- 경영(읽기 전용)용 뷰. 단가 카드(F18, S-09)에 필요한 것만 내보낸다. 표를 직접 열어 주지 않는다(ERD-rules 6절).
-- 뷰는 소유자 권한으로 읽으므로 안에서 역할을 직접 검사한다. 대체된 버전은 뺀다.

create view price_card_view as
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
  i.checks
from order_items i
join order_versions v on v.id = i.order_version_id and v.state = 'current'
join orders o on o.id = v.order_id
join customers c on c.id = o.customer_id
join products p on p.id = i.product_id
where app_role() in ('general', 'admin', 'executive');

revoke all on price_card_view from anon;
grant select on price_card_view to authenticated, service_role;
