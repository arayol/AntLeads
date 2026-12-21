"""Tests for lead export/import validation and transactional import."""

from datetime import datetime

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from apps.api.database import Base
from apps.api.models import LeadORM
from apps.api.services.lead_transfer import (
    apply_import_rows,
    apply_mapping,
    compute_updated_record,
    parse_csv_bytes,
    parse_decimal_value,
    suggest_mapping,
    validate_rows,
)


def make_existing_lead():
    return {
        "id": "lead-1",
        "name": "Ana",
        "title": "",
        "company": "Acme",
        "sector": "",
        "city": "",
        "email": "ana@example.com",
        "phone": "",
        "source": "referral",
        "stage": "new",
        "score": 40,
        "value": 500.0,
        "next_action_date": None,
        "owner": "Rayol",
        "tags": [],
        "notes": "",
        "created_at": None,
        "interactions": [{"type": "call", "date": "2026-12-01", "text": "Primeiro contato"}],
    }


def make_row(**overrides):
    row = {
        "_row_number": 2,
        "name": "Ana",
        "email": "ana@example.com",
        "phone": "(11) 99999-8888",
        "title": "Diretora",
        "company": "Acme",
        "sector": "Varejo",
        "city": "São Paulo",
        "source": "Evento",
        "stage": "Novo",
        "score": "80",
        "value": "1000",
        "next_action_date": "2026-01-01",
        "owner": "Rayol",
        "tags": "Enterprise, Canal",
        "notes": "Nova nota",
        "created_at": "",
        "interactions": [],
    }
    row.update(overrides)
    return row


def test_csv_header_other_order_and_accent_variants():
    content = (
        "\ufeffEmpresa;Etapa;  NOME ;e-mail;Valor;Próxima  Ação;Origem;Pontuação;Responsável;Telefone;Cargo;Setor;Cidade;Tags;Notas\n"
        "Acme;Contatado;Ana Souza;ana@example.com;12.500,00;25/12/2026;Indicação;90;Rayol;(11) 99999-8888;Diretora;Varejo;São Paulo;Enterprise, Canal;Notas\n"
    ).encode("utf-8")
    parsed = parse_csv_bytes(content)
    assert parsed["headers"][0] == "Empresa"
    mapping, unrecognized = suggest_mapping(parsed["headers"])
    assert unrecognized == []
    assert mapping["name"] == "NOME"
    assert mapping["email"] == "e-mail"
    mapped = apply_mapping(parsed["rows"], mapping)
    result = validate_rows(mapped, existing_leads=[], responsibles=["Rayol"])
    assert result["summary"]["create"] == 1
    values = result["rows"][0]["values"]
    assert values["name"] == "Ana Souza"
    assert values["email"] == "ana@example.com"
    assert values["company"] == "Acme"
    assert values["stage"] == "contacted"
    assert values["source"] == "referral"
    assert values["value"] == 12500.0
    assert values["next_action_date"] == "2026-12-25"
    assert values["tags"] == ["Enterprise", "Canal"]


def test_dates_both_formats():
    rows = [
        make_row(next_action_date="2026-12-25", email="a@example.com"),
        make_row(_row_number=3, next_action_date="25/12/2026", email="b@example.com"),
    ]
    result = validate_rows(rows, existing_leads=[], responsibles=["Rayol"])
    assert result["summary"]["create"] == 2
    assert [row["values"]["next_action_date"] for row in result["rows"]] == [
        "2026-12-25",
        "2026-12-25",
    ]

    bad = validate_rows(
        [make_row(next_action_date="31/02/2026")], existing_leads=[], responsibles=["Rayol"]
    )
    assert bad["rows"][0]["status"] == "error"
    assert "Data de próxima ação inválida" in bad["rows"][0]["errors"][0]


def test_decimal_values_with_comma_and_dot():
    assert parse_decimal_value("12500") == 12500.0
    assert parse_decimal_value("12.500,00") == 12500.0
    assert parse_decimal_value("12500.00") == 12500.0
    result = validate_rows(
        [make_row(value="12.500,00", email="v@example.com")],
        existing_leads=[],
        responsibles=["Rayol"],
    )
    assert result["rows"][0]["values"]["value"] == 12500.0
    negative = validate_rows([make_row(value="-10")], existing_leads=[], responsibles=["Rayol"])
    assert negative["rows"][0]["status"] == "error"
    assert "Valor inválido" in negative["rows"][0]["errors"][0]


