"""Request-scoped MCP caller context."""
from contextvars import ContextVar
from typing import Optional

acting_user: ContextVar[Optional[str]] = ContextVar("mcp_acting_user", default=None)


def get_acting_user() -> Optional[str]:
    return acting_user.get()
