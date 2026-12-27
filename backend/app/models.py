"""Estrutura persistente. A autorização e as transições serão tratadas em outras etapas."""
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String, true
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def identifier():
    return mapped_column(BigInteger, Identity(always=True), CheckConstraint("id > 0"), primary_key=True)


def instant():
    return mapped_column(TIMESTAMP(timezone=True, precision=0))


def valid_text(field, minimum):
    return CheckConstraint(
        f"length({field}) >= {minimum} AND {field} = btrim({field}) "
        f"AND {field} !~ '[[:cntrl:]]' AND {field} ~ '[^[:space:]]'",
        name=f"valid_{field}",
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = identifier()
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(10))
    active: Mapped[bool] = mapped_column(server_default=true())
    __table_args__ = (
        valid_text("name", 1),
        CheckConstraint("role IN ('requester','technician','admin')", name="user_role"),
    )


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = identifier()
    name: Mapped[str] = mapped_column(String(120), unique=True)
    active: Mapped[bool] = mapped_column(server_default=true())
    __table_args__ = (valid_text("name", 1),)


class SlaPolicy(Base):
    __tablename__ = "sla_policies"
    priority: Mapped[str] = mapped_column(String(2), primary_key=True)
    response_minutes: Mapped[int]
    resolution_minutes: Mapped[int]
    __table_args__ = (
        CheckConstraint("priority IN ('P1','P2','P3','P4')", name="sla_priority"),
        CheckConstraint("response_minutes > 0 AND resolution_minutes >= response_minutes",
                        name="sla_minutes"),
    )


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = identifier()
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000))
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    technician_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    priority: Mapped[str] = mapped_column(ForeignKey("sla_policies.priority"), index=True)
    status: Mapped[str] = mapped_column(String(11), index=True)
    created_at: Mapped[datetime] = instant()
    response_due_at: Mapped[datetime] = instant()
    resolution_due_at: Mapped[datetime] = instant()
    started_at: Mapped[datetime | None] = instant()
    resolved_at: Mapped[datetime | None] = instant()
    closed_at: Mapped[datetime | None] = instant()
    __table_args__ = (
        valid_text("title", 5), valid_text("description", 10),
        CheckConstraint("status IN ('open','triaged','assigned','in_progress','resolved','closed')",
                        name="ticket_status"),
        CheckConstraint("(technician_id IS NULL) = (status IN ('open','triaged')) "
                        "AND (started_at IS NOT NULL) = (status IN ('in_progress','resolved','closed')) "
                        "AND (resolved_at IS NOT NULL) = (status IN ('resolved','closed')) "
                        "AND (closed_at IS NOT NULL) = (status = 'closed')", name="ticket_milestones"),
        CheckConstraint("created_at < response_due_at AND response_due_at <= resolution_due_at",
                        name="ticket_deadlines"),
        CheckConstraint("started_at >= created_at AND resolved_at >= started_at "
                        "AND closed_at >= resolved_at", name="ticket_chronology"),
        Index("ix_queue", "created_at", "id"),
        Index("ix_requester_queue", "requester_id", "created_at", "id"),
        Index("ix_technician_queue", "technician_id", "created_at", "id"),
    )


class TicketEvent(Base):
    __tablename__ = "ticket_events"
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), primary_key=True)
    sequence: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    technician_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str | None] = mapped_column(String(500))
    at: Mapped[datetime] = instant()
    __table_args__ = (
        valid_text("reason", 5),
        CheckConstraint("action IN ('create','triage','assign','reassign','start','resolve','close')",
                        name="event_action"),
        CheckConstraint("sequence > 0 AND (sequence = 1) = (action = 'create') "
                        "AND (reason IS NULL) = (action = 'create') "
                        "AND (technician_id IS NOT NULL) = (action IN ('assign','reassign'))",
                        name="event_fields"),
    )


class Credential(Base):
    __tablename__ = "credentials"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    password_hash: Mapped[str] = mapped_column(deferred=True)
    version: Mapped[int] = mapped_column(server_default="1")
    __table_args__ = (
        CheckConstraint("username ~ '^[a-z0-9_]{3,40}$'", name="credential_username"),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="credential_hash"),
        CheckConstraint("version > 0", name="credential_version"),
    )
