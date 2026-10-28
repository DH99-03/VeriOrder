# 챗봇 패널 (조각 15, S-06)

일반(영업지원팀) 사용자가 옆 패널에서 질문하고, 저장된 합의 값과 근거 링크로 된 답을 본다. 서버는 `POST /api/chat`(`api-flow.md` 5장)이고 이 조각은 화면 쪽이다.

**담당:** 챗봇 화면은 한솔이 만든다(지현과 합의, 2026-10-28). 지현은 나머지 화면과 로그인을 맡고, 지현 PR #99에 있는 챗봇 자리(`web/components/ChatPanel.tsx`, 입력 칸이 막힌 껍데기)는 한솔의 `ChatDrawer`로 바꾼다.

## 끝났다는 기준

| 기준 | 확인 방법 | 결과 |
|---|---|---|
| 질문을 보내면 저장된 값과 근거 링크가 보인다 | 로컬에서 실제 `api/chat`(실제 모델, 개발 DB, 가상 합의)에 화면으로 질문 | 확인함: "현재 합의 단가: 1,777원", 링크 `/inbox/<접수 건 id>`, "시험 자료" 표시 |
| 근거를 못 찾으면 값을 만들지 않는다 | 합의가 없는 거래처·품목 질문 | 확인함: "확인할 수 없음" |
| 로그인 정보가 없으면 이유와 해결 방법을 말한다 | 쿠키를 지우고 질문 | 확인함: "다시 로그인한 뒤 질문해 주세요" |
| 375px 폭에서 가로 스크롤이 없고 Tab만으로 쓸 수 있다 | 375px 에뮬레이션, 이동 가능한 요소 순서 확인 | 확인함: 닫기, 근거 링크, 입력, 보내기 순서 / 가로 스크롤 없음 |
| 규칙 시험 | `node --test web/features/chat/chat.test.ts` | 11개 통과 |
| 등록·발송·수정 버튼이 없다 | 컴포넌트에 해당 버튼을 두지 않음(서버도 막음) | 확인함(코드 확인) |

## 파일

- `web/features/chat/chat.ts`: 응답 모양, 질문 검사(500자), 근거 링크 주소, 대화 기록(최근 40개), 오류 문구. 순수 함수.
- `web/features/chat/actions.ts`: 서버 동작. 토큰은 쿠키 `sb-access-token`에서 서버가 읽어 `/api/chat`에 실어 보낸다(브라우저 코드에 내려가지 않는다).
- `web/features/chat/ChatDrawer.tsx`, `chat.css`: 패널. 지현님 화면의 색 토큰(`--primary` 등)을 쓰고 없으면 같은 값의 기본색이다.
- `app/chat-demo/page.tsx`: **임시 확인 페이지.** 상단 막대에서 `ChatDrawer`를 부르게 되면 이 폴더를 지운다. 지현의 `web/components/ChatPanel.tsx`는 PR #99와 충돌하지 않게 이 PR에서는 건드리지 않았다.
- `tsconfig.json`: `allowImportingTsExtensions` 한 줄. 지현님 브랜치에 같은 줄이 있다.

## 지현 화면(PR #99)이 머지된 뒤 한솔이 할 일

1. 최신 main을 받아 `app/(app)/layout.tsx`의 `ChatPanel` import를 `@/web/features/chat/ChatDrawer`의 `ChatDrawer`로 바꾼다.
2. `app/chat-demo/`와 옛 `web/components/ChatPanel.tsx`를 지운다.
3. 로그인이 `sb-access-token` 쿠키(Supabase 접근 토큰)를 세우게 하거나 `actions.ts`의 쿠키 이름을 로그인에 맞춘다(로그인은 지현 담당이므로 쿠키 이름을 지현과 정한다).
4. layout.tsx는 지현의 파일이므로 고치기 전에 지현에게 알린다.

## 아직 확인하지 못한 것

- 진짜 Google 로그인으로 들어온 사용자의 토큰(지금은 개발 DB 시험 사용자의 토큰을 로컬 서버가 대신 끼워 확인).
- Vercel 배포 환경(같은 도메인의 `/api/chat` 호출, 첫 호출 시간).
- 되묻기, 거부, 초안 요청 응답의 화면 표시는 코드와 규칙 시험만 했고 화면에서 직접 보지 않았다(초안 요청은 접수 건 id를 보내는 화면 연결이 아직 없다. `api-flow.md` 5-1).
- 스크린 리더 읽기 확인은 하지 않았다(`aria-live`, `role="log"` 지정만 했다).
