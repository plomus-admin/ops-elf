# 🛠 Ugly Sweater Ops Elf — Fly.io Sprite 배포 가이드 (복붙용)

> **목표**: 이 폴더(`ops-elf`)를 Fly.io **Sprites 2**에 올리고, `github` + `openrouter` **Sprites 커넥터** 2개를 연결해, 매일 07:00 KST에 자동 실행되는 공개 대시보드(`https://ops-elf-<orgcode>.sprites.app/`)를 만든다.
> 공식 문서: Sprites 2 시작하기 `https://docs.fly.io/sprites/quickstart` · Connectors `https://docs.fly.io/sprites/concepts/connectors` · Per-service URLs `https://docs.fly.io/sprites/concepts/services` · Automations `https://docs.fly.io/sprites/sprites-2/automations`
> 아래 `<org>`, `<repo1>` 등은 실제 값으로 바꿔서 실행한다.
>
> **사용자 게이트(이 작업은 사람이 직접)**: ① Fly.io 로그인(브라우저 OAuth) ② GitHub에 공개 레포 `ops-elf` 생성·push ③ 대시보드에서 커넥터 연결/정책 저장 클릭 ④ SNS 게시 ⑤ 제출 폼 제출.
> 2026-12-27 확인: `vault logins`에 **fly.io 로그인 없음** → `fly auth login`은 사용자가 브라우저로 한 번 해야 한다.

---

## 0. 준비물

- Fly.io 계정 (무료 가입, Hack-mas 컴퓨트는 Free 플랜 제공)
- `flyctl` **v0.5.34 이상** (Sprites 2 명령·`fly sprites connectors` 지원)
- 이 폴더를 올릴 **공개 GitHub 레포** (`https://github.com/plomus-admin/ops-elf`)
- 터미널(로컬) — 아래 명령의 1~3번은 로컬에서 실행

```bash
# 로컬: flyctl 버전 확인 (0.5.34 이상)
fly version

# 로컬: 로그인 (브라우저가 열림 — 사용자 직접)
fly auth login

# 로컬: 조직 slug 확인 → 아래 명령의 <org> 에 대입
fly orgs list
```

---

## 1. 공개 GitHub 레포 준비 (사용자)

```bash
# 로컬, 이 폴더(work/contests/g11-flyio-ops-elf)에서
git init
git add .
git commit -m "🎄 Ugly Sweater Ops Elf — Fly.io Hack-mas 2026"
git branch -M main
# GitHub에 public 레포 ops-elf 를 만든 뒤:
git remote add origin https://github.com/plomus-admin/ops-elf.git
git push -u origin main
```

> `.gitignore`가 `state/`, `_tmp/`, `__pycache__/`를 제외한다. README 상단 표의 코드/데모/게시 링크 자리표시자도 push 전에 실제 값으로 바꿔 둔다.

---

## 2. Sprite 생성 + 코드 넣기

```bash
export ORG=<org>
export SPRITE=ops-elf

# 1) Sprite 생성 (Sprites 2, Ubuntu + python3 기본 탑재, 셸 자동 진입 없음)
fly sprites create -o $ORG $SPRITE --skip-console

# 2) 코드 받기 — 방법 A: Sprite 안에서 git clone (파일 소유자가 sprite 사용자로 맞음 · 권장)
fly sprites exec -o $ORG -s $SPRITE -- git clone https://github.com/plomus-admin/ops-elf.git /home/sprite/ops-elf

#    방법 B: 로컬 폴더를 통째로 밀어넣기 (git 없이 바로 테스트할 때)
#    로컬의 이 폴더에서 실행:
#      fly sprites file push -o $ORG -s $SPRITE -r -p ./ /home/sprite/ops-elf/
#      fly sprites exec -o $ORG -s $SPRITE -- sudo chown -R sprite:sprite /home/sprite/ops-elf

# 3) 스크립트 실행 권한 + 파이썬 확인
fly sprites exec -o $ORG -s $SPRITE -- sh -lc 'chmod +x /home/sprite/ops-elf/run_ops_elf.sh && python3 --version && ls /home/sprite/ops-elf'

# 4) (선택) 커넥터 붙기 전에 데모 모드로 한 번 돌려 화면 확인
fly sprites exec -o $ORG -s $SPRITE -- sh -lc 'cd /home/sprite/ops-elf && python3 server.py --demo --once --quiet'
```

