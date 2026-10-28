-- 승인 대기함은 "만든 순서"로 보여 준다(도메인 OutboundRepository.pending). outbound_mails에는 만든 시각이 없어 더한다.
-- 반려 사유는 따로 칸을 두지 않고 failure_reason을 함께 쓴다(도메인의 OutboundMail.reason: 반려 사유 또는 발송 실패 사유).
alter table outbound_mails add column created_at timestamptz not null default now();
