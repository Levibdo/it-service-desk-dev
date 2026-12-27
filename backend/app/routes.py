from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app import accounts
from app.security import Change, Create, Login, Page, Profile, Token, allowed, decode

ERRORS = {
    400: ("invalid_json", "JSON malformado."),
    401: ("unauthorized", "Credenciais inválidas ou sessão expirada."),
    403: ("forbidden", "Acesso negado."),
    404: ("not_found", "Recurso não encontrado."),
    409: ("conflict", "Conflito com o estado atual do recurso."),
    415: ("unsupported_media_type", "Envie JSON."),
    422: ("invalid_request", "Verifique os campos informados."),
    500: ("internal_error", "Erro interno."),
    503: ("unavailable", "Serviço indisponível."),
}


class Detail(BaseModel):
    code: str
    message: str
    fields: list[str]


class Error(BaseModel):
    error: Detail


def authenticate_request(request, action):
    identity = decode(request.app.state.key, request.headers.getlist("authorization"))
    with request.app.state.engine.connect() as db:
        request.state.actor = accounts.authorize(db, identity, action)
    request.state.identity = identity


class Guarded(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()
        params = {p.alias for dep in [self.dependant, *self.dependant.dependencies]
                  for p in dep.query_params}
        actions = {"me": "self", "users": "users", "detail": "users",
                   "register": "users", "edit": "users",
                   "categories": "categories", "open_ticket": "create", "tickets": "queue",
                   "ticket": "queue", "classify": "queue", "history": "queue", "metrics": "queue"}

        async def guard(request: Request):
            if self.name != "login":
                await run_in_threadpool(authenticate_request, request, actions.get(self.name))
            query = request.query_params
            if set(query) - params or len(query.multi_items()) != len(query):
                raise HTTPException(422)
            if await request.body():
                if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                    raise HTTPException(415)
                if not self.body_field:
                    raise HTTPException(422)
            if self.name == "classify":
                try:
                    data = await request.json()
                except (ValueError, UnicodeError):
                    raise HTTPException(400) from None
                action = data.get("action") if isinstance(data, dict) else None
                actor = request.state.actor
                # Só a permissão do perfil. O recurso real é verificado sob trava.
                if action in ("triage", "assign", "reassign", "start", "resolve", "close"):
                    if not allowed(actor, action, requester_id=actor.id, technician_id=actor.id):
                        raise HTTPException(403)
                elif action is None and actor.role != "admin":
                    raise HTTPException(403)
            return await handle(request)
        return guard


def router(tag, statuses, protected=True):
    return APIRouter(prefix="/api/v1", tags=[tag], route_class=Guarded,
                     dependencies=[Depends(HTTPBearer(auto_error=False, bearerFormat="JWT"))]
                     if protected else [],
                     responses={s: {"description": ERRORS[s][1], "model": Error}
                                for s in statuses})


common = (401, 415, 422, 500, 503)
auth = router("Autenticação", (*common, 400), protected=False)
session = router("Sessão", common)
admin = router("Administração de usuários", (*common, 403))
Id = Annotated[int, Path(gt=0, le=2**63 - 1)]


@auth.post("/auth/login", summary="Obter JWT Bearer por 15 minutos")
def login(data: Login, request: Request, response: Response) -> Token:
    response.headers["Cache-Control"] = "no-store"
    return accounts.authenticate(request.app.state.engine, request.app.state.key, data)


@session.get("/auth/me", summary="Consultar a própria identidade ativa")
def me(request: Request) -> Profile:
    return request.state.actor


@admin.get("/users", summary="Listar contas por ID crescente")
def users(request: Request, page: int = Query(1, ge=1, le=2**63 - 1),
          page_size: int = Query(20, ge=1, le=100)) -> Page:
    with request.app.state.engine.connect().execution_options(isolation_level="REPEATABLE READ") as db:
        total = db.scalar(select(func.count()).select_from(accounts.accounts))
        rows = db.execute(accounts.public.order_by(accounts.U.c.id)
                          .offset(min((page - 1) * page_size, total)).limit(page_size))
        return Page(items=[Profile(**row) for row in rows.mappings()], total=total,
                    page=page, page_size=page_size)


@admin.get("/users/{id}", summary="Consultar conta", responses={404: {"model": Error}})
def detail(id: Id, request: Request) -> Profile:
    with request.app.state.engine.connect() as db:
        return accounts.profile(db, id)


@admin.post("/users", status_code=201, summary="Criar conta ativa",
            responses={s: {"model": Error, "description": ERRORS[s][1]} for s in (400, 409)})
def register(data: Create, request: Request, response: Response) -> Profile:
    result = accounts.create(request.app.state.engine, data, identity=request.state.identity)
    response.headers["Location"] = f"/api/v1/users/{result.id}"
    return result


@admin.patch("/users/{id}", summary="Alterar conta ou revogar sessões com revoke=true",
             responses={s: {"model": Error, "description": ERRORS[s][1]} for s in (400, 404, 409)})
def edit(id: Id, data: Change, request: Request) -> Profile:
    return accounts.change(request.app.state.engine, request.state.identity, id, data)
