"""Dry-run/apply repair for LinkedIn conversations hidden before pre-lead creation."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models import (
    InteractionORM,
    LeadORM,
    LinkedInConversationORM,
    LinkedInMessageORM,
    TaskORM,
    UserORM,
)
from apps.api.services import linkedin as linkedin_service
from packages.core.models.lead import LeadStage
from packages.core.models.task import TaskStatus
from packages.core.models.linkedin import (
    DEGREE_FIRST,
    canonical_linkedin_profile_url,
    normalize_connection_degree,
)


def _plan_hash(plan: dict) -> str:
    payload = {
        "unlinked": plan.get("unlinked", []),
        "stage_resets": plan.get("stage_resets", []),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]


async def load_linkedin_repair_plan(session: AsyncSession) -> dict:
    conversations_result = await session.execute(
        select(LinkedInConversationORM)
        .where(
            LinkedInConversationORM.lead_id.is_(None),
            LinkedInConversationORM.thread_key != "thread:new",
        )
        .order_by(LinkedInConversationORM.created_at, LinkedInConversationORM.id)
    )
    unlinked: list[dict] = []
    for conversation in conversations_result.scalars().all():
        messages_result = await session.execute(
            select(LinkedInMessageORM).where(
                LinkedInMessageORM.conversation_id == conversation.id
            )
        )
        messages = list(messages_result.scalars().all())
        has_inbound = any(message.direction == "inbound" for message in messages)
        name = linkedin_service._clean_profile_name(conversation.participant_name)
        profile_url = canonical_linkedin_profile_url(conversation.participant_linkedin_url)
        existing_lead = None
        if profile_url:
            existing_lead = await linkedin_service._find_lead_by_linkedin(session, profile_url)
        if existing_lead is None and name:
            candidate, ambiguous = await linkedin_service._find_lead_by_name(session, name)
            if candidate is not None and not ambiguous and not (candidate.contact_info or {}).get(
                "linkedin"
            ):
                existing_lead = candidate
        degree = normalize_connection_degree(conversation.connection_degree)
        unlinked.append(
            {
                "conversation_id": str(conversation.id),
                "user_id": str(conversation.user_id),
                "participant_name": name or conversation.participant_name or "",
                "participant_linkedin_url": profile_url,
                "connection_degree": degree,
                "messages": len(messages),
                "has_inbound": has_inbound,
                "action": "link" if existing_lead is not None else "create",
                "existing_lead_id": str(existing_lead.id) if existing_lead else None,
                "existing_lead_name": existing_lead.name if existing_lead else None,
                "proposed_stage": "contacted" if has_inbound else "new",
                "proposed_pre_lead_tag": degree != DEGREE_FIRST,
            }
        )

    leads_result = await session.execute(
        select(LeadORM).where(LeadORM.stage == LeadStage.CONTACTED)
    )
    stage_resets: list[dict] = []
    for lead in leads_result.scalars().all():
        tags = {str(tag) for tag in (lead.tags or [])}
        if tags & {"respondeu", "convite-enviado", "conexao-aceita"}:
            continue
        conv_result = await session.execute(
            select(LinkedInConversationORM).where(
                LinkedInConversationORM.lead_id == lead.id
            )
        )
        conversation = conv_result.scalars().first()
        if conversation is None:
            continue
        messages_result = await session.execute(
            select(LinkedInMessageORM)
            .where(LinkedInMessageORM.conversation_id == conversation.id)
            .order_by(LinkedInMessageORM.sent_at)
        )
        messages = list(messages_result.scalars().all())
        if not messages or any(message.direction == "inbound" for message in messages):
            continue
        touches_result = await session.execute(
            select(InteractionORM).where(InteractionORM.lead_id == lead.id)
        )
        touches = list(touches_result.scalars().all())
        if not touches or any(
            touch.type != "linkedin" or touch.summary != "Mensagem enviada via LinkedIn"
            for touch in touches
        ):
            continue
        tasks_result = await session.execute(
            select(TaskORM).where(TaskORM.lead_id == lead.id)
        )
        tasks = list(tasks_result.scalars().all())
        if any(
            task.status != TaskStatus.PENDING
            or not (task.title or "").startswith("Follow up with ")
            for task in tasks
        ):
            continue
        stage_resets.append(
            {
                "lead_id": str(lead.id),
                "lead_name": lead.name,
                "conversation_id": str(conversation.id),
                "current_stage": "contacted",
                "proposed_stage": "new",
                "outbound_messages": len(messages),
                "message_ids": [str(message.id) for message in messages],
                "touch_ids": [str(touch.id) for touch in touches],
                "task_ids": [str(task.id) for task in tasks],
            }
        )

    summary = {
        "unlinked": len(unlinked),
        "unlinked_create": sum(1 for item in unlinked if item["action"] == "create"),
        "unlinked_link": sum(1 for item in unlinked if item["action"] == "link"),
        "unlinked_with_inbound": sum(1 for item in unlinked if item["has_inbound"]),
        "stage_resets": len(stage_resets),
    }
    plan = {"summary": summary, "unlinked": unlinked, "stage_resets": stage_resets}
    plan["plan_hash"] = _plan_hash(plan)
    return plan


def report_for_dry_run(plan: dict) -> dict:
    return {
        "mode": "dry-run",
        "plan_hash": plan["plan_hash"],
        "summary": plan["summary"],
        "unlinked": plan["unlinked"],
        "stage_resets": plan["stage_resets"],
    }


async def apply_linkedin_repair_plan(session: AsyncSession, plan: dict) -> dict:
    created = 0
    linked = 0
    skipped_unlinked = 0
    for item in plan.get("unlinked", []):
        conversation = await session.get(
            LinkedInConversationORM, UUID(item["conversation_id"])
        )
        user = await session.get(UserORM, item["user_id"])
        if conversation is None or user is None or conversation.lead_id is not None:
            skipped_unlinked += 1
            continue
        if item["action"] == "link":
            linked += 1
        else:
            created += 1
        lead = await linkedin_service.import_conversation(session, user, conversation.id)
        if item.get("has_inbound"):
            settings = await linkedin_service.get_or_create_settings(session, user.id)
            refreshed = await linkedin_service.get_conversation(session, user, conversation.id)
            await linkedin_service._apply_conversation_baseline(
                session,
                user=user,
                settings=settings,
                conversation=refreshed,
                lead=lead,
                now=linkedin_service._utcnow(),
            )
            await session.flush()

    reset_count = 0
    for item in plan.get("stage_resets", []):
        lead = await session.get(LeadORM, UUID(item["lead_id"]))
        if lead is None or lead.stage != LeadStage.CONTACTED:
            continue
        lead.stage = LeadStage.NEW
        lead.contacted_at = None
        lead.updated_at = linkedin_service._utcnow()
        for message_id in item.get("message_ids", []):
            message = await session.get(LinkedInMessageORM, UUID(message_id))
            if message is not None:
                message.is_history = True
        for touch_id in item.get("touch_ids", []):
            touch = await session.get(InteractionORM, UUID(touch_id))
            if touch is not None:
                await session.delete(touch)
        for task_id in item.get("task_ids", []):
            task = await session.get(TaskORM, UUID(task_id))
            if task is not None:
                await session.delete(task)
        reset_count += 1
    await session.commit()
    return {
        "mode": "apply",
        "plan_hash": plan.get("plan_hash"),
        "leads_created": created,
        "leads_linked": linked,
        "skipped_unlinked": skipped_unlinked,
        "stage_resets": reset_count,
    }
