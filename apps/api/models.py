"""SQLAlchemy ORM models."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import relationship

from apps.api.database import Base
from packages.core.models.lead import DecisionRole, LeadPriority, LeadSource, LeadStage
from packages.core.models.task import TaskPriority, TaskStatus, TaskType


class CompanyORM(Base):
    """Company grouping for one or more lead contacts."""

    __tablename__ = "companies"

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(255), nullable=False)
    normalized_name = Column(String(255), nullable=False, index=True)
    sector = Column(String(120), nullable=True)
    city = Column(String(120), nullable=True)
    site = Column(String(500), nullable=True)
    stage = Column(Enum(LeadStage), nullable=False, default=LeadStage.NEW, index=True)
    owner = Column(String(120), nullable=True)
    estimated_value = Column(Float, nullable=True)
    next_action_date = Column(String(10), nullable=True)
    next_message = Column(Text, nullable=True)
    next_touch_date = Column(String(10), nullable=True)
    archived_at = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    leads = relationship("LeadORM", back_populates="company")


class LeadORM(Base):
    """Lead ORM model."""

    __tablename__ = "leads"

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(200), nullable=False, index=True)
    source = Column(Enum(LeadSource), nullable=False, index=True)
    stage = Column(Enum(LeadStage), nullable=False, default=LeadStage.NEW, index=True)
    priority = Column(Enum(LeadPriority), nullable=False, default=LeadPriority.MEDIUM, index=True)
    score = Column(Integer, default=0, nullable=False)
    decision_role = Column(String(20), nullable=False, default=DecisionRole.OTHER.value)

    # Company grouping (Phase 2): nullable so old leads can stay unlinked until migration
    company_id = Column(
        PGUUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Contact info stored as JSON
    contact_info = Column(JSON, nullable=False, default=dict)
    tags = Column(JSON, nullable=False, default=list)

    # Metadata
    product_interest = Column(String(200), nullable=True)
    estimated_value = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    owner = Column(String(120), nullable=True)
    next_action_date = Column(String(10), nullable=True)
    next_message = Column(Text, nullable=True)

    # Source tracking
    utm_source = Column(String(100), nullable=True, index=True)
    utm_medium = Column(String(100), nullable=True)
    utm_campaign = Column(String(100), nullable=True, index=True)
    referrer_url = Column(String(500), nullable=True)

    # Assignment
    assigned_to = Column(PGUUID(as_uuid=True), nullable=True, index=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    contacted_at = Column(DateTime, nullable=True, index=True)
    closed_at = Column(DateTime, nullable=True, index=True)

    # Relationships
    company = relationship("CompanyORM", back_populates="leads")
    tasks = relationship("TaskORM", back_populates="lead", cascade="all, delete-orphan")
    interactions = relationship(
        "InteractionORM",
        back_populates="lead",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="InteractionORM.created_at",
    )


class InteractionORM(Base):
    """Touch/interaction registered with a company and optionally a contact."""

    __tablename__ = "lead_interactions"
    __table_args__ = (
        CheckConstraint(
            "company_id IS NOT NULL OR lead_id IS NOT NULL",
            name="ck_lead_interactions_company_or_lead",
        ),
        Index("ix_lead_interactions_company_date", "company_id", "date"),
    )

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    lead_id = Column(
        PGUUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=True, index=True
    )
    company_id = Column(
        PGUUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=True,
    )
    type = Column(String(20), nullable=False)
    summary = Column(Text, nullable=True)
    text = Column(Text, nullable=False, default="")
    date = Column(String(10), nullable=False)
    author = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    lead = relationship("LeadORM", back_populates="interactions")
    company = relationship("CompanyORM")


class TaskORM(Base):
    """Task ORM model."""

    __tablename__ = "tasks"

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    lead_id = Column(
        PGUUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    task_type = Column(Enum(TaskType), nullable=False, index=True)
    status = Column(Enum(TaskStatus), nullable=False, default=TaskStatus.PENDING, index=True)
    priority = Column(Enum(TaskPriority), nullable=False, default=TaskPriority.MEDIUM, index=True)

    # Assignment
    assigned_to = Column(PGUUID(as_uuid=True), nullable=True, index=True)

    # Scheduling
    due_date = Column(DateTime, nullable=True, index=True)
    reminder_at = Column(DateTime, nullable=True, index=True)

    # Completion
    completed_at = Column(DateTime, nullable=True)
    completed_by = Column(PGUUID(as_uuid=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    lead = relationship("LeadORM", back_populates="tasks")


class UserORM(Base):
    """Application user ORM model."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    username = Column(String(100), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    is_admin = Column(Boolean, nullable=False, default=False)
    must_change_password = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class DataTransferLogORM(Base):
    """Simple log for lead export/import operations."""

    __tablename__ = "data_transfer_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(20), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    username = Column(String(100), nullable=False)
    format = Column(String(10), nullable=False)
    filename = Column(String(255), nullable=True)
    row_count = Column(Integer, nullable=False, default=0)
    result = Column(Text, nullable=True)


class McpApiKeyORM(Base):
    """Individual MCP/API key (hashed at rest)."""

    __tablename__ = "mcp_api_keys"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = Column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(100), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    token_prefix = Column(String(24), nullable=False)
    scopes = Column(String(200), nullable=False, default="leads:read,leads:write")
    rate_limit_per_minute = Column(Integer, nullable=False, default=60)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


class McpKeyUsageORM(Base):
    """Audit log for individual MCP API key usage."""

    __tablename__ = "mcp_key_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key_id = Column(String(36), nullable=False, index=True)
    used_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    action = Column(String(120), nullable=False, default="verify")


class AppSettingsORM(Base):
    """Global interface settings (single row, id=1)."""

    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, default=1)
    logo_data_url = Column(Text, nullable=True)
    theme = Column(String(10), nullable=False, default="light")
    language = Column(String(10), nullable=False, default="en")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class LeadTagORM(Base):
    """Lead tag ORM model."""

    __tablename__ = "lead_tags"

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(50), nullable=False, unique=True, index=True)
    color = Column(String(7), nullable=False, default="#6B7280")
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class WidgetORM(Base):
    """Widget configuration ORM model."""

    __tablename__ = "widgets"

    id = Column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(String(100), nullable=False)
    widget_id = Column(String(50), nullable=False, unique=True, index=True)
    api_key = Column(String(100), nullable=False)

    # Form configuration
    title = Column(String(200), nullable=False, default="Get in Touch")
    description = Column(Text, nullable=True)
    submit_button_text = Column(String(50), nullable=False, default="Submit")
    success_message = Column(Text, nullable=False, default="Thank you! We'll be in touch soon.")

    # Fields configuration (stored as JSON array)
    fields = Column(JSON, nullable=False, default=list)

    # Styling
    primary_color = Column(String(7), nullable=False, default="#3b82f6")
    button_position = Column(String(20), nullable=False, default="bottom-right")

    # Behavior
    auto_open = Column(Boolean, nullable=False, default=False)
    auto_open_delay = Column(Integer, nullable=False, default=5)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
