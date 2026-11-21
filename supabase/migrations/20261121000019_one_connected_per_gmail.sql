-- 같은 Gmail을 두 회원이 동시에 "연결됨"으로 두지 못하게 DB에서도 막는다.
-- 코드(연결 화면)는 이미 "이미 다른 계정이 연결한 Gmail"로 막지만, DB 규칙이 마지막 방어선이다.
-- 되돌리기: drop index if exists mail_connections_one_connected_per_gmail;
create unique index if not exists mail_connections_one_connected_per_gmail
  on mail_connections (account_email) where status = 'connected';