---

## 3. Sprites 커넥터 연결 (Fly.io 대시보드 — 사용자가 클릭)

1. `https://fly.io/dashboard` → 조직 `<org>` → **Sprites → Connectors** → **Add connection / Add connector**
2. **GitHub** 선택 → OAuth 동의 화면에서 승인
   - 필요한 접근: 저장소의 **Actions runs 읽기 + Issues 읽기** (개인 계정 또는 조직 범위)
3. 다시 **Add connection** → **OpenRouter** 선택
   - **Enable OpenRouter (managed)** 한 번 클릭(권장, Sprites 요금에 합산) — 또는 본인 OpenRouter API 키 붙여넣기(BYOK)
   - 관리형이 안 보이는 조직이면 BYOK로 같은 커넥터를 만든다 (경로·사용법 동일)
4. 각 커넥터 → **Access Configuration**
   - **Name Prefix**: `ops-elf`
   - **Allow all sprites**: **OFF** (켜면 모든 Sprite에 열림 — 켜지 않는다)
   - **Save** → 아래 *Authorized Sprites* 목록에 `ops-elf`가 나타나는지 확인
   - (선택·권장) GitHub OAuth 스코프가 부족하면 같은 화면의 *add scopes* 흐름으로 Issues/Actions 읽기 권한을 추가
5. (선택) **Gateway Playground**에서 이 Sprite로 `GET /repos/<owner>/<repo>/actions/runs?status=failure` 를 한 번 보내 응답이 오는지 확인

> 커넥터는 **deny-by-default**다. 정책이 없으면 아무 Sprite도 못 쓰고, 정책에 맞지 않으면 게이트웨이가 401/403을 돌려준다. 키(토큰)는 조직 DB에 암호화 저장되고 **Sprite 안으로는 절대 들어오지 않는다**.

---

## 4. Sprite 안에서 커넥터 확인

```bash
# `sprite-env connectors list` — 이 Sprite가 쓸 수 있는 커넥터 목록 (우리 대시보드 배지와 같은 정보)
fly sprites exec -o $ORG -s $SPRITE -- sprite-env connectors list

# 특정 커넥터 자세히 (match=connected, gateway_base_url 이 나와야 정상)
fly sprites exec -o $ORG -s $SPRITE -- sprite-env connectors find github
fly sprites exec -o $ORG -s $SPRITE -- sprite-env connectors find openrouter

# HTTP로 같은 목록 (Sprites 2 내부 게이트웨이)
fly sprites exec -o $ORG -s $SPRITE -- curl -sS http://sprite.internal/v1/gateway/list
```

정상 예:

```
match: connected
connector: { provider: github, id: conn_xxx, gateway_base_url: http://sprite.internal/v1/gateway/github/conn_xxx }
```

> `match: restricted` → 커넥터는 있지만 이 Sprite가 정책에서 빠짐(출력의 `manage_url`에서 Name Prefix `ops-elf` 확인).
> `match: none/available` → 커넥터가 아직 없음 → 3번으로.

---

## 5. 대시보드를 `http` 서비스로 등록 + 라이브 첫 실행

```bash
# 감시할 저장소 목록을 env로 넘긴다 (콤마 구분, owner/repo). 비우면 가장 최근 푸시된 3개 저장소를 자동 선택한다.
fly sprites services register -o $ORG -s $SPRITE http \
  --port 8080 --protocol http --restart always \
  --env OPS_ELF_REPOS=<owner>/<repo1>,<owner>/<repo2> \
  --env OPS_ELF_MODEL=nvidia/nemotron-3.5-lightning:free \
  -- python3 /home/sprite/ops-elf/server.py --port 8080

# 서비스 상태 (runtime.ready: true 가 될 때까지 몇 초)
fly sprites services status -o $ORG $SPRITE http

# 라이브 첫 실행(스냅샷 생성) — 성공하면 한 줄 요약이 나온다
fly sprites exec -o $ORG -s $SPRITE -- /home/sprite/ops-elf/run_ops_elf.sh
fly sprites exec -o $ORG -s $SPRITE -- sh -lc 'tail -n 5 /home/sprite/ops-elf/state/cron.log'
```

