# 기능: Gmail 수신 (조각 19, F14a · S-11의 서버 쪽)

## 1. 한 줄 요약
Gmail 받은편지함의 새 메일을 서버가 읽어 `.eml` 업로드와 같은 접수 흐름(`receive_mail`)에 넘긴다. 1~5분마다 불러야 하는 요구(FR-005)를 위해 호출 장치는 3-c에서 따로 붙인다(이 PR에는 없다).

## 2. 이번 PR의 범위 (3-a, 3-b)
| 파일 | 하는 일 |
|---|---|
| `adapters/gmail_source.py` | Gmail REST로 최근 메일의 Message-ID와 원문을 읽는다. 갱신 토큰으로 접근 토큰을 받는다. 표준 라이브러리만 쓴다. |
| `adapters/gmail_job.py` | 한 번의 수신 작업. 새 메일만 접수하고 읽음·내용 없음·못 읽음을 받은 시각과 함께 돌려준다. |
| `routes/gmail_poll.py` | 서버 함수(길잡이 `api/index.py`가 `/api/gmail_poll`을 넘긴다). `Authorization: Bearer <CRON_SECRET>`이 맞아야 한다. 못 읽음이면 502. |

## 3. 데이터 모양과 규칙
- 연결 정보: `GmailCredentials(client_id, client_secret, refresh_token)`. 환경변수 `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`에서 읽는다(`gmail_token.json` 안의 값). 나중에 DB(`mail_connection_secrets`)로 바꿀 때는 `GmailCredentials.from_setting`만 바꾸면 된다.
- 결과: `PollResult(status, checked_at, received, duplicates, failed, message, problems)`. `status`는 `read`(새 접수 건 있음), `empty`(새 메일 없음, 0이 아니라 안내 문장), `failed`(Gmail을 읽지 못함, 접수 0건).
- **새 메일 감지 기준을 저장하지 않는다.** 라벨 `VeriOrder`가 붙은 최근 2일 25통의 Message-ID를 읽고(수신 작업 `gmail_poll_all`의 검색어, 라벨 없이 받은편지함 전체를 읽던 처음 설계는 개인 메일이 들어오는 사고로 바뀌었다), 이미 접수한 것은 건너뛴다(`find_by_message_id`). 같은 Message-ID는 `receive_mail`이 다시 접수하지 않으므로 중간에 끊겼다가 다시 불러도 같은 결과로 수렴한다.
- 한 통을 읽지 못해도(`MailParseError`, Gmail 오류) 나머지는 계속한다. 이유는 `problems`에 앞의 5개만 남긴다.
- 접수할 때 출처를 `gmail`로 바꿔 저장한다(`GmailTaggedRepository`). 한솔의 `receive_mail`과 `IntakeRequest`는 고치지 않았다.
- 오류 문구에는 키, 토큰, 주소를 넣지 않는다. 읽기 권한(`gmail.readonly`)만 쓴다.

## 4. 시험 (2026-10-28)
- `tests/test_gmail_source.py` 7개, `tests/test_gmail_job.py` 8개. 구글을 부르지 않는 가짜와 `fixtures/mail`의 가상 메일을 쓴다.
- 변이 시험 3개(출처 태그 제거, 이미 접수한 메일 건너뛰기 제거, Gmail 오류를 삼킴)에서 시험이 실패함을 확인했다.
- `uv run python -m unittest discover tests`: 400개 통과, 7개 건너뜀(실제 DB 시험).

## 5. 아직 하지 못한 것 (후속 조각)
- **3-c 호출 장치.** Vercel Hobby 크론은 하루 1회라 5분 간격이 안 된다. Supabase `pg_cron` + `pg_net`으로 이 주소를 부르는 방안이다(두 확장은 설치 가능 목록에 있으나 설치 전이고 무료 플랜 동작은 미확인). DB 변경이라 따로 승인받는다.
- **3-d 담당자(`owner_id`)는 해결됨.** 한솔의 PR #80이 접수 건에 담당자를 넣는다. 환경변수 메일함은 `GMAIL_OWNER_PROFILE_ID`, 사용자별 연결은 연결한 사람이 담당자다.
- 실제 Gmail에 겨루는 시험과 Vercel 운영 호출은 환경변수를 넣은 뒤에 한다(미검증).
- 갱신 토큰은 동의 화면이 "테스트" 상태면 약 7일 뒤 만료될 수 있다(구글 정책, 이 프로젝트의 상태는 미확인).
- **사용자별 연결(S-11)과 토큰 암호화는 `docs/features/gmail-connect.md`로 옮겼다.**
