"""Tests for the configurable lead scoring engine."""

import copy
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from apps.api.database import Base
from apps.api.models import (
    LeadORM,
    LeadScoreAuditORM,
    LinkedInReplyAnalysisORM,
    ScoringConfigVersionORM,
    TaskORM,
)
from apps.api.services import scoring as scoring_service
from packages.core.models.lead import LeadPriority, LeadSource, LeadStage
from packages.core.models.task import TaskStatus, TaskType

NOW = datetime(2026, 12, 28, 12, 0, 0)


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


def _lead(
    *,
    name="Lead Teste",
    stage=LeadStage.CONTACTED,
    title="Diretora Comercial",
    sector="Tecnologia",
    value=None,
    degree="1st",
):
    return LeadORM(
        name=name,
        source=LeadSource.LINKEDIN,
        stage=stage,
        priority=LeadPriority.LOW,
        score=0,
        contact_info={
            "title": title,
            "sector": sector,
            "linkedin_degree": degree,
        },
        tags=[],
        estimated_value=value,
        created_at=NOW,
        updated_at=NOW,
    )


def _config_with_segments():
    config = copy.deepcopy(scoring_service.DEFAULT_SCORING_CONFIG)
    config["icp"]["segments"] = [
        {
            "name": "Tecnologia",
            "synonyms": ["SaaS", "Software"],
            "level": "high",
            "custom_score": None,
            "active": True,
        },
        {
            "name": "Bebidas",
            "synonyms": ["Água mineral", "Bebidas e alimentos"],
            "level": "medium",
            "custom_score": None,
            "active": True,
        },
        {
            "name": "Construção",
            "synonyms": [],
            "level": "low",
            "custom_score": None,
            "active": True,
        },
    ]
    return scoring_service.validate_scoring_config(config)


def test_scoring_config_requires_component_max_sum_100():
    config = _config_with_segments()
    assert scoring_service.validate_scoring_config(config)
    invalid = copy.deepcopy(config)
    invalid["components"]["role"]["weights"]["decision_maker"] = 50
    with pytest.raises(ValueError, match="soma das notas máximas"):
        scoring_service.validate_scoring_config(invalid)
    invalid_segment = copy.deepcopy(config)
    invalid_segment["icp"]["segments"].append(
        {"name": "Tecnologia", "synonyms": [], "level": "high"}
    )
    with pytest.raises(ValueError, match="duplicado"):
        scoring_service.validate_scoring_config(invalid_segment)


def test_new_lead_has_no_score_and_contacted_lead_uses_all_components():
    config = _config_with_segments()
    new_lead = _lead(stage=LeadStage.NEW)
    result = scoring_service.calculate_lead_score(
        new_lead,
        company_sector=None,
        tasks=[],
        analysis=None,
        config=config,
        now=NOW,
    )
    assert result["scored"] is False
    assert result["total"] == 0

    lead = _lead(stage=LeadStage.CONTACTED, value=None)
    analysis = LinkedInReplyAnalysisORM(
        lead_id=lead.id,
        classification="positive",
        subtype="price",
        confidence=0.95,
        response_at=NOW,
        created_at=NOW,
    )
    result = scoring_service.calculate_lead_score(
        lead,
        company_sector=None,
        tasks=[],
        analysis=analysis,
        config=config,
        now=NOW,
    )
    assert result["scored"] is True
    comps = result["components"]
    assert comps["role"]["points"] == 18
    assert comps["market"]["points"] == 23
    assert comps["market"]["matched_segment"] == "Tecnologia"
    assert comps["response"]["points"] == 25
    assert comps["value"]["points"] == 8
    assert comps["stage"]["points"] == 5
    assert result["total"] == 79
    assert result["band"] == "quente"

    lead.estimated_value = 60000
    with_value = scoring_service.calculate_lead_score(
        lead,
        company_sector=None,
        tasks=[],
        analysis=None,
        config=config,
        now=NOW,
    )
    assert with_value["components"]["value"]["points"] == 12
    assert with_value["components"]["response"]["points"] == 0