`OPS_ELF_MODEL`은 OpenRouter 모델 id다. 기본값은 $0 무료 모델 `nvidia/nemotron-3.5-lightning:free`이고, 크레딧 없는 BYOK 키로는 유료 모델(`openrouter/auto` 등)이 HTTP 402를 돌려주므로 `:free` 모델만 쓴다. 무료 모델이 429(공유 풀 혼잡)를 돌려주면 `OPS_ELF_MODEL_FALLBACKS`의 무료 모델들(`nvidia/nemotron-3.5-super-vl:free`, `particle-ai/particle-1:free`, `openrouter/free`)을 차례로 시도한다. 요약이 모두 실패해도 규칙 기반 폴백으로 스웨터는 정상 표시된다.

---

## 6. 공개 URL로 전환 (= 제출용 데모 링크)

```bash
# 기본은 조직 관리자만 열 수 있는 비공개 URL이다. http 서비스(스프라이트 대표 URL)를 공개로 전환:
fly sprites config update -o $ORG $SPRITE --url-auth public

# URL 확인 (둘 중 하나)
fly sprites url -o $ORG $SPRITE
fly sprites info -o $ORG $SPRITE
#   → https://ops-elf-<orgcode>.sprites.app/

# 바깥에서 확인: mode=live, connectors connected, sweater red|green
curl -sS https://ops-elf-<orgcode>.sprites.app/api/status | python3 -m json.tool | head -40
curl -sS -o /dev/null -w '%{http_code}\n' https://ops-elf-<orgcode>.sprites.app/
```

브라우저로 열어 확인할 것:
- 상단 리본 `DAY N OF HACK-MAS` + 카운트다운
- 스웨터 색(빨강=실패 CI 있음 / 초록=모두 통과)과 `NAUGHTY CI`·`NICE CI` 배지
- 3줄 요약 카드, `TODAY'S ELF WISDOM`, Naughty List/Wishlist
- **SPRITES CONNECTORS** 배지: `github · connected · conn_…`, `openrouter · connected · conn_…`, 터미널 `$ sprite-env connectors list`
- 버튼 **🔄 RUN THE ELF NOW** → 잠시 후 새 스냅샷으로 리로드 (라이브 20초 레이트리밋)
- 라이브 모드에서는 데모 버튼(😈/🎁)이 숨겨진다 (`body.mode-live .demo-controls { display:none }`)

---

## 7. 매일 07:00 KST 자동 실행 (Sprites 2 Automation)

```bash
fly sprites automations create -o $ORG $SPRITE morning-elf \
  --cron '0 7 * * *' --timezone Asia/Seoul \
  --exec --after sleep_if_woken --timeout 5m \
  -- /home/sprite/ops-elf/run_ops_elf.sh

# 지금 바로 한 번 실행해 보고 결과 코드 확인 (last_exit_code: 0 기대)
fly sprites automations run -o $ORG $SPRITE morning-elf
fly sprites automations get  -o $ORG $SPRITE morning-elf
```

- 자정이 아니라 아침 7시라는 점 말고는 `cron.example`의 HTTP API 버전과 동일하다.
- `sleep_if_woken`: 자동화가 Sprite를 깨웠을 때만 다시 재운다(사람이 쓰고 있으면 유지).
- 전통적 crontab을 쓰고 싶으면 `cron.example` 아래쪽 대안 사용.

---

## 8. 최종 검증 체크리스트

- [ ] `fly sprites exec -o $ORG -s $SPRITE -- sprite-env connectors list` → `github`, `openrouter` 모두 표시
- [ ] `curl -s https://ops-elf-<orgcode>.sprites.app/api/status` → `"mode": "live"`, `connectors.items[].status == "connected"` ×2
- [ ] 페이지에 스웨터가 떴고, 색·판정이 실제 상태(실패 런 유무)와 일치
- [ ] `fly sprites automations get -o $ORG $SPRITE morning-elf` → `next_run_at`이 07:00 KST(= 22:00 UTC 전날)이고 `last_exit_code: 0`
- [ ] `state/cron.log`에 `ops-elf morning run starting` + `ok`가 찍혀 있음
- [ ] 브라우저에서 **COPY X POST** 버튼으로 게시문 복사 → `@flydotio` 태그 포함 확인
- [ ] Sprite 환경에 GitHub/OpenRouter 토큰이 없음을 확인: `fly sprites exec -o $ORG -s $SPRITE -- sh -lc 'env | grep -iE "token|key" || echo "no tokens in env"'`
- [ ] 공개 URL에서 `POST /api/demo/scenario`가 400(라이브)인지, `POST /api/run`이 동작하는지

