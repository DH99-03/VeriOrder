-- Supabase 보안 점검(get_advisors)에서 나온 것 중 고칠 것.
-- 앞 마이그레이션은 적용한 뒤라 고치지 않고 새 파일로 더한다.

-- 트리거 함수의 search_path를 고정한다.
alter function touch_updated_at() set search_path = '';
alter function forbid_event_change() set search_path = '';

-- 트리거로만 쓰는 함수는 외부(REST rpc)에서 부르지 못하게 한다. 트리거 동작에는 영향이 없다.
revoke all on function log_request_created() from public, anon, authenticated;
