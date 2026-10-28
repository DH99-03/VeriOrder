-- 사용자별 Gmail 연결(조각 19, F14a · S-11). 연결의 열쇠(갱신 토큰)를 Supabase Vault에 암호화해 두고,
-- mail_connection_secrets.refresh_token_encrypted에는 열쇠 자체가 아니라 Vault 비밀의 id만 둔다.
-- 세 함수는 모두 서버 키 전용이다(사용자 토큰으로 부르면 거부). 열쇠는 이 함수들을 거쳐서만 읽힌다.

-- 같은 사람이 같은 Gmail을 다시 연결하면 줄을 늘리지 않고 열쇠만 바꾼다
create unique index mail_connections_profile_email_idx on mail_connections (profile_id, account_email);

-- 연결을 만들거나(처음) 열쇠를 바꾼다(다시 연결). 돌려주는 값은 연결 id.
create function save_mail_connection(p_profile_id uuid, p_account_email text, p_refresh_token text)
returns uuid
language plpgsql security definer set search_path = public as $$
declare
  v_conn uuid;
  v_old text;
  v_email text := lower(btrim(coalesce(p_account_email, '')));
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 메일 연결을 저장할 수 있습니다.' using errcode = '42501';
  end if;
  if p_profile_id is null or v_email = '' or length(btrim(coalesce(p_refresh_token, ''))) = 0 then
    raise exception 'invalid_input: 회원, 메일 주소, 열쇠가 모두 필요합니다.' using errcode = '22023';
  end if;

  select id into v_conn from mail_connections where profile_id = p_profile_id and account_email = v_email;
  if v_conn is null then
    insert into mail_connections (profile_id, account_email) values (p_profile_id, v_email) returning id into v_conn;
  else
    update mail_connections set status = 'connected', connected_at = now() where id = v_conn;
  end if;

  select refresh_token_encrypted into v_old from mail_connection_secrets where connection_id = v_conn;
  if v_old is not null then
    perform vault.update_secret(v_old::uuid, p_refresh_token);
  else
    insert into mail_connection_secrets (connection_id, refresh_token_encrypted)
    values (v_conn, vault.create_secret(p_refresh_token, 'gmail-' || v_conn::text, 'Gmail 연결 열쇠')::text);
  end if;
  return v_conn;
exception
  when foreign_key_violation then raise exception 'invalid_reference: 연결하는 회원을 찾을 수 없습니다.' using errcode = '23503';
end;
$$;

-- 수신 작업이 읽을 연결 목록(열쇠 포함). 연결된 것만.
create function list_pollable_mail_connections()
returns table (connection_id uuid, profile_id uuid, account_email text, refresh_token text)
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 메일 연결 목록을 읽을 수 있습니다.' using errcode = '42501';
  end if;
  return query
    select c.id, c.profile_id, c.account_email, d.decrypted_secret
    from mail_connections c
    join mail_connection_secrets s on s.connection_id = c.id
    join vault.decrypted_secrets d on d.id = s.refresh_token_encrypted::uuid
    where c.status = 'connected'
    order by c.connected_at;
end;
$$;

-- 수신 결과를 연결에 남긴다. 구글이 열쇠를 거부했으면 expired로 바꿔 다음 수신에서 건너뛴다.
create function mark_mail_connection(p_connection_id uuid, p_status connection_status, p_checked_at timestamptz)
returns void
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is not null then
    raise exception 'forbidden: 서버만 메일 연결 상태를 바꿀 수 있습니다.' using errcode = '42501';
  end if;
  update mail_connections set status = p_status, last_checked_at = p_checked_at where id = p_connection_id;
end;
$$;

revoke all on function save_mail_connection(uuid, text, text), list_pollable_mail_connections(),
  mark_mail_connection(uuid, connection_status, timestamptz) from public, anon, authenticated;
grant execute on function save_mail_connection(uuid, text, text), list_pollable_mail_connections(),
  mark_mail_connection(uuid, connection_status, timestamptz) to service_role;
