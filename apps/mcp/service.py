"""Tool logic for the AntLeads MCP server."""

from apps.mcp.client import AntLeadsClient
from apps.mcp.context import get_acting_tag, get_acting_user
from packages.core.models.lead import normalize_linkedin_url

STAGES = ["new", "contacted", "qualified", "proposal", "won", "lost"]
SOURCES = [
    "web_form",
    "referral",
    "event",
    "google_ads",
    "linkedin",
    "landing_page",
    "meta_ads",
    "tiktok_ads",
    "import",
    "direct",
    "other",
]
INTERACTION_TYPES = [
    "call",
    "email",
    "whatsapp",
    "linkedin",
    "linkedin_inmail",
    "meeting",
    "phone",
    "note",
]
TOUCH_CHANNELS = ["linkedin", "linkedin_inmail", "email", "whatsapp", "phone", "meeting"]


def _validate_choice(value: str | None, allowed: list[str], field: str) -> None:
    if value is not None and value not in allowed:
        raise ValueError(f"Invalid {field}: {value!r}. Allowed values: {', '.join(allowed)}")


def _normalize_touches(touches: list[dict] | None) -> list[dict] | None:
    if touches is None:
        return None
    if not isinstance(touches, list):
        raise ValueError("touches must be a list of objects")
    normalized: list[dict] = []
    for item in touches:
        if not isinstance(item, dict):
            raise ValueError("Each touch must be an object")
        channel = item.get("channel") or item.get("canal") or item.get("type")
        if not channel:
            raise ValueError("touch channel is required")
        channel = str(channel).strip()
        _validate_choice(channel, INTERACTION_TYPES, "touch channel")
        touch: dict = {
            "type": channel,
            "text": str(item.get("text") or item.get("texto") or ""),
        }
        date = item.get("date") or item.get("data")
        summary = item.get("summary") or item.get("resumo")
        if date:
            touch["date"] = str(date)
        if summary:
            touch["summary"] = str(summary)
        normalized.append(touch)
    return normalized


def list_leads(
    client: AntLeadsClient,
    search: str | None = None,
    stage: str | None = None,
    source: str | None = None,
    owner: str | None = None,
    limit: int = 50,
) -> dict:
    """List leads with optional filters."""
    _validate_choice(stage, STAGES, "stage")
    _validate_choice(source, SOURCES, "source")
    return client.list_leads(search=search, stage=stage, source=source, owner=owner, limit=limit)