def test_icp_synonyms_custom_score_and_unknown_market():
    config = _config_with_segments()
    config["icp"]["segments"][1]["custom_score"] = 20
    config = scoring_service.validate_scoring_config(config)
    bev_lead = _lead(sector="Bebidas e alimentos")
    result = scoring_service.calculate_lead_score(
        bev_lead, company_sector=None, tasks=[], analysis=None, config=config, now=NOW
    )
    assert result["components"]["market"]["category"] == "medium"
    assert result["components"]["market"]["matched_segment"] == "Bebidas"
    assert result["components"]["market"]["points"] == 20

    unknown = _lead(sector="Setor Novo")
    result = scoring_service.calculate_lead_score(
        unknown, company_sector=None, tasks=[], analysis=None, config=config, now=NOW
    )
    assert result["components"]["market"]["category"] == "unknown"
    assert result["components"]["market"]["points"] == 6


def test_short_sector_name_does_not_match_inside_longer_synonym():
    config = _config_with_segments()
    config["icp"]["segments"].append(
        {
            "name": "Consultoria",
            "synonyms": ["Treinamento em negociação e bens de consumo"],
            "level": "medium",
            "custom_score": None,
            "active": True,
        }
    )
    config = scoring_service.validate_scoring_config(config)
    result = scoring_service.calculate_lead_score(
        _lead(sector="Bens de consumo"),
        company_sector=None,
        tasks=[],
        analysis=None,
        config=config,
        now=NOW,
    )
    assert result["components"]["market"]["category"] == "unknown"
    assert result["components"]["market"]["matched_segment"] is None


def test_response_subtypes_and_time_decay_with_open_meeting_exception():
    config = _config_with_segments()
    lead = _lead()
    cases = [
        ("positive", "meeting", 25),
        ("positive", "proposal", 25),
        ("positive", "price", 25),
        ("positive", "interest", 25),
        ("positive", "later", 18),
        ("positive", "referral", 18),
        ("neutral", "question", 10),
        ("unclear", "ambiguous", 8),
        ("social_ack", "thanks", 3),
        ("auto_reply", "vacation", 3),
        ("negative", "no_interest", 0),
    ]
    for classification, subtype, expected in cases:
        analysis = LinkedInReplyAnalysisORM(
            lead_id=lead.id,
            classification=classification,
            subtype=subtype,
            confidence=0.9,
            response_at=NOW,
            created_at=NOW,
        )
        result = scoring_service.calculate_lead_score(
            lead, company_sector=None, tasks=[], analysis=analysis, config=config, now=NOW
        )
        assert result["components"]["response"]["points"] == expected

    old_analysis = LinkedInReplyAnalysisORM(
        lead_id=lead.id,
        classification="positive",
        subtype="meeting",
        confidence=0.9,
        response_at=NOW - timedelta(days=31),
        created_at=NOW - timedelta(days=31),
    )
    half = scoring_service.calculate_lead_score(
        lead, company_sector=None, tasks=[], analysis=old_analysis, config=config, now=NOW
    )
    assert half["components"]["response"]["base_points"] == 25
    assert half["components"]["response"]["points"] == 12
    assert half["components"]["response"]["decayed"] == "metade"

    very_old = LinkedInReplyAnalysisORM(
        lead_id=lead.id,
        classification="positive",
        subtype="meeting",
        confidence=0.9,
        response_at=NOW - timedelta(days=91),
        created_at=NOW - timedelta(days=91),
    )
    zero = scoring_service.calculate_lead_score(
        lead, company_sector=None, tasks=[], analysis=very_old, config=config, now=NOW
    )
    assert zero["components"]["response"]["points"] == 0
    assert zero["components"]["response"]["decayed"] == "zerado"

    meeting_task = TaskORM(
        lead_id=lead.id,
        title="Reunião marcada",
        task_type=TaskType.MEETING,
        status=TaskStatus.PENDING,
    )
    paused = scoring_service.calculate_lead_score(
        lead,
        company_sector=None,
        tasks=[meeting_task],
        analysis=very_old,
        config=config,
        now=NOW,
    )
    assert paused["components"]["response"]["points"] == 25
    assert paused["components"]["response"]["decayed"] == "pausado_reuniao_proposta"


