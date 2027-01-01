"""Tests for editable LLM classification settings."""

from datetime import datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from apps.api.database import Base
from apps.api.models import ClassificationSettingsORM
from apps.api.services import classification as classification_service


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_default_classification_settings_and_prompt_rendering(db):
    current = await classification_service.get_or_create_settings(db)
    data = classification_service.serialize_settings(current)
    assert current.id == 1
    assert data["endpoint_url"] == classification_service.DEFAULT_LLM_URL
    assert data["model"] == "deepseek-flash"
    assert data["confidence_threshold"] == 0.60
    assert data["api_key_configured"] is False
    assert "positive" in data["system_prompt"]
    rendered = classification_service.render_user_prompt(
        classification_service.DEFAULT_USER_PROMPT_TEMPLATE,
        pitch_present=True,
        inbound_message="Obrigado, quanto custa?",
        recent_context=[{"direction": "outbound", "text": "Conheça o Voxxone"}],
    )
    assert "Pitch do Voxxone já foi enviado ao lead? sim" in rendered
    assert "Obrigado, quanto custa?" in rendered
    assert "Conheça o Voxxone" in rendered


@pytest.mark.asyncio
async def test_update_settings_persists_prompt_key_and_masks_secret(db):
    await classification_service.get_or_create_settings(db)
    updated = await classification_service.update_settings(
        db,
        {
            "enabled": False,
            "endpoint_url": "https://llm.example.com/v1/chat/completions",
            "model": "deepseek-v4-flash",
            "api_key": "sk-secret-12345678",
            "system_prompt": "Novo prompt de sistema",
            "user_prompt_template": "Mensagem: {{ultima_mensagem_inbound}}",
            "confidence_threshold": 0.75,
        },
        username="rayol",
    )
    assert updated.id == 1
    assert updated.enabled is False
    assert updated.endpoint_url == "https://llm.example.com/v1/chat/completions"
    assert updated.model == "deepseek-v4-flash"
    assert updated.api_key == "sk-secret-12345678"
    assert updated.system_prompt == "Novo prompt de sistema"
    assert updated.confidence_threshold == 0.75
    serialized = classification_service.serialize_settings(updated)
    assert serialized["api_key_configured"] is True
    assert serialized["api_key_hint"] == "••••5678"
    assert "sk-secret" not in str(serialized)

    kept = await classification_service.update_settings(
        db,
        {
            "enabled": True,
            "endpoint_url": updated.endpoint_url,
            "model": updated.model,
            "system_prompt": updated.system_prompt,
            "user_prompt_template": updated.user_prompt_template,
            "confidence_threshold": 0.6,
        },
        username="rayol",
    )
    assert kept.api_key == "sk-secret-12345678"
    cleared = await classification_service.update_settings(
        db,
        {
            "enabled": True,
            "endpoint_url": updated.endpoint_url,
            "model": updated.model,
            "clear_api_key": True,
            "system_prompt": updated.system_prompt,
            "user_prompt_template": updated.user_prompt_template,
            "confidence_threshold": 0.6,
        },
        username="rayol",
    )
    assert cleared.api_key is None
    row = await db.get(ClassificationSettingsORM, 1)
    assert row is not None
    assert row.updated_by == "rayol"
    assert isinstance(row.updated_at, datetime)


@pytest.mark.asyncio
async def test_update_settings_rejects_invalid_fields(db):
    await classification_service.get_or_create_settings(db)
    with pytest.raises(ValueError, match="URL da LLM"):
        await classification_service.update_settings(
            db,
            {
                "endpoint_url": "ftp://example.com",
                "model": "x",
                "system_prompt": "a",
                "user_prompt_template": "b",
            },
            username="rayol",
        )
    with pytest.raises(ValueError, match="Confiança mínima"):
        await classification_service.update_settings(
            db,
            {
                "endpoint_url": "https://example.com/chat/completions",
                "model": "x",
                "system_prompt": "a",
                "user_prompt_template": "b",
                "confidence_threshold": 1.5,
            },
            username="rayol",
        )
