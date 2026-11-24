# AC-S2 증거 — 원천을 쓰는 경로가 없다

상태: ✅ (2026-11-25, P0). 테스트는 매 바퀴의 `pytest`(AC-Q1)에서 다시 돈다. 코드가 늘면 같은 테스트가 새 코드도 막는다.

## 장치
- 파일 쓰기는 `src/brainware/store/__init__.py`의 `save_record` 한 곳뿐이다. 쓰기 전에 기록 폴더가 볼트 밖인지, 대상이 기록 폴더 안인지 확인한다
- Notion 호출은 `src/brainware/sources/notion_http.py`의 `request` 관문만 쓴다. 허용: `GET` 전부, `POST /v1/search`, `POST /v1/databases/{id}/query`. 그 밖의 요청은 **보내기 전에** 거부한다

## 테스트 (`tests/test_readonly_guard.py`)
1. 실행 중 가로채기: `open`(쓰기 모드) · `os.open`(쓰기 플래그) · `os.remove/unlink/rename/replace/rmdir/mkdir/makedirs/symlink/truncate/chmod` · `shutil.rmtree/move/copy*`를 모두 기록한다. 범위 탐색 · 읽기 · 지문 · CLI snapshot/compare를 돌린 뒤 **볼트 안 대상 0회**. 대조 실험으로 가로채기가 실제로 잡는지도 본다
2. 정적 검사(AST): 파일을 쓰는 호출은 `store/`에만 있다
3. Notion 관문: 읽기 4가지는 보내고, PATCH · DELETE · PUT · 페이지/DB/댓글 생성 · 경로 우회 · 다른 호스트 9가지는 **0회 전송**

```
$ uv run pytest tests/test_readonly_guard.py -v
test_spy_detects_vault_write PASSED
test_no_vault_writes_during_operations PASSED
test_file_writes_only_in_store PASSED
test_store_refuses_outside_home PASSED
test_notion_reads_allowed[...] PASSED ×4
test_notion_writes_refused[...] PASSED ×9
```

## 코드 검색
```
$ grep -rnE '\.(write_text|write_bytes|unlink|rename|replace|rmdir|mkdir|touch|rmtree)\(|open\([^)]*["'"'"'][wax+]' src/
src/brainware/store/__init__.py:19:    target.parent.mkdir(parents=True, exist_ok=True)
src/brainware/store/__init__.py:21:    tmp.write_text(text, encoding="utf-8")
src/brainware/store/__init__.py:22:    tmp.replace(target)
```
store 밖에는 없다.
