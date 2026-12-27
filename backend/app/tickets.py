"""Ciclo de vida dos chamados."""
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal, get_args

from fastapi import Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import case, func, insert, select, update

from app import accounts, routes
from app.models import Category, SlaPolicy, Ticket, TicketEvent
from app.security import Input, allowed
from app.workflow import TRANSITIONS, Sla, evaluate

C, S, T, E = (model.__table__ for model in (Category, SlaPolicy, Ticket, TicketEvent))
Priority = Literal["P1", "P2", "P3", "P4"]
Status = Literal["open", "triaged", "assigned", "in_progress", "resolved", "closed"]
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]
router = routes.router("Chamados", (*routes.common, 403))
errors = {s: {"description": routes.ERRORS[s][1], "model": routes.Error}
          for s in (400, 404, 409)}


def clean(value):
    if not isinstance(value, str) or not value.isprintable():
        raise ValueError("Texto inválido")
    return value.strip()


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        raise ValueError("Informe instante UTC com segundos")
    return datetime.fromisoformat(value)


Instant = Annotated[datetime, BeforeValidator(utc)]


class Opening(Input):
    title: Annotated[str, Field(min_length=5, max_length=120), BeforeValidator(clean)]
    description: Annotated[str, Field(min_length=10, max_length=2000), BeforeValidator(clean)]
    category_id: Identifier
    priority: Priority


class Triage(Input):
    action: Literal["triage"]
    reason: Annotated[str, Field(min_length=5, max_length=500), BeforeValidator(clean)]


class Progress(Triage):
    action: Literal["start", "resolve", "close"]


class Assignment(Triage):
    action: Literal["assign", "reassign"]
    technician_id: Identifier


class CategoryView(BaseModel):
    id: int
    name: str
    active: bool


class Summary(BaseModel):
    id: int
    title: str
    category_id: int
    category_name: str
    priority: Priority
    status: Status
    requester_id: int
    technician_id: int | None
    created_at: datetime


class StoredDetail(Summary):
    description: str
    response_due_at: datetime
    resolution_due_at: datetime
    started_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None


class Detail(StoredDetail):
    response_sla: Sla
    response_delay_seconds: int
    resolution_sla: Sla
    resolution_delay_seconds: int


class HistoryEntry(BaseModel):
    sequence: int
    actor_id: int
    at: datetime
    action: str
    from_status: Status | None
    to_status: Status
    reason: str | None
    technician_id: int | None


class Page[Item](BaseModel):
    items: list[Item]
    total: int
    page: int
    page_size: int


def paginate(db, stmt, page, size):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.execute(stmt.offset(min(total, (page - 1) * size)).limit(size)).mappings()
    return dict(items=list(rows), total=total, page=page, page_size=size)


def visible(actor):
    if actor.role == "admin":
        return True
    if actor.role == "requester":
        return T.c.requester_id == actor.id
    if actor.role == "technician":
        return T.c.technician_id == actor.id
    raise HTTPException(403)


def projection(model):
    return select(C.c.name.label("category_name"),
                  *(T.c[k] for k in model.model_fields if k != "category_name")).select_from(T.join(C))


def now_utc():
    return datetime.now(UTC).replace(microsecond=0)


def get_detail(db, actor, identifier, now=None):
    row = db.execute(projection(StoredDetail).where(visible(actor), T.c.id == identifier)).mappings().one_or_none()
    if not row:
        raise HTTPException(404)
    now = now or now_utc()
    response, first_delay = evaluate(row.response_due_at, row.started_at, now)
    resolution, final_delay = evaluate(row.resolution_due_at, row.resolved_at, now)
    return Detail(**row, response_sla=response, response_delay_seconds=first_delay,
                  resolution_sla=resolution, resolution_delay_seconds=final_delay)


@router.get("/categories", summary="Listar categorias ativas")
def categories(request: Request, page: Identifier = 1, page_size: int = Query(20, ge=1, le=100)
               ) -> Page[CategoryView]:
    with request.app.state.engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
        return paginate(db, select(C).where(C.c.active).order_by(C.c.id), page, page_size)