def test_invalid_stage_returns_row_error():
    result = validate_rows([make_row(stage="Talvez")], existing_leads=[], responsibles=["Rayol"])
    assert result["summary"]["error"] == 1
    assert result["rows"][0]["status"] == "error"
    assert "Etapa inválida" in result["rows"][0]["errors"][0]


def test_duplicate_modes_ignore_update_empty_and_overwrite():
    existing = [make_existing_lead()]
    row = make_row(
        interactions=[{"tipo": "Ligação", "data": "2026-12-01", "texto": "Primeiro contato"}]
    )

    ignored = validate_rows(
        [row], existing_leads=existing, responsibles=["Rayol"], duplicate_mode="ignore"
    )
    assert ignored["summary"]["ignore"] == 1
    assert ignored["rows"][0]["status"] == "ignore"

    update_empty = validate_rows(
        [row], existing_leads=existing, responsibles=["Rayol"], duplicate_mode="update_empty"
    )
    assert update_empty["summary"]["update"] == 1
    assert update_empty["rows"][0]["action"] == "update_empty"
    merged_empty = compute_updated_record(existing[0], update_empty["rows"][0])
    assert merged_empty["title"] == "Diretora"
    assert merged_empty["notes"] == "Nova nota"
    assert merged_empty["name"] == "Ana"
    assert merged_empty["company"] == "Acme"
    assert merged_empty["value"] == 500.0

    overwrite = validate_rows(
        [row], existing_leads=existing, responsibles=["Rayol"], duplicate_mode="overwrite"
    )
    assert overwrite["summary"]["update"] == 1
    assert overwrite["rows"][0]["action"] == "overwrite"
    merged_overwrite = compute_updated_record(existing[0], overwrite["rows"][0])
    assert merged_overwrite["name"] == "Ana"
    assert merged_overwrite["company"] == "Acme"
    assert merged_overwrite["value"] == 1000.0
    assert merged_overwrite["stage"] == "new"
    assert merged_overwrite["notes"] == "Nova nota"


def test_json_interactions_are_appended_without_exact_duplicates():
    existing = [make_existing_lead()]
    row = make_row(
        interactions=[
            {"tipo": "Ligação", "data": "2026-12-01", "texto": "Primeiro contato"},
            {"tipo": "Reunião", "data": "02/12/2026", "texto": "Apresentação"},
        ]
    )
    result = validate_rows(
        [row], existing_leads=existing, responsibles=["Rayol"], duplicate_mode="update_empty"
    )
    values = result["rows"][0]["values"]
    assert len(values["interactions"]) == 2
    merged = compute_updated_record(existing[0], result["rows"][0])
    assert len(merged["interactions"]) == 2
    assert merged["interactions"][1]["text"] == "Apresentação"


@pytest.mark.asyncio
async def test_import_failure_in_the_middle_rolls_back_everything():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    rows = validate_rows(
        [
            make_row(email="first@example.com", name="First Lead"),
            make_row(_row_number=3, email="second@example.com", name="Second Lead"),
        ],
        existing_leads=[],
        responsibles=["Rayol"],
    )["rows"]

    calls = {"count": 0}

    def fail_second_insert(mapper, connection, target):
        calls["count"] += 1
        if target.name == "Second Lead":
            raise RuntimeError("simulated database failure")

    event.listen(LeadORM, "before_insert", fail_second_insert)
    try:
        async with session_factory() as session:
            with pytest.raises(RuntimeError):
                await apply_import_rows(session, rows, {}, datetime.utcnow())
                await session.commit()
            await session.rollback()

        async with session_factory() as session:
            result = await session.execute(select(func.count()).select_from(LeadORM))
            assert result.scalar_one() == 0
    finally:
        event.remove(LeadORM, "before_insert", fail_second_insert)
        await engine.dispose()


def test_missing_score_uses_scoring_algorithm():
    result = validate_rows(
        [
            make_row(
                score="",
                source="Indicação",
                value="50000",
                email="score@example.com",
                title="Diretora",
                phone="(11) 99999-8888",
            )
        ],
        existing_leads=[],
        responsibles=["Rayol"],
    )
    values = result["rows"][0]["values"]
    assert values["score"] == 75