def get_lead(client: AntLeadsClient, lead_id: str) -> dict:
    """Return a single lead with contact info and touches/interactions."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    lead = client.get_lead(lead_id.strip())
    if isinstance(lead, dict):
        lead = {
            **lead,
            "touches": lead.get("interactions", []),
            "proximaMensagem": lead.get("proximaMensagem", lead.get("next_message")),
        }
    return lead


def create_lead(
    client: AntLeadsClient,
    name: str,
    source: str = "referral",
    stage: str = "new",
    score: int | None = None,
    estimated_value: float | None = None,
    owner: str | None = None,
    next_action_date: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company: str | None = None,
    title: str | None = None,
    sector: str | None = None,
    city: str | None = None,
    linkedin: str | None = None,
    site: str | None = None,
    website: str | None = None,
    aniversario: str | None = None,
    next_message: str | None = None,
    proximaMensagem: str | None = None,
    touches: list[dict] | None = None,
    tags: list[str] | None = None,
    notes: str | None = None,
    agent_tag: str | None = None,
) -> dict:
    """Create a lead. stage must be one of new/contacted/qualified/proposal/won/lost."""
    if not name or not name.strip():
        raise ValueError("name is required")
    if owner is None:
        owner = get_acting_user()
    _validate_choice(source, SOURCES, "source")
    _validate_choice(stage, STAGES, "stage")
    if score is not None and (score < 0 or score > 100):
        raise ValueError("score must be between 0 and 100")
    if estimated_value is not None and estimated_value < 0:
        raise ValueError("estimated_value must be zero or greater")
    next_message = proximaMensagem if proximaMensagem is not None else next_message
    if next_message is not None and len(next_message) > 2000:
        raise ValueError("proximaMensagem must be at most 2000 characters")
    contact_info = {
        key: value
        for key, value in {
            "email": email,
            "phone": phone,
            "company": company,
            "title": title,
            "sector": sector,
            "city": city,
            "linkedin": normalize_linkedin_url(linkedin) if linkedin is not None else None,
            "site": site,
            "website": website,
            "aniversario": aniversario,
        }.items()
        if value is not None
    }
    lead_tags = list(tags or [])
    tag = (agent_tag or get_acting_tag() or "").strip()
    if tag and tag.lower() not in {item.lower() for item in lead_tags}:
        lead_tags.append(tag)
    payload = {
        "name": name.strip(),
        "source": source,
        "stage": stage,
        "contact_info": contact_info,
        "tags": lead_tags,
    }
    if score is not None:
        payload["score"] = score
    if estimated_value is not None:
        payload["estimated_value"] = estimated_value
    if owner is not None:
        payload["owner"] = owner
    if next_action_date is not None:
        payload["next_action_date"] = next_action_date or None
    if next_message is not None:
        payload["next_message"] = next_message or None
    if touches is not None:
        payload["touches"] = _normalize_touches(touches)
    if notes is not None:
        payload["notes"] = notes
    created = client.create_lead(payload)
    return {"lead": created}


def update_lead(
    client: AntLeadsClient,
    lead_id: str,
    name: str | None = None,
    source: str | None = None,
    stage: str | None = None,
    score: int | None = None,
    estimated_value: float | None = None,
    owner: str | None = None,
    next_action_date: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    company: str | None = None,
    title: str | None = None,
    sector: str | None = None,
    city: str | None = None,
    linkedin: str | None = None,
    site: str | None = None,
    website: str | None = None,
    aniversario: str | None = None,
    next_message: str | None = None,
    proximaMensagem: str | None = None,
    touches: list[dict] | None = None,
    tags: list[str] | None = None,
    notes: str | None = None,
) -> dict:
    """Update fields of an existing lead; contact fields are merged into contact_info."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    _validate_choice(source, SOURCES, "source")
    _validate_choice(stage, STAGES, "stage")
    if score is not None and (score < 0 or score > 100):
        raise ValueError("score must be between 0 and 100")
    if estimated_value is not None and estimated_value < 0:
        raise ValueError("estimated_value must be zero or greater")
    next_message = proximaMensagem if proximaMensagem is not None else next_message
    if next_message is not None and len(next_message) > 2000:
        raise ValueError("proximaMensagem must be at most 2000 characters")

    existing = client.get_lead(lead_id.strip())
    updates = {}
    for field, value in {
        "name": name.strip() if isinstance(name, str) else name,
        "source": source,
        "stage": stage,
        "score": score,
        "estimated_value": estimated_value,
        "owner": owner,
        "next_action_date": next_action_date,
        "next_message": next_message,
        "tags": tags,
        "notes": notes,
    }.items():
        if value is not None:
            updates[field] = value
    if touches is not None:
        updates["touches"] = _normalize_touches(touches)

    contact_updates = {
        key: value
        for key, value in {
            "email": email,
            "phone": phone,
            "company": company,
            "title": title,
            "sector": sector,
            "city": city,
            "linkedin": normalize_linkedin_url(linkedin) if linkedin is not None else None,
            "site": site,
            "website": website,
            "aniversario": aniversario,
        }.items()
        if value is not None
    }
    if contact_updates:
        contact_info = dict(existing.get("contact_info") or {})
        contact_info.update(contact_updates)
        updates["contact_info"] = contact_info

    if not updates:
        raise ValueError("No fields to update were provided")
    updated = client.update_lead(lead_id.strip(), updates)
    return {"lead": updated}


def add_lead_interaction(
    client: AntLeadsClient,
    lead_id: str,
    interaction_type: str,
    text: str,
    date: str | None = None,
    summary: str | None = None,
) -> dict:
    """Register a touch/interaction on a lead."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    if not text or not text.strip():
        raise ValueError("text is required")
    _validate_choice(interaction_type, INTERACTION_TYPES, "interaction_type")
    kwargs: dict = {"date": date}
    if summary is not None:
        kwargs["summary"] = summary.strip()
    interaction = client.add_interaction(lead_id.strip(), interaction_type, text.strip(), **kwargs)
    return {"interaction": interaction}


def delete_lead(client: AntLeadsClient, lead_id: str) -> dict:
    """Permanently delete a lead."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    client.delete_lead(lead_id.strip())
    return {"deleted": True, "lead_id": lead_id.strip()}


def list_team_users(client: AntLeadsClient) -> dict:
    """Return team usernames/responsible names."""
    return client.list_team_users()


def get_lead_stats(client: AntLeadsClient) -> dict:
    """Return aggregate lead statistics."""
    return client.get_stats()


def list_lead_options() -> dict:
    """Return valid values and field hints for lead tools."""
    return {
        "stages": STAGES,
        "sources": SOURCES,
        "interaction_types": INTERACTION_TYPES,
        "touch_channels": TOUCH_CHANNELS,
        "notes": {
            "stages": "lost includes archived, non-responsive leads and lost deals",
            "score": "integer from 0 to 100",
            "next_action_date": "YYYY-MM-DD or empty string to clear",
            "next_message": "draft/guidance for the next outreach, max 2000 chars",
            "linkedin": "LinkedIn profile URL in contact_info.linkedin (normalized https://www.linkedin.com/...)",
            "site": "company website URL in contact_info.site",
            "website": "company website URL in contact_info.website (alias for site)",
            "aniversario": "short birthday text in contact_info.aniversario, e.g. '16 de outubro'",
            "proximaMensagem": "next outreach draft; alias next_message, max 2000 chars",
            "touches": "list of {type/channel, date, summary, text} appended to lead history",
            "owner": "team user or responsible name already used in AntLeads",
            "tags": "list of strings",
        },
    }
