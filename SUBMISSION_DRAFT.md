# 🎄 Hack-mas 2026 제출 초안 — Ugly Sweater Ops Elf

- 대상: **Fly.io Hack-mas 2026** · `https://fly.io/hackmas/` · 2026-12-26 ~ 2027-01-01
- 마감: 공식 폼 문구 **"due by 11:59 PM Pacific on January 1"** = **2027-01-02(토) 16:59 KST** (요강 본문 "before midnight PST, Friday Jan 1" = 17:00 KST) → **안전 목표 2027-01-01(금) 12:00 KST**
- 제출 폼(Google Forms, 2026-12-27 실측 필드): `https://docs.google.com/forms/d/e/1FAIpQLSfyfa0GMCBakU0rt54H54aFKYaVroS7R0yL96fNtbItREuRxg/viewform`
- ✅ **배포 완료 (2026-12-31 09:44 KST)**: Fly.io Sprite `ops-elf` (org `personal`, 공개 URL **https://ops-elf-cauoe.sprites.app/**) · `/api/status` → `"mode":"live"` · 커넥터 `github`(Custom API connector, PAT) + `openrouter`(API-key connector) 둘 다 `connected` · 07:00 KST automation `morning-elf` 등록·1회 실행 exit 0
- ✅ **X 게시 완료 (2027-01-01 10:04 KST, @plomus_official)**: 메인 https://x.com/plomus_official/status/2138803564759986662 (라이브 대시보드 스크린샷 2장 · `@flydotio` 태그 · 라이브 URL) → 첫 답글 A(코드 링크) https://x.com/plomus_official/status/2138804538694103246 → 답글 B(`/api/status` 증거·모델·16 tests) https://x.com/plomus_official/status/2138805141050663012
- ✅ **README `Post` URL 갱신 완료**: 커밋 `ccc4d6408e431c5bac461449d7d1a0123fdb53b9` (github.com/plomus-admin/ops-elf, GitHub 웹 업로더 커밋 — `git push`는 403)
- ✅ **Google Form 최종 제출 완료 (2027-01-01 10:16 KST)** — 제출 화면 "Your response has been recorded." · 증거 스크린샷: `work/contests/g11-flyio-ops-elf-evidence/g11-submitted-confirmation-2027-01-01.png`
- 참고(실측, 2027-01-01 09:58 KST): ① `openrouter` 커넥터(BYOK API 키 — `/api/status`의 `auth_style: "byok"`, `connection_type: api_key`)로 무료 모델 `nvidia/nemotron-3.5-super-vl:free`를 호출해 **실제 LLM 3줄 요약이 생성됨**(`summary.source: "openrouter · nvidia/nemotron-3.5-super-vl:free"`, `llm.ok: true`, `cost_usd: 0.0`, `reasoning: {"enabled": false}`). 크레딧 없는 키에서 유료 `openrouter/auto`는 HTTP 402였으므로 `:free` 모델로 전환하고, 429(공유 무료 풀 혼잡)에 대비해 무료 폴백(`nvidia/nemotron-3.5-lightning:free → particle-ai/particle-1:free → openrouter/free`)을 둠. ② GitHub PAT의 Issues 읽기 권한이 없는 비공개 레포 `ai-frendly-datahub/ai-frendly-datahub-workspace`는 `OPS_ELF_REPOS`에서 제외 → 감시 레포는 `plomus-admin/ops-elf`, `plomus-company/plomus-web`, `plomus-company/plomus-contracts`(모두 200 OK). 현재 `warnings: []`·실패 CI 0건(초록 스웨터 `NICE CI`)·열린 이슈 1건. ③ 라이브 화면에는 DEMO 버튼(BREAK CI / FIX CI)이 렌더되지 않고, 원시 WARNINGS 원문은 화면이 아니라 `/api/status`에만 남는다.
- 상금: Grand $2,500 · 2위 $1,500 · **Ugliest Sweater Award $1,000** · 파트너상(Box $1,500, Pinecone AirPods Pro 3, WorkOS M5Stack StopWatch, Deepgram Startup Program) · 상위 100명 스티커

---

## 1. 제출 폼 답변 (그대로 복사)

| 폼 필드 | 넣을 값 |
|---|---|
| **Your name** * | 플로머스 (영문 표기 필요 시 `PLoMUS` — Fly.io 계정 이름과 동일하게) |
| **Email address** * | Fly.io 계정 이메일 (공개 문서에 적지 않는다 — 폼에만 입력) |
| **The email on your Fly.io account, if it's different from the one above** | (위와 같으면 비움) |
| **What is your agent called?** * | `Ugly Sweater Ops Elf` |
| **What does your agent do? A sentence or two is perfect.** * | 아래 §2 최종안 (A) |
| **Which Sprites connector (or connectors) did you use?** * | `github` — a Sprites Custom API connector (points at `https://api.github.com` with a read-only fine-grained PAT stored in the Fly.io organization; failed Actions runs + open issues) and `openrouter` — a Sprites API-key connector (my own OpenRouter key; 3-line LLM summary + elf wisdom, falling back to a rule-based summary if the LLM is unavailable). Both called through the Sprites gateway with a deny-by-default policy scoped to the name prefix `ops-elf`; no token ever enters the Sprite. |
| **Link to your code (public github repo)** * | `https://github.com/plomus-admin/ops-elf` |
| **Link to your demo (tell your agent to make the url public)** * | `https://ops-elf-cauoe.sprites.app/` (공개 전환 완료: `--url-auth public`) |
| **Link to your post on X, Bluesky, LinkedIn, or Reddit (the one where you tagged @flydotio)** * | `https://x.com/plomus_official/status/2138803564759986662` |
| **Is there anything else you'd like the judges to know?** | 아래 §2 최종안 (B) |

---

## 2. 영문 설명 (1~2문장)

### (A) "What does your agent do?" — 최종안 (권장, 2문장)

> **Ugly Sweater Ops Elf is a personal agent that lives on a Fly.io Sprite, wakes up every morning at 07:00 KST, reads its owner's failed GitHub Actions runs and open issues through the `github` Sprites connector, and asks the `openrouter` connector for a 3-line breakfast summary plus one piece of "elf wisdom". It knits that onto a gloriously tacky sweater web dashboard — the whole sweater turns red when CI is failing and green when everything passes, and no GitHub or OpenRouter key ever enters the Sprite.**

### (B) "Anything else you'd like the judges to know?" — 최종안

> Two Sprites connectors do real work here: `github` (a Sprites Custom API connector on `https://api.github.com` with a read-only fine-grained PAT stored in the Fly.io organization — Actions runs + issues) and `openrouter` (a Sprites API-key connector with my own OpenRouter key — 3-line summary + elf wisdom; if the LLM is unavailable the dashboard falls back to a rule-based summary so the sweater still works). The Sprite holds zero credentials — every call goes to `http://sprite.internal/v1/gateway/<provider>/<connection_id>/...` with no Authorization header, under a deny-by-default access policy scoped to the Sprite name prefix `ops-elf` (path allow-lists: `/repos/*`, `/user/repos*` for GitHub; `/v1/chat/completions` for OpenRouter). A Sprites 2 automation runs the agent daily at 07:00 KST (`Asia/Seoul`, `sleep_if_woken`), the snapshot persists in `state/snapshot.json`, and the dashboard also ships a keyless `--demo` mode with **BREAK CI (red)** / **FIX CI (green)** buttons so you can flip the sweater yourself at the demo URL. Runtime is Python 3 standard library only (zero dependencies); offline tests: `python3 -m unittest discover -s tests -v`. It is also aiming for the Ugliest Sweater Award, on purpose.

### (C) 1문장 초단축 (한 줄 소개가 필요할 때)

> **Ugly Sweater Ops Elf is a daily personal ops agent on a Fly.io Sprite that reads failed CI runs and open issues via the `github` and `openrouter` Sprites connectors and hangs a 3-line LLM summary on a gloriously tacky knitted-sweater dashboard that turns red when CI breaks and green when it's fixed.**

---

## 3. SNS 게시 초안

> 게시 전 `docs.google.com/forms` 링크가 아니라 **게시물 URL**을 폼에 넣는다. X/Bluesky 모두 **영상(30~40초)** 을 붙이면 "Video demos always earn bonus points" (요강 문구).
> ⚠️ 길이는 X 가중치(이모지·CJK=2, URL=23) / Bluesky 글자수(300) 기준으로 계산해 두었다. 문구를 고치면 다시 세어 본다.

### 3-1. X (메인 게시물 — `@flydotio` 태그 포함, 277 가중치/280)

```
🎄 Hack-mas Day 6: Ugly Sweater Ops Elf — a personal agent on a @flydotio Sprite.

Reads failed CI + open issues via Sprites connectors (github + openrouter), knits a 3-line summary onto an ugly sweater dashboard. CI red = red sweater · green = green

https://ops-elf-cauoe.sprites.app
```

### 3-2. X (첫 답글 — 코드 링크 + 커넥터 보안 포인트, 225 가중치/280)

```
No GitHub or OpenRouter key lives on the Sprite — both connectors go through the Sprites gateway (deny-by-default, name prefix ops-elf). Python stdlib only, 07:00 KST daily automation. #Hackmas

Code: https://github.com/plomus-admin/ops-elf
```

### 3-3. Bluesky (297자/300 — 링크 1개 포함)

```
🎄 Hack-mas Day 6: Ugly Sweater Ops Elf — a personal agent on a @flydotio Sprite. Reads failed CI + open issues via Sprites connectors (github + openrouter) and knits a 3-line summary onto an ugly sweater dashboard: CI red = red sweater, green = green sweater.
https://ops-elf-cauoe.sprites.app
```

*(Bluesky는 `@flydotio` 계정 핸들을 실제로 멘션하려면 `fly.io` 핸들로 검색해 태그하고, 안 되면 텍스트 `@flydotio` 그대로 남긴다.)*

### 3-4. LinkedIn / Reddit용 (선택, 짧은 본문)

> **I built a daily personal ops agent for Fly.io Hack-mas — and made it as ugly as possible on purpose.**
> Ugly Sweater Ops Elf runs on a Fly.io Sprite and uses two Sprites connectors (`github` + `openrouter`) so no API key ever lives on the machine: every morning at 07:00 KST it reads failed GitHub Actions runs and open issues, gets a 3-line LLM summary, and hangs it on a knitted-sweater dashboard that turns fully red when CI is failing and green when everything passes. Demo: https://ops-elf-cauoe.sprites.app — Code: https://github.com/plomus-admin/ops-elf — built for @flydotio #Hackmas

### 3-5. 앱의 "📋 COPY X POST" 버튼이 만드는 문구 (실시간용)

`GET /api/share` (= 화면의 COPY X POST 버튼)가 현재 스냅샷으로 X 가중치 280 이내(해시태그 보존, 엘프 한마디부터 줄임) 게시문을 자동 생성한다. 라이브 스냅샷(green, 2027-01-01 09:58 KST) 기준 예:

```
🧶🟢 Day 7 of Hack-mas: my Ugly Sweater Ops Elf woke on a @flydotio Sprite and read 3 GitHub repos via Sprites connectors — All 3 repos green — 0 failed runs this morning. Elf wisdom: “A green pipeline is the best gift, but an ignored issue is just coal in a pretty…” #Hackmas
```

> ⚠️ 라이브 스냅샷(2027-01-01 09:58 KST, green)에서 `/api/share`가 만든 문구를 그대로 복사한 것 — 이 문구가 가장 최신이다. 홈페이지의 **📋 COPY X POST** 버튼도 같은 문장을 클립보드로 넘긴다. (§3-1~3-4의 SNS 초안 문구는 2026-12-31 작성 당시의 "Day 6" 표기를 그대로 두었다 — 게시 전에 날짜·상태에 맞게 다듬는다.)

---

## 4. 데모 영상 녹화 스크립트 (30~40초, 1080p · 16:9 권장)

- **준비**: ① 라이브 Sprite의 공개 URL 열어 두기(빨간 스웨터 상태 = 실제 CI 실패가 있는 날) ② Sprite 콘솔(`fly sprites console -o <org> -s ops-elf`) 열어 두기 ③ `https://ops-elf-cauoe.sprites.app/api/status`는 새 탭에 ④ README 탭 ⑤ 화면 녹화(1080p, 30/60fps) 시작 → 커서는 천천히, 스크롤은 부드럽게.
- **음악**: 반드시 자체 생성 음악 또는 무음 (타인 음원 금지). 자막은 번인(burn-in) 권장.
- **길이**: 36~40초를 넘기지 않는다. X는 140초까지지만 요강은 "short demo".

| # | 시간 | 화면 / 조작 | 자막 (burn-in) | 내레이션(선택) |
|---|---|---|---|---|
| 1 | 0:00–0:05 | 브라우저의 **빨간 스웨터** 대시보드 상단. 리본 "DAY 6 OF HACK-MAS" → NAUGHTY CI "3 failed CI runs across 1 of 3 repos"까지 천천히 스크롤 | `My Sprite wakes up every morning and reads my GitHub…` | "Day 6 of Hack-mas. Meet Ugly Sweater Ops Elf — my personal ops agent on a Fly.io Sprite." |
| 2 | 0:05–0:11 | 픽셀 루돌프(코 깜빡) → **3-LINE ELF SUMMARY** 카드 → **TODAY'S ELF WISDOM** 카드 | `3-line LLM summary + today's elf wisdom · CI red → red sweater` | "It reads failed CI runs and open issues, then asks OpenRouter for a three-line breakfast summary." |
| 3 | 0:11–0:17 | **SPRITES CONNECTORS** 블록 확대: `github · connected`, `openrouter · connected`, `$ sprite-env connectors list` 터미널과 `policy: deny-by-default…` 줄 | `2 Sprites connectors · deny-by-default · keys never enter the Sprite` | "Both credentials live in the Sprites gateway. The Sprite never sees a token." |
| 4 | 0:17–0:23 | Sprite 콘솔 창: `sprite-env connectors list` 입력 → 결과 보여주기 → `curl -s http://sprite.internal/v1/gateway/list | head -c 300` 입력 | `sprite-env connectors list → same connectors, zero keys on the box` | "No GitHub token, no OpenRouter key — only the gateway URLs." |
| 5 | 0:23–0:29 | 브라우저로 복귀 → 워크플로를 고친 뒤 **🔄 RUN THE ELF NOW** 클릭(라이브) — 또는 데모 URL이면 **🎁 FIX CI (DEMO GREEN)** 클릭 → 리로드 → **초록 스웨터** "NICE CI — All 3 repos green" | `Fix the red workflow → the whole sweater turns green` | "Fix the build, run the elf again — the sweater turns green." |
| 6 | 0:29–0:34 | `/api/status` JSON 탭(스크롤: `"mode": "live"`, `"sweater": "green"`, connectors) → 터미널로 `fly sprites automations list -o <org> -s ops-elf`(또는 `automations get`) 보여주기 | `mode: live · daily automation 07:00 KST (Asia/Seoul)` | "It runs itself daily at seven a.m. Korea time — and goes back to sleep." |
| 7 | 0:34–0:39 | 엔드카드 (정지 화면): 타이틀 + 코드 URL + 데모 URL + `@flydotio #Hackmas` | `Ugly Sweater Ops Elf — code + demo links below · @flydotio #Hackmas` | "Code and live demo in the description. Happy Hack-mas!" |

- **세로(9:16) 버전이 필요하면**: 브라우저를 420~480px 폭으로 줄여(모바일 레이아웃) 녹화 → 1080×1920 캔버스에 중앙 배치. 자막 크기는 폭의 5% 이상.
- **녹화 후 확인**: 깜빡임으로 프레임이 지저분하지 않은지, 리본·판정 문구가 1컷에 읽히는지, `connected` 배지가 또렷한지.
- **파일명 예**: `ugly-sweater-ops-elf-demo.mp4` (H.264 · 1080p · ≤ 2분 · 무음/자체 음악)

---

## 5. 게시 → 제출 순서 (사용자 실행)

1. **[완료 · 2026-12-31 09:44 KST]** 라이브 Sprite 배포·공개 URL 전환 완료 (`https://ops-elf-cauoe.sprites.app/`, `/api/status` → `"mode": "live"`).
2. **[사용자]** 데모 영상 녹화(§4) → X(또는 Bluesky/LinkedIn/Reddit)에 §3 초안으로 게시. **`@flydotio` 태그와 데모 링크 필수.**
3. 게시물 URL 복사 → 폼의 "Link to your post…"에 기입.
4. 제출 폼 작성(§1) → 제출 → **제출 완료 화면/이메일 캡처** 보관.
5. (권장) 게시물 링크를 앱 채팅에 남겨 모니터링 대상으로 등록.

## 6. 게시 전 최종 체크리스트

- [x] 공개 GitHub 레포에 `state/`, `_tmp/`, `__pycache__/`가 포함되지 않았는가 (`.gitignore` 반영됨)
- [x] README 상단 표의 코드·데모 링크를 실제 URL로 교체했는가 (`Post` 칸도 실제 X 게시 URL로 교체 완료 — 커밋 `ccc4d64`)
- [x] 라이브 URL에서 `GET /api/status`가 `"mode": "live"` + connectors 2개 `connected`를 반환하는가
- [x] 스프라이트에 시크릿(토큰)이 환경변수로 들어가 있지 않은가 (`env | grep -iE "token|key"` → none)
- [x] X 게시물에 `@flydotio` 태그 + 데모 링크가 들어갔는가 — 게시 완료(스크린샷 2장 첨부, 영상은 미첨부): https://x.com/plomus_official/status/2138803564759986662
- [x] 제출 폼의 모든 필수 항목(*) 채움 (공식 규정: 복수 프로젝트 출품 가능 — 출품마다 별도 제출)
- [x] **2027-01-01(금) 12:00 KST 이전** 제출 — 10:16 KST 제출 완료 (최종 마감 2027-01-02 16:59 KST)
