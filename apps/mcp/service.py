"""Tool logic for the AntLeads MCP server."""
from typing import Optional

from apps.mcp.client import AntLeadsClient
from apps.mcp.context import get_acting_tag, get_acting_user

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
INTERACTION_TYPES = ["call", "email", "whatsapp", "linkedin", "meeting", "note"]


def _validate_choice(value: Optional[str], allowed: list[str], field: str) -> None:
    if value is not None and value not in allowed:
        raise ValueError(f"Invalid {field}: {value!r}. Allowed values: {', '.join(allowed)}")


def list_leads(
    client: AntLeadsClient,
    search: Optional[str] = None,
    stage: Optional[str] = None,
    source: Optional[str] = None,
    owner: Optional[str] = None,
    limit: int = 50,
) -> dict:
    """List leads with optional filters."""
    _validate_choice(stage, STAGES, "stage")
    _validate_choice(source, SOURCES, "source")
    return client.list_leads(
        search=search, stage=stage, source=source, owner=owner, limit=limit
    )


def get_lead(client: AntLeadsClient, lead_id: str) -> dict:
    """Return a single lead with contact info and interactions."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    return client.get_lead(lead_id.strip())


def create_lead(
    client: AntLeadsClient,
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
    agent_tag: Optional[str] = None,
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
    contact_info = {
        key: value
        for key, value in {
            "email": email,
            "phone": phone,
            "company": company,
            "title": title,
            "sector": sector,
            "city": city,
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
    if notes is not None:
        payload["notes"] = notes
    created = client.create_lead(payload)
    return {"lead": created}


def update_lead(
    client: AntLeadsClient,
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
        "tags": tags,
        "notes": notes,
    }.items():
        if value is not None:
            updates[field] = value

    contact_updates = {
        key: value
        for key, value in {
            "email": email,
            "phone": phone,
            "company": company,
            "title": title,
            "sector": sector,
            "city": city,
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
    date: Optional[str] = None,
) -> dict:
    """Register an interaction on a lead."""
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id is required")
    if not text or not text.strip():
        raise ValueError("text is required")
    _validate_choice(interaction_type, INTERACTION_TYPES, "interaction_type")
    interaction = client.add_interaction(
        lead_id.strip(), interaction_type, text.strip(), date=date
    )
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
        "notes": {
            "stages": "lost includes archived, non-responsive leads and lost deals",
            "score": "integer from 0 to 100",
            "next_action_date": "YYYY-MM-DD or empty string to clear",
            "owner": "team user or responsible name already used in AntLeads",
            "tags": "list of strings",
        },
    }
