# 기능 파일: 메일 연결 화면 (조각 31, S-11)

> 담당: 지현 · 2026-10-29 · 브랜치 `sjh/mail-connect` · 계약: `docs/features/gmail-connect.md` 3장(서버 쪽은 동현)

## 정한 것
| 항목 | 결정 |
|---|---|
| 위치 | `/settings/mail`. 설정 아래 두 번째 탭("회사 설정 / 메일 연결"). 일반(영업지원팀)만 연다(`/settings` 하위 주소라 같은 권한, 서버 `requireAccess`) |
| 연결 시작 | 버튼 → 서버 동작이 쿠키 `sb-access-token`으로 `POST /api/gmail_connect_start` → 받은 주소로 이동. **받은 주소가 `https://accounts.google.com/…`일 때만** 따른다 |
| 결과 안내 | 돌아온 `?gmail=` 값 5개(`connected`, `denied`, `invalid`, `taken`, `failed`)와 화면이 정하는 4개(`disconnected`, `login`, `forbidden`, `mock`)만 정해 둔 한국어 문구로 보인다. 그 밖의 값은 안내 없음 |
| 연결 상태 | `mail_connections`를 사용자 권한으로 읽는다(본인 것만). `connected` 연결됨, `expired` "다시 연결해 주세요", `revoked` 해제됨 |
| 연결 해제 | 두 단계(펼쳐서 한 번 더 누름). 본인 줄 삭제(행 단위 권한), 삭제된 줄이 없으면 실패 안내 |
| 안내 문구 | "VeriOrder 라벨이 붙은 최근 2일 메일만", "읽기 권한만", "시험용 Gmail만"을 화면에 보인다(`gmail-connect.md` 5장) |
| 개발용 로그인 | 구글로 로그인하지 않은 상태(시험 자료)에서는 버튼이 비활성이고 "구글로 로그인한 뒤 연결해 주세요"를 보인다 |

## 코드
`web/domain/mailConnect.ts`(+시험 6개), `web/data/mailConnections.ts`, `web/features/mail/actions.ts`, `web/features/settings/SettingsTabs.tsx`, `app/(app)/settings/mail/page.tsx`. 접수함·홈의 빈 화면 "Gmail 연결하기"가 이 화면으로 간다.

## 확인한 방법
- `npm test`·`tsc`·`lint` 통과. 실제 Supabase에 구글 로그인으로 접속해 연결이 없는 계정의 빈 화면, 결과 코드 9종(이상한 값 `<script>`·`constructor` 포함), 375px(가로 스크롤 없음)을 확인했다.
- 버튼을 누르면 서버 함수 호출이 나가고(로컬에는 서버 함수가 없어 404), 정해 둔 오류 안내가 보이는 것을 확인했다.

## 미확인
- **실제 구글 동의 화면을 거친 연결**(`/api/gmail_connect_start`가 주소를 주는 것, 돌아온 `?gmail=connected`): 로컬 서버 함수(`scripts/dev_api.py`, `.env`의 `GOOGLE_OAUTH_*`)와 동현 님의 웹 OAuth 클라이언트 설정이 필요하다.
- 연결이 있는 계정의 목록 모양, 만료 상태 표시, 연결 해제 동작(연결 데이터가 없어 화면에서 본 적 없음)
- 해제 뒤 Vault 비밀이 남는지(서버 쪽 확인 필요, `gmail-connect.md` 4장)
