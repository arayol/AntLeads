"""Request-scoped MCP caller context."""
from contextvars import ContextVar
from typing import Optional

acting_user: ContextVar[Optional[str]] = ContextVar("mcp_acting_user", default=None)
acting_tag: ContextVar[Optional[str]] = ContextVar("mcp_acting_tag", default=None)
acting_scopes: ContextVar[list[str]] = ContextVar("mcp_acting_scopes", default=["leads:read", "leads:write"])


def get_acting_user() -> Optional[str]:
    return acting_user.get()


def get_acting_tag() -> Optional[str]:
    return acting_tag.get()


def get_acting_scopes() -> list[str]:
    return acting_scopes.get()
