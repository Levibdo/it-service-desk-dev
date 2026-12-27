"""Operações de identidade em transações curtas, com saída pública explícita."""
import re

from fastapi import HTTPException
from sqlalchemy import func, insert, select, update

from app.models import Credential, Ticket, User
from app.security import HASHER, Profile, allowed, issue, verify_password

U, C, T = User.__table__, Credential.__table__, Ticket.__table__
accounts = U.join(C)
public = select(U.c.id, U.c.name, U.c.role, U.c.active, C.c.username).select_from(accounts)


def authenticate(engine, key, data):
    if not re.fullmatch("[a-z0-9_]{3,40}", data.username) or len(data.password) > 128:
        raise HTTPException(401)
    with engine.connect() as db:
        row = db.execute(select(U.c.id, U.c.active, C.c.password_hash, C.c.version)
                         .select_from(accounts).where(C.c.username == data.username)).one_or_none()
    verify_password(row, data.password)
    return issue(key, row.id, row.version)


def authorize(db, identity, action):
    identifier, version = identity
    row = db.execute(public.where(U.c.id == identifier, U.c.active,
                                  C.c.version == version)).mappings().one_or_none()
    if not row:
        raise HTTPException(401)
    actor = Profile(**row)
    if not allowed(actor, action):
        raise HTTPException(403)
    return actor


def profile(db, identifier):
    row = db.execute(public.where(U.c.id == identifier)).mappings().one_or_none()
    if not row:
        raise HTTPException(404)
    return Profile(**row)


def lock(db):
    # Serializa bootstrap, revogação e manutenção do último administrador.
    db.execute(select(func.pg_advisory_xact_lock(50301)))


def create(engine, data, *, identity=None, bootstrap=False):
    hashed = HASHER.hash(data.password.get_secret_value())
    with engine.begin() as db:
        lock(db)
        if bootstrap:
            if data.role != "admin" or db.scalar(select(C.c.user_id).limit(1)) is not None:
                raise HTTPException(409)
        else:
            if identity is None:
                raise HTTPException(403)
            authorize(db, identity, "users")
        identifier = db.scalar(insert(U).values(name=data.name, role=data.role).returning(U.c.id))
        db.execute(insert(C).values(user_id=identifier, username=data.username, password_hash=hashed))
        return profile(db, identifier)


def change(engine, identity, identifier, data):
    values = data.model_dump(exclude_none=True, exclude={"password", "revoke"})
    hashed = HASHER.hash(data.password.get_secret_value()) if data.password else None
    with engine.begin() as db:
        lock(db)
        authorize(db, identity, "users")
        old = profile(db, identifier)
        if old.role == "technician" and (data.active is False or data.role not in (None, old.role)):
            busy = select(T.c.technician_id).where(
                T.c.technician_id == identifier, T.c.status.in_(["assigned", "in_progress"]))
            if db.scalar(busy.limit(1)) is not None:
                raise HTTPException(409)
        if values:
            db.execute(update(U).where(U.c.id == identifier).values(**values))
        if hashed or data.revoke or "active" in values or "role" in values:
            fields = {"version": C.c.version + 1}
            if hashed:
                fields["password_hash"] = hashed
            db.execute(update(C).where(C.c.user_id == identifier).values(**fields))
        if db.scalar(select(U.c.id).select_from(accounts).where(
                U.c.active, U.c.role == "admin").limit(1)) is None:
            raise HTTPException(409)
        return profile(db, identifier)
