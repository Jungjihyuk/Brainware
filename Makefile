# Brainware 개발용 명령 — `make` 또는 `make help`로 목록을 본다.
SHELL := /bin/bash
.PHONY: help check release mcpb

help:
	@echo "make check                   확인 네 가지 — 포맷 · 린트 · 타입 검사 · 테스트"
	@echo "make mcpb                    Claude Desktop 묶음 만들기 → dist/brainware-<버전>.mcpb (Node.js의 npx 필요)"
	@echo "make release VERSION=0.2.0   배포 — 안전 확인 → 확인 네 가지 → CHANGELOG에 버전 찍기 → uv version · 플러그인 판 → 커밋 · 태그 → push"
	@echo "                             (태그가 올라가면 GitHub Actions가 PyPI에 올린다. PyPI에 그 판이 보인 뒤에 main을 올린다 —"
	@echo "                              마켓(main의 plugin/)이 아직 없는 판을 가리키지 않게. 먼저 CHANGELOG.md의 [Unreleased]에 바뀐 점을 적는다)"

check:
	uv run ruff format --check .
	uv run ruff check .
	uv run pyright
	uv run pytest -q

mcpb:
	uv run python scripts/build_mcpb.py

release:
	@test -n "$(VERSION)" || { echo "✖ 버전을 주세요: make release VERSION=0.2.0"; exit 1; }
	@test "$$(git branch --show-current)" = main || { echo "✖ main 브랜치에서만 배포합니다"; exit 1; }
	@test -z "$$(git status --porcelain)" || { echo "✖ 커밋하지 않은 변경이 있습니다 — 커밋하거나 치운 뒤 다시"; exit 1; }
	@git fetch -q origin main && git merge-base --is-ancestor origin/main HEAD \
		|| { echo "✖ GitHub의 main에 이쪽에 없는 커밋이 있습니다 — pull 먼저 (아직 안 올린 커밋은 괜찮다: 배포 push 때 같이 올라간다)"; exit 1; }
	@! git rev-parse -q --verify "refs/tags/v$(VERSION)" >/dev/null || { echo "✖ 태그 v$(VERSION)가 이미 있습니다"; exit 1; }
	uv run python scripts/changelog.py $(VERSION)
	uv version $(VERSION)
	uv run python scripts/plugin_version.py $(VERSION)
# 버전을 올린 뒤에 확인한다 (GitHub에서 도는 것과 같은 상태). 실패하면 바꾼 파일을 되돌린다
	@$(MAKE) check || { git checkout -- CHANGELOG.md pyproject.toml uv.lock plugin; echo "✖ 확인 실패 — CHANGELOG · 버전을 되돌렸습니다. 고친 뒤 다시"; exit 1; }
	git commit -qam "chore: Brainware $(VERSION) 배포"
	git tag -a v$(VERSION) -m "Brainware $(VERSION)"
	@echo "✔ 커밋 'chore: Brainware $(VERSION) 배포' · 태그 v$(VERSION)"
# main과 태그를 한 번에 올리면 GitHub가 태그 이벤트를 놓칠 때가 있어 (release가 안 돎) 따로 올린다.
# 태그를 먼저 올리고 PyPI에 그 판이 보인 뒤 main을 올린다 — main의 plugin/이 곧 마켓이라,
# 먼저 올리면 그사이 플러그인을 받은 사람의 uvx가 아직 없는 판을 찾지 못한다
	@read -r -p "GitHub에 push할까요? 태그가 올라가면 PyPI 배포가 시작됩니다 [y/N] " ans; \
	if [ "$$ans" != y ]; then echo "push하지 않았습니다. 나중에: git push origin v$(VERSION) → PyPI에 보이면 git push origin main"; exit 0; fi; \
	git push origin "v$(VERSION)" || exit 1; \
	echo "PyPI에 brainware $(VERSION)이 보일 때까지 기다립니다 (최대 15분)"; \
	for i in $$(seq 60); do curl -fsS -o /dev/null "https://pypi.org/pypi/brainware/$(VERSION)/json" && break; sleep 15; done; \
	if curl -fsS -o /dev/null "https://pypi.org/pypi/brainware/$(VERSION)/json"; then git push origin main; \
	else echo "✖ PyPI에 아직 없습니다 — GitHub Actions의 release를 본 뒤: git push origin main"; exit 1; fi
