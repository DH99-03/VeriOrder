-- 접수(조각 22의 요청 저장). 도메인의 RequestRepository.add가 부른다.
-- 메일(mail_messages)과 요청(requests)을 한 거래로 저장해, 메일만 있고 요청이 없는 반쪽 상태를 막는다.
-- 요청 기록의 첫 줄(없음 → 신청, 사유 '접수')은 기존 트리거(requests_log_created)가 남긴다. 서버 키 전용이다.
-- 메일 원문(.eml)은 어댑터가 Storage의 mail-raw 버킷에 {mail_id}/original.eml로 먼저 올리고 이 함수에는 경로만 넘긴다.
--
-- p_request: { request_id, mail_id, message_id, source, from_address, subject, in_reply_to, body_text,
--              raw_path, received_at, accepted_at, status, ai_stage }
create function add_request(p_request jsonb) returns requests
language plpgsql security definer set search_path = public as $$
declare
  v_row requests;
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 요청을 접수할 수 있습니다.' using errcode = '42501';
  end if;

  insert into mail_messages (id, message_id, source, from_address, subject, in_reply_to, body_text, raw_path, received_at, created_at)
  values ((p_request ->> 'mail_id')::uuid, p_request ->> 'message_id', (p_request ->> 'source')::mail_source,
          p_request ->> 'from_address', p_request ->> 'subject', p_request ->> 'in_reply_to',
          coalesce(p_request ->> 'body_text', ''), p_request ->> 'raw_path',
          (p_request ->> 'received_at')::timestamptz, (p_request ->> 'accepted_at')::timestamptz);

  insert into requests (id, mail_message_id, status, ai_stage, created_at)
  values ((p_request ->> 'request_id')::uuid, (p_request ->> 'mail_id')::uuid,
          (p_request ->> 'status')::request_status, (p_request ->> 'ai_stage')::ai_stage,
          (p_request ->> 'accepted_at')::timestamptz)
  returning * into v_row;
  return v_row;
exception
  -- 같은 Message-ID(동시에 들어온 요청 포함) 또는 같은 id
  when unique_violation then raise exception 'duplicate_message: 같은 메일이 이미 접수되어 있습니다.' using errcode = '23505';
  when check_violation or not_null_violation or invalid_text_representation or invalid_datetime_format
       or datetime_field_overflow then
    raise exception 'invalid_input: 접수 내용의 형식이 맞지 않습니다.' using errcode = '22023';
end;
$$;

revoke all on function add_request(jsonb) from public, anon, authenticated;
grant execute on function add_request(jsonb) to service_role;

-- 첨부를 못 읽은 이유(도메인 AttachmentOutcome.error). 읽었으면 null.
alter table mail_attachments add column read_error text;
