"""AntLeads MCP server (stdio and Streamable HTTP)."""
import asyncio
import os
from typing import Any, Optional

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from starlette.responses import JSONResponse

from apps.mcp import service
from apps.mcp.client import AntLeadsClient, AntLeadsError
from apps.mcp.context import acting_scopes, acting_tag, acting_user

mcp = MCPServer(
    "AntLeads",
    instructions=(
        "AntLeads lead management CRM. Use list_leads/get_lead to read leads, create_lead/update_lead "
        "to change them, add_lead_interaction to append interactions, delete_lead to remove a lead, "
        "list_team_users to see responsibles and list_lead_options to see valid stage, source and "
        "interaction values. The former 'archived' stage is merged into 'lost'."
    ),
    version="0.1.0",
)


def _client() -> AntLeadsClient:
    return AntLeadsClient()


@mcp.tool()
def list_leads(
    search: Optional[str] = None,
    stage: Optional[str] = None,
    source: Optional[str] = None,
    owner: Optional[str] = None,
    limit: int = 50,
) -> dict[str, Any]:
    """List leads, optionally filtered by search (name/company/email), stage, source or owner."""
    require_scope("leads:read")
    return service.list_leads(_client(), search=search, stage=stage, source=source, owner=owner, limit=limit)


@mcp.tool()
def get_lead(lead_id: str) -> dict[str, Any]:
    """Get one lead by ID, including contact info and interactions."""
    require_scope("leads:read")
    return service.get_lead(_client(), lead_id)


@mcp.tool()
def create_lead(
    name: str,
    source: str = "referral",
    stage: str = "new",
    score: Optional[int] = None,
    estimated_value: Optional[float] = None,
    owner: Optional[str] = None,
    next_action_date: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    company: Optional[str] = None,
    title: Optional[str] = None,
    sector: Optional[str] = None,
    city: Optional[str] = None,
    tags: Optional[list[str]] = None,
    notes: Optional[str] = None,
    ctx: Context = None,
) -> dict[str, Any]:
    """Create a lead. source: web_form, referral, event, google_ads, linkedin, landing_page, meta_ads, tiktok_ads, import, direct, other. stage: new, contacted, qualified, proposal, won, lost. score is 0-100; when omitted it is calculated by the scoring algorithm. next_action_date is YYYY-MM-DD. owner defaults to the authenticated API key user when omitted."""
    require_scope("leads:write")
    return service.create_lead(
        _client(),
        name=name,
        source=source,
        stage=stage,
        score=score,
        estimated_value=estimated_value,
        owner=owner,
        next_action_date=next_action_date,
        email=email,
        phone=phone,
        company=company,
        title=title,
        sector=sector,
        city=city,
        tags=tags,
        notes=notes,
        agent_tag=detect_client_tag(ctx),
    )


