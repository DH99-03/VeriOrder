-- 관리자 화면(S-08)의 요청 집계. 숫자의 분모는 total이고, 상태별 숫자를 모두 더하면 항상 total과 같다(CLAUDE.md 6-1).
-- security_invoker라서 호출한 사람의 행 단위 권한(requests_read)이 그대로 적용된다. 관리자는 전체, 일반은 본인 접수 건만, 경영은 0건이다.
-- other는 나중에 enum에 상태가 늘어도 합계가 어긋나지 않게 하는 안전망이다(지금은 항상 0).
create or replace view admin_request_summary with (security_invoker = true) as
select
  count(*)::int as total,
  count(*) filter (where status = 'requested')::int as requested,
  count(*) filter (where status = 'approved')::int as approved,
  count(*) filter (where status = 'rejected')::int as rejected,
  count(*) filter (where status = 'processing')::int as processing,
  count(*) filter (where status = 'done')::int as done,
  count(*) filter (where status not in ('requested', 'approved', 'rejected', 'processing', 'done'))::int as other,
  count(*) filter (where (created_at at time zone 'Asia/Seoul')::date = (now() at time zone 'Asia/Seoul')::date)::int as today
from requests;

-- 읽기만 허용한다. Supabase 기본값은 뷰에도 쓰기 권한을 열어 두므로 먼저 모두 거둔다.
revoke all on admin_request_summary from public, anon, authenticated;
grant select on admin_request_summary to authenticated;