@pytest.mark.asyncio
async def test_config_versioning_preview_restore_and_unknown_sector_classification(db):
    config = _config_with_segments()
    current = await scoring_service.get_latest_scoring_config(db)
    assert current.version == 1
    await db.commit()
    preview = await scoring_service.preview_scoring_config(db, config, now=NOW)
    assert preview["current_config_version"] == 1
    assert preview["candidate_config_hash"]

    created = await scoring_service.create_scoring_config_version(
        db,
        config,
        username="ana",
        change_summary="Adiciona segmentos ICP",
        apply=False,
        now=NOW,
    )
    assert created["config"]["version"] == 2
    assert created["config"]["created_by"] == "ana"
    await db.commit()
    versions = await scoring_service.list_config_versions(db)
    assert [version.version for version in versions] == [2, 1]

    lead = _lead(name="Setor Novo", sector="Setor Novo")
    db.add(lead)
    await db.flush()
    unknown = await scoring_service.unknown_sectors_summary(db, config, now=NOW)
    assert unknown["sectors"][0]["sector"] == "Setor Novo"
    assert unknown["sectors"][0]["leads"] == 1

    classified = await scoring_service.classify_unknown_sector(
        db,
        sector="Setor Novo",
        segment_name="Tecnologia",
        username="ana",
        now=NOW,
    )
    assert classified["config"]["version"] == 3
    await db.flush()
    assert any(
        "Setor Novo" in segment["synonyms"]
        for segment in classified["config"]["config"]["icp"]["segments"]
        if segment["name"] == "Tecnologia"
    )

    restored = await scoring_service.restore_scoring_config_version(
        db, 1, username="ana", now=NOW
    )
    assert restored["config"]["version"] == 4
    assert restored["config"]["change_summary"] == "Restaurado da versão 1"
    result = await db.execute(select(ScoringConfigVersionORM).order_by(ScoringConfigVersionORM.version))
    assert len(result.scalars().all()) == 4


@pytest.mark.asyncio
async def test_dry_run_manual_override_audit_and_apply(db):
    config = _config_with_segments()
    current = await scoring_service.get_latest_scoring_config(db)
    current.config = config
    db.add(
        LeadORM(
            name="Quente",
            source=LeadSource.LINKEDIN,
            stage=LeadStage.CONTACTED,
            priority=LeadPriority.LOW,
            score=30,
            contact_info={"title": "Diretora", "sector": "Tecnologia"},
            tags=["cold-lead"],
            created_at=NOW,
            updated_at=NOW,
        )
    )
    db.add(_lead(name="Novo", stage=LeadStage.NEW))
    await db.flush()
    report = await scoring_service.build_dry_run_report(db, now=NOW)
    assert report["mode"] == "dry-run"
    assert report["new"]["overall"]["sem_nota"] >= 1
    assert report["report_hash"]
    assert report["config_hash"] == scoring_service.config_hash(config)

    result = await scoring_service.apply_current_config_to_base(
        db, username="ana", now=NOW
    )
    assert result["leads_updated"] == 2
    leads = list((await db.execute(select(LeadORM))).scalars().all())
    hot = next(lead for lead in leads if lead.name == "Quente")
    assert hot.score_auto == 54
    assert "morno" in hot.tags
    assert "cold-lead" not in hot.tags
    new_lead = next(lead for lead in leads if lead.name == "Novo")
    assert new_lead.score_auto == 0
    assert new_lead.score == 0

    manual = await scoring_service.set_manual_score(
        db, hot, score=88, reason="Indicação direta do diretor", username="ana", now=NOW
    )
    assert manual["score"] == 88
    assert hot.score == 88
    assert hot.score_override == 88
    assert "prioridade" in hot.tags
    audits = list((await db.execute(select(LeadScoreAuditORM))).scalars().all())
    assert any(
        audit.audit_type == "manual_adjustment" and audit.reason == "Indicação direta do diretor"
        for audit in audits
    )

    await scoring_service.apply_current_config_to_base(db, username="ana", now=NOW)
    assert hot.score == 88
    assert hot.score_auto == 54

    cleared = await scoring_service.clear_manual_score(db, hot, username="ana", now=NOW)
    assert cleared["score"] == 54
    assert hot.score_override is None