@mcp.tool()
def update_lead(
    lead_id: str,
    name: Optional[str] = None,
    source: Optional[str] = None,
    stage: Optional[str] = None,
    score: Optional[int] = None,
    estimated_value: Optional[float] = None,
    owner: Optional[str] = None,
    next_action_date: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    company: Optional[str] = None,
    title: Optional[str] = None,
    sector: Optional[str] = None,
    city: Optional[str] = None,
    tags: Optional[list[str]] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Update only the provided fields of a lead. stage: new, contacted, qualified, proposal, won, lost. score is 0-100. next_action_date is YYYY-MM-DD or empty string to clear. Contact fields are merged with the existing contact_info."""
    require_scope("leads:write")
    return service.update_lead(
        _client(),
        lead_id=lead_id,
        name=name,
        source=source,
        stage=stage,
        score=score,
        estimated_value=estimated_value,
        owner=owner,
        next_action_date=next_action_date,
        email=email,
        phone=phone,
        company=company,
        title=title,
        sector=sector,
        city=city,
        tags=tags,
        notes=notes,
    )


@mcp.tool()
def add_lead_interaction(
    lead_id: str,
    interaction_type: str,
    text: str,
    date: Optional[str] = None,
) -> dict[str, Any]:
    """Register an interaction on a lead. interaction_type: call, email, whatsapp, linkedin, meeting, note. date is YYYY-MM-DD (defaults to today)."""
    require_scope("leads:write")
    return service.add_lead_interaction(
        _client(),
        lead_id=lead_id,
        interaction_type=interaction_type,
        text=text,
        date=date,
    )


@mcp.tool()
def delete_lead(lead_id: str) -> dict[str, Any]:
    """Permanently delete a lead by ID. This cannot be undone."""
    require_scope("leads:write")
    return service.delete_lead(_client(), lead_id)


@mcp.tool()
def list_team_users() -> dict[str, Any]:
    """List team usernames/responsible names that can be assigned to leads."""
    require_scope("leads:read")
    return service.list_team_users(_client())


@mcp.tool()
def get_lead_stats() -> dict[str, Any]:
    """Return aggregate lead statistics (totals by stage/source/priority, average score, total value)."""
    require_scope("leads:read")
    return service.get_lead_stats(_client())


@mcp.tool()
def list_lead_options() -> dict[str, Any]:
    """Return valid stages, sources, interaction types and field hints for the lead tools."""
    return service.list_lead_options()


def detect_client_tag(ctx: Context) -> Optional[str]:
    """Identify Claude/Gemini/other MCP clients from initialize clientInfo."""
    try:
        params = ctx.session.client_params
        data = params.model_dump(by_alias=True) if hasattr(params, "model_dump") else {}
        info = data.get("clientInfo") or data.get("client_info") or {}
        name = str(info.get("name") or "").strip()
    except Exception:
        name = ""
    lowered = name.lower()
    if "claude" in lowered:
        return "Claude"
    if "gemini" in lowered:
        return "Gemini"
    if "chatgpt" in lowered or "openai" in lowered:
        return "ChatGPT"
    return None


def require_scope(scope: str) -> None:
    scopes = acting_scopes.get()
    if scope not in scopes:
        raise PermissionError(f"API key does not have the required scope: {scope}")


class BearerAuthMiddleware:
    """Require an individual API key Bearer token on every HTTP request."""

    def __init__(
        self,
        app,
        client: AntLeadsClient,
    ):
        self.app = app
        self.client = client

    async def _is_valid(self, provided: str):
        if not provided:
            return False, 401, "Missing Authorization Bearer token.", None, None, None
        try:
            info = await asyncio.to_thread(self.client.verify_mcp_key, provided)
            return (
                True,
                200,
                "",
                (info.get("username") or None),
                (info.get("name") or None),
                info.get("scopes") or ["leads:read", "leads:write"],
            )
        except AntLeadsError as exc:
            status = exc.status_code if exc.status_code in (401, 403, 429) else 503
            message = str(exc)
            if ":" in message:
                message = message.split(":", 1)[1].strip()
            return False, status, message, None, None, None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {
                key.decode("latin-1").lower(): value.decode("latin-1")
                for key, value in scope.get("headers", [])
            }
            header = headers.get("authorization", "")
            provided = header[7:].strip() if header.lower().startswith("bearer ") else ""
            valid, status, detail, username, tag, scopes = await self._is_valid(provided)
            if not valid:
                response_headers = {"WWW-Authenticate": "Bearer"}
                if status == 429:
                    response_headers["Retry-After"] = "60"
                response = JSONResponse(
                    {"error": "unauthorized" if status != 429 else "rate_limited", "detail": detail},
                    status_code=status,
                    headers=response_headers,
                )
                await response(scope, receive, send)
                return
            user_token = acting_user.set(username) if username else None
            tag_token = acting_tag.set(tag) if tag else None
            scope_token = acting_scopes.set(scopes) if scopes else None
            try:
                await self.app(scope, receive, send)
            finally:
                if user_token is not None:
                    acting_user.reset(user_token)
                if tag_token is not None:
                    acting_tag.reset(tag_token)
                if scope_token is not None:
                    acting_scopes.reset(scope_token)
            return
        await self.app(scope, receive, send)


def create_http_app(client: AntLeadsClient):
    """Build the Streamable HTTP ASGI app protected by individual Bearer API keys."""
    inner_app = mcp.streamable_http_app(streamable_http_path="/mcp", host="0.0.0.0")
    return BearerAuthMiddleware(inner_app, client)


def main() -> None:
    transport = os.environ.get("MCP_TRANSPORT", "streamable-http")
    if transport == "stdio":
        mcp.run(transport="stdio")
        return
    host = os.environ.get("MCP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_PORT", "8001"))
    app = create_http_app(AntLeadsClient())
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
