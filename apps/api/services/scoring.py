"""Configurable lead scoring engine with ICP segments, decay and versioned audit."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models import (
    CompanyORM,
    LeadORM,
    LeadScoreAuditORM,
    LinkedInReplyAnalysisORM,
    ScoringConfigVersionORM,
    TaskORM,
)
from packages.core.models.task import TaskStatus, TaskType
from packages.ml.lead_scoring import priority_for_score

SCORE_VERSION = 1
BAND_TAGS = {"frio", "morno", "quente", "prioridade", "cold-lead", "warm-lead", "hot-lead"}
BAND_LABELS = {
    "frio": "frio",
    "morno": "morno",
    "quente": "quente",
    "prioridade": "prioridade",
}

DEFAULT_SCORING_CONFIG = {
    "score_version": SCORE_VERSION,
    "bands": {"warm": 40, "hot": 60, "priority": 80},
    "components": {
        "role": {
            "weights": {
                "decision_maker": 22,
                "director": 18,
                "manager": 13,
                "specialist": 9,
                "unknown": 4,
            }
        },
        "market": {
            "weights": {"high": 23, "medium": 14, "low": 5, "unknown": 6}
        },
        "response": {
            "weights": {
                "meeting_scheduled": 10,
                "positive_strong": 25,
                "positive_deferred": 18,
                "neutral": 10,
                "unclear": 8,
                "social_auto": 3,
                "negative": 0,
            },
            "decay": {"half_after_days": 30, "zero_after_days": 90, "half_factor": 0.5},
        },
        "value": {
            "weights": {
                "above_100k": 15,
                "50k_100k": 12,
                "20k_50k": 9,
                "5k_20k": 5,
                "below_5k": 2,
                "unknown": 8,
            }
        },
        "stage": {
            "weights": {
                "new": 0,
                "contacted": 5,
                "qualified": 10,
                "proposal": 15,
                "won": 15,
                "lost": 0,
            }
        },
    },
    "icp": {"segments": []},
}


def _value(value) -> str | None:
    if value is None:
        return None
    return value.value if hasattr(value, "value") else str(value)


def _to_naive_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def normalize_text(value: str | None) -> str:
    raw = str(value or "")
    ascii_value = (
        unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii").casefold()
    )
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", ascii_value).split())


def _number(value, field: str, *, minimum: float = 0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} deve ser numérico.")
    if value < minimum:
        raise ValueError(f"{field} deve ser maior ou igual a {minimum}.")
    if isinstance(value, float) and math.isnan(value):
        raise ValueError(f"{field} inválido.")
    return value


def _positive_int(value, field: str, *, minimum: int = 1) -> int:
    num = _number(value, field, minimum=minimum)
    if int(num) != num:
        raise ValueError(f"{field} deve ser inteiro.")
    return int(num)


def validate_scoring_config(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Configuração de pontuação inválida.")
    config = copy.deepcopy(raw)
    components = config.get("components")
    if not isinstance(components, dict):
        raise ValueError("Componentes de pontuação ausentes.")

    required_weights = {
        "role": ["decision_maker", "director", "manager", "specialist", "unknown"],
        "market": ["high", "medium", "low", "unknown"],
        "response": [
            "meeting_scheduled",
            "positive_strong",
            "positive_deferred",
            "neutral",
            "unclear",
            "social_auto",
            "negative",
        ],
        "value": ["above_100k", "50k_100k", "20k_50k", "5k_20k", "below_5k", "unknown"],
        "stage": ["new", "contacted", "qualified", "proposal", "won", "lost"],
    }
    for section, keys in required_weights.items():
        block = components.get(section)
        if not isinstance(block, dict) or not isinstance(block.get("weights"), dict):
            raise ValueError(f"Pesos de {section} ausentes.")
        weights = block["weights"]
        if section == "response" and "meeting_scheduled" not in weights:
            weights["meeting_scheduled"] = DEFAULT_SCORING_CONFIG["components"]["response"]["weights"][
                "meeting_scheduled"
            ]
        cleaned = {}
        for key in keys:
            cleaned[key] = int(_number(weights.get(key), f"{section}.{key}"))
        block["weights"] = cleaned

    response = components["response"]
    decay = response.get("decay")
    if not isinstance(decay, dict):
        raise ValueError("Configuração de decaimento ausente.")
    half_days = _positive_int(decay.get("half_after_days"), "decay.half_after_days", minimum=0)
    zero_days = _positive_int(decay.get("zero_after_days"), "decay.zero_after_days", minimum=1)
    if half_days >= zero_days:
        raise ValueError("half_after_days deve ser menor que zero_after_days.")
    factor = _number(decay.get("half_factor"), "decay.half_factor", minimum=0)
    if factor > 1:
        raise ValueError("half_factor deve ser menor ou igual a 1.")
    response["decay"] = {
        "half_after_days": half_days,
        "zero_after_days": zero_days,
        "half_factor": factor,
    }

    bands = config.setdefault("bands", {"warm": 40, "hot": 60, "priority": 80})
    for key, minimum in (("warm", 1), ("hot", 1), ("priority", 1)):
        bands[key] = _positive_int(bands.get(key), f"bands.{key}", minimum=minimum)
    if not bands["warm"] < bands["hot"] < bands["priority"] <= 100:
        raise ValueError("Faixas devem obedecer warm < hot < priority <= 100.")

    max_total = 0
    for section in ("role", "market", "response", "value", "stage"):
        max_total += max(components[section]["weights"].values())
    if max_total != 100:
        raise ValueError(
            f"A soma das notas máximas dos componentes deve ser 100. Configuração atual soma {max_total}."
        )

    icp = config.setdefault("icp", {"segments": []})
    if not isinstance(icp.get("segments"), list):
        raise ValueError("Segmentos ICP devem ser uma lista.")
    seen: set[str] = set()
    segments = []
    market_max = max(components["market"]["weights"].values())
    for index, item in enumerate(icp["segments"]):
        if not isinstance(item, dict):
            raise ValueError(f"Segmento ICP #{index + 1} inválido.")
        name = " ".join(str(item.get("name") or "").split()).strip()
        key = normalize_text(name)
        if not key:
            raise ValueError(f"Segmento ICP #{index + 1} sem nome.")
        if key in seen:
            raise ValueError(f"Segmento ICP duplicado: {name}.")
        seen.add(key)
        level = str(item.get("level") or "medium").lower()
        if level not in {"high", "medium", "low"}:
            raise ValueError(f"Aderência inválida para {name}: use high, medium ou low.")
        synonyms_raw = item.get("synonyms") or []
        if isinstance(synonyms_raw, str):
            synonyms_raw = synonyms_raw.split(",")
        synonyms = []
        seen_synonyms = set()
        for raw_synonym in synonyms_raw:
            synonym = " ".join(str(raw_synonym or "").split()).strip()
            syn_key = normalize_text(synonym)
            if not syn_key or syn_key in seen_synonyms or syn_key == key:
                continue
            seen_synonyms.add(syn_key)
            synonyms.append(synonym[:120])
        custom_score = item.get("custom_score")
        if custom_score is not None and custom_score != "":
            custom_score = int(_number(custom_score, f"custom_score de {name}"))
            if custom_score > market_max:
                raise ValueError(
                    f"Nota própria de {name} não pode ultrapassar a nota máxima de mercado ({market_max})."
                )
        else:
            custom_score = None
        segments.append(
            {
                "name": name[:120],
                "synonyms": synonyms,
                "level": level,
                "custom_score": custom_score,
                "active": bool(item.get("active", True)),
            }
        )
    icp["segments"] = segments
    config["score_version"] = int(config.get("score_version") or SCORE_VERSION)
    return config


def config_hash(config: dict) -> str:
    raw = json.dumps(config, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


async def get_latest_scoring_config(db: AsyncSession) -> ScoringConfigVersionORM:
    result = await db.execute(
        select(ScoringConfigVersionORM).order_by(ScoringConfigVersionORM.version.desc()).limit(1)
    )
    current = result.scalar_one_or_none()
    if current is not None:
        return current
    current = ScoringConfigVersionORM(
        version=1,
        config=validate_scoring_config(DEFAULT_SCORING_CONFIG),
        created_by="system",
        change_summary="Configuração inicial padrão",
        created_at=datetime.utcnow(),
    )
    db.add(current)
    await db.flush()
    return current


async def list_config_versions(db: AsyncSession, limit: int = 50) -> list[ScoringConfigVersionORM]:
    result = await db.execute(
        select(ScoringConfigVersionORM)
        .order_by(ScoringConfigVersionORM.version.desc())
        .limit(max(1, min(limit, 200)))
    )
    return list(result.scalars().all())


def serialize_config_version(version: ScoringConfigVersionORM) -> dict:
    return {
        "id": str(version.id),
        "version": version.version,
        "config": version.config,
        "config_hash": config_hash(version.config or {}),
        "created_by": version.created_by,
        "change_summary": version.change_summary,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }


def _role_category(lead: LeadORM) -> tuple[str, str]:
    title = normalize_text((lead.contact_info or {}).get("title"))
    role = str(lead.decision_role or "other").lower()
    if re.search(
        r"\b(ceo|cto|cfo|coo|presidente|president|fundador|founder|socio|owner|proprietario|"
        r"proprietaria|chairman|conselheiro|managing director|partner)\b",
        title,
    ) or role == "decision_maker":
        return "decision_maker", "Decisor/C-level"
    if re.search(
        r"\b(diretor|diretora|director|head|vp|vice presidente|superintendente|chief)\b",
        title,
    ):
        return "director", "Diretor/Head/VP"
    if re.search(
        r"\b(gerente|manager|coordenador|coordenadora|coordinator|supervisor|supervisora|lider|"
        r"responsavel|chefe)\b",
        title,
    ):
        return "manager", "Gerente/Coordenador"
    if re.search(
        r"\b(especialista|analista|consultor|consultora|engenheiro|engenheira|executivo|executiva|"
        r"representante|vendedor|vendedora|tecnico|tecnica|assistente)\b",
        title,
    ):
        return "specialist", "Especialista/Analista"
    if not title and role == "influencer":
        return "director", "Influenciador"
    if not title and role == "user":
        return "specialist", "Usuário"
    return "unknown", "Cargo não reconhecido"


def _match_segment(sector: str | None, config: dict) -> tuple[str, str | None, int]:
    sector_norm = normalize_text(sector)
    weights = config["components"]["market"]["weights"]
    if not sector_norm:
        return "unknown", None, int(weights["unknown"])
    best = None
    for segment in (config.get("icp") or {}).get("segments", []):
        if not segment.get("active", True):
            continue
        terms = [segment.get("name") or "", *(segment.get("synonyms") or [])]
        for term in terms:
            term_norm = normalize_text(term)
            if not term_norm:
                continue
            if term_norm == sector_norm or term_norm in sector_norm:
                if best is None or len(term_norm) > best[1]:
                    best = (segment, len(term_norm), term_norm)
    if best is None:
        return "unknown", None, int(weights["unknown"])
    segment = best[0]
    custom = segment.get("custom_score")
    points = int(custom) if custom is not None else int(weights[segment["level"]])
    return segment["level"], segment["name"], points


def _response_points(config: dict, analysis: LinkedInReplyAnalysisORM | None) -> dict:
    weights = config["components"]["response"]["weights"]
    if analysis is None:
        return {
            "category": "none",
            "points": 0,
            "base_points": 0,
            "classification": None,
            "subtype": None,
            "decayed": "sem_analise",
            "age_days": None,
        }
    classification = str(analysis.classification or "").lower()
    subtype = str(analysis.subtype or "").lower()
    if classification == "positive":
        if subtype == "meeting":
            category = "meeting_scheduled"
        elif subtype in {"proposal", "price", "interest"}:
            category = "positive_strong"
        elif subtype in {"later", "referral"}:
            category = "positive_deferred"
        else:
            category = "positive_strong"
    elif classification == "neutral":
        category = "neutral"
    elif classification == "unclear":
        category = "unclear"
    elif classification in {"social_ack", "auto_reply"}:
        category = "social_auto"
    elif classification == "negative":
        category = "negative"
    else:
        category = "none"
    base = int(weights.get(category, 0))
    return {
        "category": category,
        "points": base,
        "base_points": base,
        "classification": classification or None,
        "subtype": subtype or None,
        "decayed": "not_applicable",
        "age_days": None,
    }


def _decay_response(
    response: dict,
    *,
    analysis: LinkedInReplyAnalysisORM | None,
    open_meeting_or_proposal: bool,
    config: dict,
    now: datetime,
) -> dict:
    if analysis is None or response["base_points"] <= 0:
        return response
    reference = _to_naive_utc(analysis.response_at or analysis.created_at) or now
    age_days = max(0.0, (now - reference).total_seconds() / 86400.0)
    result = {**response, "age_days": round(age_days, 1)}
    if open_meeting_or_proposal:
        result["decayed"] = "pausado_reuniao_proposta"
        return result
    decay = config["components"]["response"]["decay"]
    if age_days > decay["zero_after_days"]:
        result["points"] = 0
        result["decayed"] = "zerado"
    elif age_days > decay["half_after_days"]:
        result["points"] = int(round(response["base_points"] * decay["half_factor"]))
        result["decayed"] = "metade"
    else:
        result["decayed"] = "integral"
    return result


def _value_category(value: float | None) -> tuple[str, int]:
    if value is None or value <= 0:
        return "unknown", 0
    if value >= 100000:
        return "above_100k", 1
    if value >= 50000:
        return "50k_100k", 2
    if value >= 20000:
        return "20k_50k", 3
    if value >= 5000:
        return "5k_20k", 4
    return "below_5k", 5


def band_for_score(score: int, config: dict) -> str | None:
    if score is None:
        return None
    bands = config.get("bands") or {"warm": 40, "hot": 60, "priority": 80}
    if score >= bands["priority"]:
        return "prioridade"
    if score >= bands["hot"]:
        return "quente"
    if score >= bands["warm"]:
        return "morno"
    return "frio"


def calculate_lead_score(
    lead: LeadORM,
    *,
    company_sector: str | None,
    tasks: list[TaskORM],
    analysis: LinkedInReplyAnalysisORM | None,
    config: dict,
    now: datetime,
) -> dict:
    stage = str(_value(lead.stage) or "new").lower()
    if stage == "new":
        return {
            "scored": False,
            "total": 0,
            "band": None,
            "score_version": int(config.get("score_version") or SCORE_VERSION),
            "components": {},
            "reason": "Lead em New não recebe nota.",
        }
    components_cfg = config["components"]
    role_cat, role_label = _role_category(lead)
    role_points = int(components_cfg["role"]["weights"][role_cat])
    info = lead.contact_info or {}
    sector = " ".join(str(info.get("sector") or company_sector or "").split()).strip()
    market_cat, matched_segment, market_points = _match_segment(sector, config)
    response = _response_points(config, analysis)
    pending_tasks = [
        task
        for task in tasks
        if task.status == TaskStatus.PENDING and task.lead_id == lead.id
    ]
    open_meeting_or_proposal = stage == "proposal" or any(
        task.task_type in {TaskType.MEETING, TaskType.PROPOSAL} for task in pending_tasks
    )
    response = _decay_response(
        response,
        analysis=analysis,
        open_meeting_or_proposal=open_meeting_or_proposal,
        config=config,
        now=now,
    )
    value_cat, _ = _value_category(lead.estimated_value)
    value_points = int(components_cfg["value"]["weights"][value_cat])
    stage_weights = components_cfg["stage"]["weights"]
    stage_points = int(stage_weights.get(stage, 0))
    total = max(0, min(100, role_points + market_points + response["points"] + value_points + stage_points))
    band = band_for_score(total, config)
    breakdown = {
        "role": {
            "category": role_cat,
            "label": role_label,
            "points": role_points,
            "max": max(components_cfg["role"]["weights"].values()),
        },
        "market": {
            "category": market_cat,
            "sector": sector or None,
            "matched_segment": matched_segment,
            "points": market_points,
            "max": max(components_cfg["market"]["weights"].values()),
        },
        "response": {
            **response,
            "points": response["points"],
            "max": max(components_cfg["response"]["weights"].values()),
        },
        "value": {
            "category": value_cat,
            "value": lead.estimated_value,
            "points": value_points,
            "max": max(components_cfg["value"]["weights"].values()),
        },
        "stage": {
            "stage": stage,
            "points": stage_points,
            "max": max(stage_weight for stage_weight in stage_weights.values()),
        },
    }
    return {
        "scored": True,
        "total": total,
        "band": band,
        "score_version": int(config.get("score_version") or SCORE_VERSION),
        "components": breakdown,
        "reason": "Recalculado pelo motor de pontuação.",
    }


async def compute_lead_scores(
    db: AsyncSession,
    config: dict,
    *,
    lead_ids: list[UUID] | None = None,
    now: datetime | None = None,
) -> list[tuple[LeadORM, dict]]:
    now = now or datetime.utcnow()
    query = select(LeadORM).order_by(LeadORM.created_at)
    if lead_ids is not None:
        if not lead_ids:
            return []
        query = query.where(LeadORM.id.in_(lead_ids))
    leads = list((await db.execute(query)).scalars().all())
    company_ids = {lead.company_id for lead in leads if lead.company_id}
    companies = {}
    if company_ids:
        company_rows = await db.execute(select(CompanyORM).where(CompanyORM.id.in_(company_ids)))
        companies = {company.id: company for company in company_rows.scalars().all()}
    lead_id_list = [lead.id for lead in leads]
    tasks_by_lead: dict = defaultdict(list)
    if lead_id_list:
        task_rows = await db.execute(
            select(TaskORM).where(TaskORM.lead_id.in_(lead_id_list))
        )
        for task in task_rows.scalars().all():
            if task.status == TaskStatus.PENDING:
                tasks_by_lead[task.lead_id].append(task)
    analyses_by_lead: dict = {}
    analysis_rows = await db.execute(
        select(LinkedInReplyAnalysisORM).order_by(LinkedInReplyAnalysisORM.created_at.asc())
    )
    for analysis in analysis_rows.scalars().all():
        if analysis.lead_id is not None:
            analyses_by_lead[analysis.lead_id] = analysis
    results = []
    for lead in leads:
        company = companies.get(lead.company_id)
        result = calculate_lead_score(
            lead,
            company_sector=(company.sector if company else None),
            tasks=tasks_by_lead.get(lead.id, []),
            analysis=analyses_by_lead.get(lead.id),
            config=config,
            now=now,
        )
        results.append((lead, result))
    return results


def distribution_from_results(results: list[tuple[LeadORM, dict]]) -> dict:
    overall = {"frio": 0, "morno": 0, "quente": 0, "prioridade": 0, "sem_nota": 0}
    by_stage: dict[str, dict] = defaultdict(
        lambda: {"frio": 0, "morno": 0, "quente": 0, "prioridade": 0, "sem_nota": 0}
    )
    totals = []
    for lead, result in results:
        stage = str(_value(lead.stage) or "new").lower()
        band = result.get("band") if result.get("scored") else "sem_nota"
        overall[band] += 1
        by_stage[stage][band] += 1
        if result.get("scored"):
            totals.append(result["total"])
    return {
        "overall": overall,
        "by_stage": dict(by_stage),
        "scored_leads": len(totals),
        "average_score": round(sum(totals) / len(totals), 2) if totals else 0,
    }


def stored_distribution(leads: list[LeadORM], config: dict) -> dict:
    overall = {"frio": 0, "morno": 0, "quente": 0, "prioridade": 0, "sem_nota": 0}
    by_stage: dict[str, dict] = defaultdict(
        lambda: {"frio": 0, "morno": 0, "quente": 0, "prioridade": 0, "sem_nota": 0}
    )
    for lead in leads:
        stage = str(_value(lead.stage) or "new").lower()
        if stage == "new":
            band = "sem_nota"
        else:
            band = band_for_score(int(lead.score or 0), config) or "sem_nota"
        overall[band] += 1
        by_stage[stage][band] += 1
    return {"overall": overall, "by_stage": dict(by_stage)}


async def unknown_sectors_summary(
    db: AsyncSession, config: dict, *, now: datetime | None = None
) -> dict:
    results = await compute_lead_scores(db, config, now=now)
    sectors: dict[str, dict] = {}
    unknown_without_sector = 0
    for lead, result in results:
        if not result.get("scored"):
            continue
        market = (result.get("components") or {}).get("market") or {}
        if market.get("category") != "unknown":
            continue
        sector_raw = market.get("sector")
        if not sector_raw:
            unknown_without_sector += 1
            continue
        key = normalize_text(sector_raw)
        entry = sectors.setdefault(
            key,
            {"sector": sector_raw, "leads": 0, "lead_ids": []},
        )
        entry["leads"] += 1
        if len(entry["lead_ids"]) < 10:
            entry["lead_ids"].append(str(lead.id))
    items = sorted(sectors.values(), key=lambda item: (-item["leads"], item["sector"]))
    return {"sectors": items, "unknown_without_sector": unknown_without_sector}


def _top_changes(results, previous_scores: dict[str, int], limit: int = 10) -> dict:
    changes = []
    for lead, result in results:
        if not result.get("scored"):
            continue
        old = int(previous_scores.get(str(lead.id), 0) or 0)
        new = int(result["total"])
        changes.append(
            {
                "lead_id": str(lead.id),
                "name": lead.name,
                "stage": str(_value(lead.stage) or ""),
                "previous_score": old,
                "new_score": new,
                "delta": new - old,
            }
        )
    increases = sorted(changes, key=lambda item: (-item["delta"], item["name"]))[:limit]
    decreases = sorted(changes, key=lambda item: (item["delta"], item["name"]))[:limit]
    return {
        "changed": sum(1 for item in changes if item["delta"] != 0),
        "increased": sum(1 for item in changes if item["delta"] > 0),
        "decreased": sum(1 for item in changes if item["delta"] < 0),
        "top_increases": [item for item in increases if item["delta"] >= 0],
        "top_decreases": [item for item in decreases if item["delta"] <= 0],
    }


async def build_dry_run_report(db: AsyncSession, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    current = await get_latest_scoring_config(db)
    config = validate_scoring_config(current.config)
    results = await compute_lead_scores(db, config, now=now)
    leads = [lead for lead, _ in results]
    previous_scores = {str(lead.id): int(lead.score or 0) for lead in leads}
    unknown = await unknown_sectors_summary(db, config, now=now)
    report = {
        "mode": "dry-run",
        "generated_at": now.isoformat(),
        "config_version": current.version,
        "config_hash": config_hash(config),
        "score_version": int(config.get("score_version") or SCORE_VERSION),
        "stored_current": stored_distribution(leads, config),
        "new": distribution_from_results(results),
        "changes": _top_changes(results, previous_scores),
        "unknown_sectors": unknown,
        "analyses_available": sum(
            1 for lead, result in results if (result.get("components") or {}).get("response", {}).get("classification")
        ),
        "leads_total": len(leads),
    }
    raw = json.dumps(
        {"config_hash": report["config_hash"], "config_version": report["config_version"]},
        sort_keys=True,
    )
    report["report_hash"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return report


async def preview_scoring_config(
    db: AsyncSession, candidate_config: dict, now: datetime | None = None
) -> dict:
    now = now or datetime.utcnow()
    candidate = validate_scoring_config(candidate_config)
    current = await get_latest_scoring_config(db)
    current_config = validate_scoring_config(current.config)
    current_results = await compute_lead_scores(db, current_config, now=now)
    candidate_results = await compute_lead_scores(db, candidate, now=now)
    current_map = {str(lead.id): result for lead, result in current_results}
    changes = _top_changes(
        candidate_results,
        {lead_id: result.get("total", 0) for lead_id, result in current_map.items()},
    )
    unknown = await unknown_sectors_summary(db, candidate, now=now)
    band_changes = 0
    for lead, result in candidate_results:
        old = current_map.get(str(lead.id), {})
        if old.get("band") != result.get("band"):
            band_changes += 1
    return {
        "mode": "preview",
        "current_config_version": current.version,
        "current": distribution_from_results(current_results),
        "new": distribution_from_results(candidate_results),
        "band_changes": band_changes,
        "changes": changes,
        "unknown_sectors": unknown,
        "candidate_config_hash": config_hash(candidate),
    }


async def recalculate_lead_ids(
    db: AsyncSession,
    lead_ids: list[UUID],
    *,
    username: str = "system",
    reason: str = "Atualização do lead",
    audit_type: str = "recalculation",
    now: datetime | None = None,
) -> dict:
    unique_ids = list({lead_id for lead_id in lead_ids if lead_id is not None})
    if not unique_ids:
        return {"leads_updated": 0, "audits_created": 0}
    now = now or datetime.utcnow()
    current = await get_latest_scoring_config(db)
    config = validate_scoring_config(current.config)
    results = await compute_lead_scores(db, config, lead_ids=unique_ids, now=now)
    updated = await apply_scores_to_leads(
        db,
        results,
        config_version=current.version,
        changed_by=username,
        audit_type=audit_type,
        reason=reason,
        now=now,
    )
    return updated


def _update_lead_tags_for_band(lead: LeadORM, band: str | None, scored: bool) -> None:
    tags = [tag for tag in (lead.tags or []) if tag not in BAND_TAGS]
    if scored and band in {"frio", "morno", "quente", "prioridade"}:
        tags.append(band)
    lead.tags = list(dict.fromkeys(tags))


async def apply_scores_to_leads(
    db: AsyncSession,
    results: list[tuple[LeadORM, dict]],
    *,
    config_version: int,
    changed_by: str,
    audit_type: str = "recalculation",
    reason: str | None = None,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.utcnow()
    updated = 0
    audits = 0
    for lead, result in results:
        previous_score = int(lead.score or 0)
        previous_config_version = lead.score_config_version
        new_auto = int(result.get("total") or 0) if result.get("scored") else 0
        override = lead.score_override
        effective = int(override) if override is not None else new_auto
        lead.score_auto = new_auto
        lead.score = effective
        lead.score_version = int(result.get("score_version") or SCORE_VERSION)
        lead.score_config_version = config_version
        lead.score_breakdown = result
        lead.scored_at = now if result.get("scored") else None
        band = result.get("band") if result.get("scored") else None
        _update_lead_tags_for_band(lead, band if str(_value(lead.stage) or "") != "lost" else None, bool(result.get("scored")))
        if result.get("scored"):
            lead.priority = priority_for_score(effective)
        updated += 1
        if (
            previous_score != effective
            or previous_config_version != config_version
            or audit_type == "manual_adjustment"
        ):
            db.add(
                LeadScoreAuditORM(
                    lead_id=lead.id,
                    audit_type=audit_type,
                    previous_score=previous_score,
                    new_score=effective,
                    band=band,
                    score_version=int(result.get("score_version") or SCORE_VERSION),
                    config_version=config_version,
                    components=result.get("components") or {},
                    reason=reason or result.get("reason"),
                    changed_by=changed_by,
                    created_at=now,
                )
            )
            audits += 1
    await db.flush()
    return {"leads_updated": updated, "audits_created": audits}


async def create_scoring_config_version(
    db: AsyncSession,
    candidate_config: dict,
    *,
    username: str,
    change_summary: str | None = None,
    apply: bool = True,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.utcnow()
    config = validate_scoring_config(candidate_config)
    current = await get_latest_scoring_config(db)
    version = ScoringConfigVersionORM(
        version=current.version + 1,
        config=config,
        created_by=username,
        change_summary=(change_summary or "").strip()[:500] or "Alteração de configuração de pontuação",
        created_at=now,
    )
    db.add(version)
    await db.flush()
    applied = None
    if apply:
        results = await compute_lead_scores(db, config, now=now)
        applied = await apply_scores_to_leads(
            db,
            results,
            config_version=version.version,
            changed_by=username,
            audit_type="config_change",
            reason=version.change_summary,
            now=now,
        )
    return {
        "config": serialize_config_version(version),
        "applied": applied,
    }


async def restore_scoring_config_version(
    db: AsyncSession,
    target_version: int,
    *,
    username: str,
    apply: bool = False,
    now: datetime | None = None,
) -> dict:
    result = await db.execute(
        select(ScoringConfigVersionORM).where(ScoringConfigVersionORM.version == target_version)
    )
    target = result.scalar_one_or_none()
    if target is None:
        raise ValueError("Versão de configuração não encontrada.")
    return await create_scoring_config_version(
        db,
        target.config,
        username=username,
        change_summary=f"Restaurado da versão {target_version}",
        apply=apply,
        now=now,
    )


async def apply_current_config_to_base(
    db: AsyncSession, *, username: str, now: datetime | None = None
) -> dict:
    now = now or datetime.utcnow()
    current = await get_latest_scoring_config(db)
    config = validate_scoring_config(current.config)
    results = await compute_lead_scores(db, config, now=now)
    applied = await apply_scores_to_leads(
        db,
        results,
        config_version=current.version,
        changed_by=username,
        audit_type="initial_recalculation",
        reason="Recálculo inicial da base aprovado",
        now=now,
    )
    return {"config_version": current.version, **applied}


async def classify_unknown_sector(
    db: AsyncSession,
    *,
    sector: str,
    segment_name: str | None = None,
    level: str | None = None,
    custom_score: int | None = None,
    username: str,
    apply: bool = False,
    now: datetime | None = None,
) -> dict:
    cleaned = " ".join(str(sector or "").split()).strip()
    if not cleaned:
        raise ValueError("Setor vazio.")
    current = await get_latest_scoring_config(db)
    config = copy.deepcopy(validate_scoring_config(current.config))
    segments = config["icp"]["segments"]
    target = None
    if segment_name:
        key = normalize_text(segment_name)
        target = next((seg for seg in segments if normalize_text(seg["name"]) == key), None)
    if target is None:
        if not segment_name:
            segment_name = cleaned
        target = {
            "name": " ".join(segment_name.split())[:120],
            "synonyms": [],
            "level": (level or "medium").lower(),
            "custom_score": custom_score,
            "active": True,
        }
        segments.append(target)
    if normalize_text(target["name"]) != normalize_text(cleaned):
        existing = {normalize_text(item) for item in [target["name"], *target.get("synonyms", [])]}
        if normalize_text(cleaned) not in existing:
            target.setdefault("synonyms", []).append(cleaned[:120])
    return await create_scoring_config_version(
        db,
        config,
        username=username,
        change_summary=f"Setor '{cleaned}' classificado no segmento '{target['name']}'",
        apply=apply,
        now=now,
    )


async def set_manual_score(
    db: AsyncSession,
    lead: LeadORM,
    *,
    score: int,
    reason: str,
    username: str,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.utcnow()
    clean_reason = " ".join(str(reason or "").split()).strip()
    if not clean_reason:
        raise ValueError("Informe o motivo do ajuste manual.")
    score = int(_number(score, "score"))
    if score > 100:
        raise ValueError("A nota deve ficar entre 0 e 100.")
    previous = int(lead.score or 0)
    lead.score_override = score
    lead.score_override_reason = clean_reason[:500]
    lead.score_override_by = username[:120]
    lead.score_override_at = now
    lead.score = score
    lead.priority = priority_for_score(score)
    config = validate_scoring_config((await get_latest_scoring_config(db)).config)
    band = band_for_score(score, config)
    _update_lead_tags_for_band(lead, band, True)
    lead.updated_at = now
    db.add(
        LeadScoreAuditORM(
            lead_id=lead.id,
            audit_type="manual_adjustment",
            previous_score=previous,
            new_score=score,
            band=band,
            score_version=int(config.get("score_version") or SCORE_VERSION),
            config_version=lead.score_config_version or 1,
            components=lead.score_breakdown or {},
            reason=clean_reason[:500],
            changed_by=username,
            created_at=now,
        )
    )
    await db.flush()
    return {
        "lead_id": str(lead.id),
        "score": score,
        "score_auto": lead.score_auto,
        "band": band,
        "reason": clean_reason,
        "changed_by": username,
    }


async def clear_manual_score(
    db: AsyncSession, lead: LeadORM, *, username: str, now: datetime | None = None
) -> dict:
    now = now or datetime.utcnow()
    previous = int(lead.score or 0)
    lead.score_override = None
    lead.score_override_reason = None
    lead.score_override_by = None
    lead.score_override_at = None
    auto_score = int(lead.score_auto or 0)
    lead.score = auto_score
    lead.priority = priority_for_score(auto_score)
    config = validate_scoring_config((await get_latest_scoring_config(db)).config)
    band = band_for_score(auto_score, config) if str(_value(lead.stage) or "") != "new" else None
    _update_lead_tags_for_band(lead, band, bool(lead.score_breakdown and lead.score_breakdown.get("scored")))
    lead.updated_at = now
    db.add(
        LeadScoreAuditORM(
            lead_id=lead.id,
            audit_type="manual_adjustment_cleared",
            previous_score=previous,
            new_score=auto_score,
            band=band,
            score_version=int(config.get("score_version") or SCORE_VERSION),
            config_version=lead.score_config_version or 1,
            components=lead.score_breakdown or {},
            reason="Ajuste manual removido",
            changed_by=username,
            created_at=now,
        )
    )
    await db.flush()
    return {"lead_id": str(lead.id), "score": auto_score, "band": band}
