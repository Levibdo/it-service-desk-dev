from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app import routes, tickets
from app.security import signing_key
from app.database import database_engine


@asynccontextmanager
async def lifespan(app):
    app.state.key = signing_key()
    engine = database_engine()
    app.state.engine = engine
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="Service Desk de TI", lifespan=lifespan)


@app.get("/health")
def health(request: Request):
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT priority FROM sla_policies LIMIT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "Banco indisponível ou migração pendente.") from None
    return {"status": "ok"}


def error(status):
    code, message = routes.ERRORS[status]
    return JSONResponse({"error": {"code": code, "message": message, "fields": []}},
                        status_code=status, headers={"WWW-Authenticate": "Bearer"} if status == 401 else {})


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(exc.status_code)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return error(400 if any(e["type"] == "json_invalid" for e in exc.errors()) else 422)


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    if isinstance(exc, IntegrityError):
        return error(409 if exc.orig.sqlstate == "23505" else 500)
    return error(503)


for router in (routes.auth, routes.session, routes.admin, tickets.router):
    app.include_router(router)