def outcome(due, milestone, now):
    return case((milestone.is_(None), case((due < now, "overdue"), else_="pending")),
                (milestone <= due, "met"), else_="late")


def filtered(request: Request, status: Status | None = None, priority: Priority | None = None,
             category_id: Identifier | None = None, requester_id: Identifier | None = None,
             technician_id: Identifier | None = None, response_sla: Sla | None = None,
             resolution_sla: Sla | None = None, q: str | None = Query(None, min_length=1, max_length=120),
             start: Annotated[Instant | None, Query(alias="from")] = None, to: Instant | None = None):
    if start and to and start >= to:
        raise HTTPException(422)
    now = now_utc()
    stmt = projection(Summary).add_columns(
        outcome(T.c.response_due_at, T.c.started_at, now).label("response_sla"),
        outcome(T.c.resolution_due_at, T.c.resolved_at, now).label("resolution_sla"),
    ).where(visible(request.state.actor))
    if q is not None:
        if not q.strip() or not q.isprintable():
            raise HTTPException(422)
        stmt = stmt.where(T.c.title.icontains(q.strip(), autoescape=True))
    if start:
        stmt = stmt.where(T.c.created_at >= start)
    if to:
        stmt = stmt.where(T.c.created_at < to)
    for key, value in dict(status=status, priority=priority, category_id=category_id,
                           requester_id=requester_id, technician_id=technician_id,
                           response_sla=response_sla, resolution_sla=resolution_sla).items():
        if value is not None:
            stmt = stmt.where(stmt.selected_columns[key] == value)
    return stmt


@router.get("/tickets", summary="Consultar a fila visível para o perfil")
def tickets(request: Request, page: Identifier = 1, page_size: int = Query(20, ge=1, le=100),
            stmt=Depends(filtered)) -> Page[Summary]:
    stmt = stmt.order_by(T.c.created_at.desc(), T.c.id.desc())
    with request.app.state.engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
        return paginate(db, stmt, page, page_size)


class Compliance(BaseModel):
    counts: dict[Sla, int]
    percent: str | None


class Metrics(BaseModel):
    total: int
    active: int
    states: dict[Status, int]
    priorities: dict[Priority, int]
    categories: dict[str, int]
    response: Compliance
    resolution: Compliance


def compliance(counts):
    done = counts["met"] + counts["late"]
    percent = None
    if done:
        value = Decimal(100 * counts["met"]) / done
        percent = str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return Compliance(counts=counts, percent=percent)


@router.get("/metrics", summary="Indicadores dos chamados visíveis após filtros")
def metrics(request: Request, stmt=Depends(filtered)) -> Metrics:
    c = stmt.subquery().c
    dimensions = (c.status, c.priority, c.category_name, c.response_sla, c.resolution_sla)
    groups = select(*dimensions, func.count()).group_by(*dimensions)
    states = dict.fromkeys(get_args(Status), 0)
    priorities = dict.fromkeys(get_args(Priority), 0)
    categories = {}
    response = dict.fromkeys(get_args(Sla), 0)
    resolution = response.copy()
    with request.app.state.engine.connect() as db:
        for state, priority, category, first, final, count in db.execute(groups):
            states[state] += count
            priorities[priority] += count
            categories[category] = categories.get(category, 0) + count
            response[first] += count
            resolution[final] += count
    active = sum(states[s] for s in ("open", "triaged", "assigned", "in_progress"))
    return Metrics(total=sum(states.values()), active=active, states=states, priorities=priorities,
                   categories=categories, response=compliance(response), resolution=compliance(resolution))


@router.get("/tickets/{id}", summary="Consultar chamado visível", responses={404: errors[404]})
def ticket(id: routes.Id, request: Request) -> Detail:
    with request.app.state.engine.connect() as db:
        return get_detail(db, request.state.actor, id)


@router.post("/tickets", status_code=201, summary="Abrir chamado próprio como solicitante",
             responses={400: errors[400], 201: {"headers": {"Location": {"schema": {"type": "string"}}}}})
