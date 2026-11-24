# AC-Q2 증거 — 테스트는 실제 볼트 · Notion · 네트워크 없이 돈다

상태: ✅ (2026-11-25)

와이파이를 끄는 대신(시스템 설정은 사람 몫) macOS `sandbox-exec`으로 **바깥 네트워크와 실제 데이터 읽기를 막은 채** pytest를 돌렸다.

프로필:
```
(version 1)
(allow default)
(deny network-outbound (remote ip "*:*"))
(allow network-outbound (remote ip "localhost:*"))
(deny network-outbound (remote unix-socket))
(allow network-outbound (literal "/private/var/run/mDNSResponder"))
(deny file-read* (subpath "/Users/jihyeok/Documents/life/MY_BRAIN"))
(deny file-read* (subpath "/Users/jihyeok/.brainware"))
```
(로컬 화면 테스트가 쓰는 127.0.0.1만 열어 둠)

```
--- 대조: 안에서 정말 막히는지
$ curl https://api.notion.com/v1/users
000 · curl exit=7 (연결 못 함)
$ ls MY_BRAIN
ls: /Users/jihyeok/Documents/life/MY_BRAIN: Operation not permitted
$ ls ~/.brainware
ls: /Users/jihyeok/.brainware: Operation not permitted

--- 그 안에서
$ sandbox-exec -f q2.sb .venv/bin/python -m pytest -q -p no:cacheprovider
179 passed, 1 skipped in 12.66s
```
- 가짜 볼트(`tmp_path`) · 가짜 Notion API(`tests/fake_notion.py`) · 가짜 LanternSpec 프로젝트(`tests/fake_lantern.py`) · 가짜 키체인(실행기 주입)만 쓴다
- 건너뛴 1개는 "다른 네트워크 주소로 로컬 화면에 붙지 못한다" 시험(이 기계에서 다른 주소가 없어서) — AC-S5에서 실제 curl로 대신 확인
