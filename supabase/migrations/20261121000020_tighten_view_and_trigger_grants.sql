-- Supabase 보안 점검(2026-11-21)에서 나온 넓은 권한을 줄인다. 동작은 바꾸지 않는다.
-- 1) 단가 카드 뷰는 읽기만 한다. 마이그레이션 4번은 select만 줬지만 실제 DB에는 쓰기 권한까지 붙어 있었다.
revoke all on price_card_view from authenticated;
grant select on price_card_view to authenticated;
-- 2) 새 표에 RLS를 켜는 이벤트 트리거 함수는 아무도 직접 부를 일이 없다(트리거는 실행 권한과 상관없이 돈다).
revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
-- 되돌리기: grant all on price_card_view to authenticated; grant execute on function public.rls_auto_enable() to public, anon, authenticated;
