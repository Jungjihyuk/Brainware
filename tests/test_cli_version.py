"""`brainware --version`: 설치된 버전 한 줄을 내고 0으로 끝난다."""

from __future__ import annotations

import pytest

from brainware import __version__
from brainware.interfaces.cli import main


def test_version_prints_one_line_and_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as done:
        main(["--version"])
    assert done.value.code == 0
    assert capsys.readouterr().out == f"brainware {__version__}\n"


def test_help_lists_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["-h"])
    assert "--version" in capsys.readouterr().out
