-- Gmail 수신을 5분마다 부른다(조각 19, FR-005). Vercel Hobby 크론은 하루 1회라 DB 안의 예약 실행(pg_cron)이 주소를 부른다.
-- 호출에 쓰는 비밀(CRON_SECRET)은 이 파일에 쓰지 않는다. 동현이 Vault에 이름 cron_secret으로 직접 넣어 두면 작업이 그 값을 읽는다.
--   select vault.create_secret('<CRON_SECRET 값>', 'cron_secret');   -- SQL 편집기에서 직접 실행. 채팅에 붙이지 않는다.
-- 비밀이 아직 없으면 빈 값으로 부르므로 함수가 401로 거부한다(아무것도 읽지 않는다).
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

select cron.schedule('gmail-poll', '*/5 * * * *', $job$
  select net.http_get(
    url := 'https://veriorder-wkdrn854-5668.vercel.app/api/gmail_poll',
    headers := jsonb_build_object('Authorization',
      'Bearer ' || coalesce((select decrypted_secret from vault.decrypted_secrets where name = 'cron_secret'), '')),
    timeout_milliseconds := 55000);
$job$);
