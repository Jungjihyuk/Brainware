"""MCP 도구 목록 도우미: 모델에게 보이는 도구만 센다 (앱 전용 도구는 화면만 부른다)."""

from __future__ import annotations

from typing import Any


def model_tools(tools: list[Any]) -> list[Any]:
    """앱 전용(`_meta.ui.visibility == ["app"]`)을 뺀 도구."""

    def app_only(t: Any) -> bool:
        meta: dict[str, Any] = dict(t.meta or {})
        ui: dict[str, Any] = dict(meta.get("ui") or {})
        return ui.get("visibility") == ["app"]

    return [t for t in tools if not app_only(t)]
