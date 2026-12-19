"""Cloud access is opt-in for each run. Never load local credentials from disk."""
import os
from getpass import getpass

_key: str | None = None


def configure_cloud(enabled: bool) -> None:
    global _key
    _key = None
    # Remove the inherited variable before spawning browsers or media tools.
    value = os.environ.pop("DASHSCOPE_API_KEY", "").strip()
    if not enabled:
        return
    if not value:
        import sys
        if not sys.stdin or not sys.stdin.isatty():
            raise SystemExit("非交互模式请先设置 DASHSCOPE_API_KEY。")
        value = getpass("请输入你自己的百炼 Key（不回显，仅本次有效）：").strip()
    try:
        set_session_key(value)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


def set_session_key(value: str | None) -> None:
    """Replace the key for future requests, without touching browser or disk storage."""
    global _key
    if value is None:
        _key = None
        return
    if not value or len(value) > 512 or not value.isascii() or not value.isprintable() or any(c.isspace() for c in value):
        raise ValueError("请输入有效的百炼 API Key。")
    _key = value


def studio_key() -> str | None:
    return _key
