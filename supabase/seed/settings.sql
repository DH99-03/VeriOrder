-- 회사 설정의 시험 가정값. 팀이 확정한 값이 아니다(허용 오차와 기준가 산정 일수는 미결정, docs/test-data.md 2장).
-- 값이 이미 들어 있으면 덮어쓰지 않는다. 화면의 회사 설정(F10)에서 바꾸면 이 파일은 필요 없어진다.
update company_settings set tolerance_pct = 10, baseline_days = 3
where id = 1 and tolerance_pct is null and baseline_days is null;
