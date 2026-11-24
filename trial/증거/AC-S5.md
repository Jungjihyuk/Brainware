# AC-S5 증거 — 로컬 화면은 127.0.0.1에서만, 열쇠 · 출처 검사

상태: ✅ (2026-11-25, P0)

## 장치 (`src/brainware/surfaces/web/server.py`)
- 127.0.0.1 에만 묶는다. `0.0.0.0` · `::` · `localhost` · 다른 주소는 만들 때 거부(`NotLoopbackError`)
- 실행마다 새 열쇠(`secrets.token_urlsafe(32)`). `?key=`로 처음 열면 **303으로 HttpOnly · SameSite=Strict 쿠키로 옮기고 주소에서 지운다**. API는 `X-Brainware-Key` 헤더나 쿠키
- 열쇠 비교는 `hmac.compare_digest`
- Host 가 `127.0.0.1:<포트>` · `localhost:<포트>`가 아니면 403 (DNS 재바인딩 방지)
- Origin 이 있고 자기 출처가 아니면 403 (GET · POST 모두)
- 요청 로그를 남기지 않는다(열쇠가 담긴 주소가 로그에 남지 않게). CSP `frame-ancestors 'none'`, nosniff, no-store
- `brainware web`도 `config.start()`로 시작 (AC-S3)

## 테스트 (`tests/test_web_security.py`)
열쇠 없음 · 틀린 열쇠(주소 · 헤더 · 쿠키) → 403, 다른 Origin 4가지 → 403, 다른 Host 4가지 → 403, 다른 바인드 주소 5가지 거부, 같은 출처 → 200, 주소 열쇠 → 쿠키, 실행마다 다른 열쇠, 기록 폴더가 볼트 안이면 `brainware web` 거부.
(`test_not_reachable_from_other_interface`는 이 기계에서 hostname이 127.x로 풀려 건너뜀 → 아래 실제 확인으로 대신)

## 실제 확인 (`brainware web --port 8765`, curl)
```
$ lsof -nP -iTCP:8765 -sTCP:LISTEN (듣는 주소)
127.0.0.1:8765
$ 열쇠 없음
403
$ 틀린 열쇠
403
$ 맞는 열쇠
200
$ 맞는 열쇠 + Origin http://evil.example
403
$ 맞는 열쇠 + Host evil.example (DNS 재바인딩)
403
$ 맞는 열쇠 + 자기 Origin
200
$ ?key= 로 열기 → 303 쿠키로 옮김
303
$ LAN 주소 <LAN>:8765 로 접속 (맞는 열쇠)
000
curl exit=7 (7 = 연결 거부)
```
서버 출력:
```
로컬 화면: http://127.0.0.1:8765/?key=<가림>
(이 주소의 열쇠는 이번 실행에서만 쓴다. 끝내려면 Ctrl-C)
```
- 이 바퀴에서 찾은 문제: 출력을 파일로 돌리면 주소가 버퍼에 남아 안 보였다 → `flush=True`로 고침

## 품질 (AC-Q1)
```
$ uv run ruff format --check .
25 files already formatted
$ uv run ruff check .
All checks passed!
$ uv run pyright
0 errors, 0 warnings, 0 informations
$ uv run pytest -q
87 passed, 1 skipped in 7.85s
```
