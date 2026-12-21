"""Request-scoped MCP caller context."""
from contextvars import ContextVar
from typing import Optional

acting_user: ContextVar[Optional[str]] = ContextVar("mcp_acting_user", default=None)
acting_tag: ContextVar[Optional[str]] = ContextVar("mcp_acting_tag", default=None)


def get_acting_user() -> Optional[str]:
    return acting_user.get()


def get_acting_tag() -> Optional[str]:
    return acting_tag.get()