def open_ticket(data: Opening, request: Request, response: Response) -> Detail:
    with request.app.state.engine.begin() as db:
        actor = accounts.authorize(db, request.state.identity, "create")
        category = select(C.c.id).where(C.c.id == data.category_id, C.c.active).with_for_update(read=True)
        if db.scalar(category) is None:
            raise HTTPException(422)
        policy = db.execute(select(S).where(S.c.priority == data.priority)).one()
        now = now_utc()
        identifier = db.scalar(insert(T).values(
            **data.model_dump(), requester_id=actor.id, status="open", created_at=now,
            response_due_at=now + timedelta(minutes=policy.response_minutes),
            resolution_due_at=now + timedelta(minutes=policy.resolution_minutes),
        ).returning(T.c.id))
        db.execute(insert(E).values(ticket_id=identifier, sequence=1, action="create",
                                    actor_id=actor.id, at=now))
        result = get_detail(db, actor, identifier, now)
    response.headers["Location"] = f"/api/v1/tickets/{identifier}"
    return result


def require_visible(id: routes.Id, request: Request):
    # RF05: verificar escopo antes de validar os campos do corpo. A transação
    # repete a verificação sob bloqueio caso o responsável tenha mudado.
    with request.app.state.engine.connect() as db:
        if db.scalar(select(T.c.id).where(T.c.id == id, visible(request.state.actor))) is None:
            raise HTTPException(404)


@router.post("/tickets/{id}/actions", summary="Registrar ação no chamado",
             dependencies=[Depends(require_visible)],
             responses=errors)
def classify(id: routes.Id, data: Triage | Assignment | Progress, request: Request) -> Detail:
    with request.app.state.engine.begin() as db:
        # Mesma trava da manutenção de contas para impedir desativação concorrente.
        accounts.lock(db)
        actor = accounts.authorize(db, request.state.identity, "queue")
        current = db.execute(select(T).where(visible(actor), T.c.id == id).with_for_update()).one_or_none()
        if current is None:
            raise HTTPException(404)
        if not allowed(actor, data.action, requester_id=current.requester_id,
                       technician_id=current.technician_id):
            raise HTTPException(403)
        target = current.technician_id
        if isinstance(data, Assignment):
            target = data.technician_id
            users = accounts.U.c
            if db.scalar(select(users.id).where(users.id == target, users.active,
                                                users.role == "technician")) is None:
                raise HTTPException(422)
        if data.action == "reassign":
            if current.status not in ("assigned", "in_progress") or target == current.technician_id:
                raise HTTPException(409)
            status, milestone = current.status, None
        else:
            source, status, milestone = TRANSITIONS[data.action]
            if current.status != source:
                raise HTTPException(409)
        sequence = db.scalar(select(func.max(E.c.sequence)).where(E.c.ticket_id == id))
        if sequence is None:
            raise HTTPException(409)
        now = now_utc()
        changes = dict(status=status, technician_id=target)
        if milestone:
            changes[milestone] = now
        db.execute(update(T).where(T.c.id == id).values(**changes))
        db.execute(insert(E).values(ticket_id=id, sequence=sequence + 1, actor_id=actor.id,
                                    at=now, **data.model_dump()))
        return get_detail(db, actor, id, now)


@router.get("/tickets/{id}/history", summary="Consultar histórico", responses={404: errors[404]})
def history(id: routes.Id, request: Request, page: Identifier = 1,
            page_size: int = Query(20, ge=1, le=100)) -> Page[HistoryEntry]:
    with request.app.state.engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
        if db.scalar(select(T.c.id).where(T.c.id == id, visible(request.state.actor))) is None:
            raise HTTPException(404)
        # O início pode estar em outra página e ter o mesmo horário da transferência.
        start = db.scalar(select(E.c.sequence).where(E.c.ticket_id == id, E.c.action == "start"))
        events = select(E).where(E.c.ticket_id == id).order_by(E.c.sequence)
        result = paginate(db, events, page, page_size)
        entries = []
        for row in result["items"]:
            if row.action == "reassign":
                before = after = "in_progress" if start and start < row.sequence else "assigned"
            else:
                before, after, _ = TRANSITIONS[row.action]
            entries.append(HistoryEntry(**row, from_status=before, to_status=after))
        return Page[HistoryEntry](**(result | {"items": entries}))
