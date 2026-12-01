"""Brainware: Second Brain 문서를 읽기만 하며 잇고 복습하게 한다."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("brainware")  # 버전은 pyproject.toml 한 곳에만 둔다
except PackageNotFoundError:  # 설치하지 않고 소스만 읽을 때
    __version__ = "0.0.0"