---

## 9. 트러블슈팅

| 증상 | 원인 · 해결 |
|---|---|
| 게이트웨이가 **401/403** | 커넥터 정책이 이 Sprite를 허용하지 않음. 대시보드 → 커넥터 → Access Configuration에서 Name Prefix `ops-elf`(또는 Allow all) 확인 후 **Save**. OAuth 스코프 부족이면 *add scopes*. |
| `sprite-env connectors find github` → `restricted` | 커넥터는 있으나 정책에서 빠짐. `manage_url`에서 정책 수정. |
| **404** from gateway | Sprites 2인데 Sprites 1 게이트웨이(`api.sprites.dev`)를 쓰는 경우. 코드는 `sprite.internal` → `api.sprites.dev` 순으로 자동 시도하지만, `OPS_ELF_GATEWAY_LIST_URL`로 맞춰줄 수 있음. |
| UI가 회색 **NO SIGNAL** | `/api/status`의 `warnings` 확인. GitHub 커넥터가 없거나 게이트웨이 거부일 때. `server.py --demo`로 UI만 먼저 확인 가능. |
| `OPS_ELF_REPOS is empty and /user/repos returned no repositories` | 저장소 목록 env를 반드시 지정: 서비스 등록 시 `--env OPS_ELF_REPOS=owner/repo1,owner/repo2`. |
| OpenRouter만 실패(`llm.ok=false`) | 관리형 크레딧 미구매 또는 BYOK 키 오류. 이때도 규칙 기반 3줄 요약으로 스웨터는 정상(경고 배너 표시). |
| `services status`에서 `runtime.ready: false` | 서비스가 아직 포트 8080에 바인딩 전. 몇 초 후 재확인, `fly sprites exec -o $ORG -s $SPRITE -- python3 /home/sprite/ops-elf/server.py --port 8080`로 직접 실행해 오류 확인. |
| URL이 로그인 페이지로 리다이렉트 | `--url-auth public` 미적용. 6번 다시 실행. |
| 자동화가 안 돔 | `fly sprites automations get`에서 `last_skip_reason`·`last_error` 확인. 수동 `fly sprites automations run`으로 테스트. |
| 파일을 밀어넣은 뒤 쓰기 오류(권한) | `sudo chown -R sprite:sprite /home/sprite/ops-elf` 실행. |

---

## 10. 사용자 게이트 (이 가이드에서 사람이 해야 하는 것)

| 단계 | 누가 | 내용 |
|---|---|---|
| 0 | **사용자** | `fly auth login` (브라우저 OAuth) — 금고에 fly.io 로그인 저장돼 있지 않음 |
| 1 | **사용자** | GitHub 공개 레포 `ops-elf` 생성 + `git push` |
| 3 | **사용자** | 대시보드에서 GitHub OAuth 승인 · OpenRouter managed/BYOK 연결 · 정책 저장 클릭 |
| 6 | 사용자/에이전트 | 공개 전환 명령 1줄(`--url-auth public`) — 에이전트가 flyctl 로그인만 있으면 실행 가능 |
| 제출 | **사용자** | ① X/Bluesky 게시(§SUBMISSION_DRAFT §3) ② 제출 폼 작성(§SUBMISSION_DRAFT §1) ③ 제출 |

---

## 11. (부록) 로컬에서 먼저 보기

```bash
# 로컬, 이 폴더에서 — 키 없이 데모 (빨간 스웨터)
python3 server.py --demo                 # http://localhost:8080
python3 server.py --demo --scenario green
python3 -m unittest discover -s tests -v # 12개 오프라인 테스트
```
