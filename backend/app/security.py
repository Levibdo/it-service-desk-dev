import os
import re
import secrets
import time
from functools import cache
from typing import Annotated, Literal

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

Role = Literal["requester", "technician", "admin"]
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
Username = Annotated[str, Field(pattern=r"^[a-z0-9_]{3,40}$")]
TTL = 900
ISSUER = "it-service-desk-dev"
AUDIENCE = "desk-api"
HASHER = PasswordHasher(type=Type.ID)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    @field_validator("name", check_fields=False)
    @classmethod
    def name_clean(cls, value):
        name = value.strip(" ")
        if not name.isprintable() or not name.strip() or len(name) > 120:
            raise ValueError("Nome inválido")
        return name


class Login(Input):
    username: str
    password: SecretStr


class Create(Input):
    username: Username
    name: str
    role: Role
    password: Password


class Change(Input):
    name: str | None = None
    role: Role | None = None
    active: bool | None = None
    password: Password | None = None
    revoke: Literal[True] | None = None

    @model_validator(mode="before")
    @classmethod
    def nonempty(cls, data):
        if not isinstance(data, dict) or not data or None in data.values():
            raise ValueError("Alteração inválida")
        if "revoke" in data and data["revoke"] is not True:
            raise ValueError("Revogação inválida")
        return data


class Profile(BaseModel):
    id: int
    username: str
    name: str
    role: Role
    active: bool


class Page(BaseModel):
    items: list[Profile]
    total: int
    page: int
    page_size: int


class Token(BaseModel):
    access_token: str = Field(repr=False)
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int = TTL


def signing_key():
    value = os.getenv("JWT_SECRET", "")
    if not re.fullmatch("[0-9a-f]{64}", value) or len(set(value)) < 8:
        raise ValueError("Configure JWT_SECRET com 32 bytes aleatórios em hexadecimal.")
    return bytes.fromhex(value)


@cache
def dummy_hash():
    return HASHER.hash(secrets.token_urlsafe(32))


def verify_password(row, password):
    fallback = dummy_hash()
    try:
        HASHER.verify(row.password_hash if row else fallback, password.get_secret_value())
    except (VerificationError, InvalidHashError):
        raise HTTPException(401) from None
    if not row or not row.active:
        raise HTTPException(401)


def issue(key, identifier, version):
    now = int(time.time())
    payload = dict(iss=ISSUER, aud=AUDIENCE, sub=str(identifier),
                   iat=now, exp=now + TTL, ver=version)
    return Token(access_token=jwt.encode(payload, key, algorithm="HS256"))


def decode(key, headers):
    if len(headers) != 1 or not re.fullmatch(r"(?i:Bearer) [A-Za-z0-9_.-]{1,4096}", headers[0]):
        raise HTTPException(401)
    try:
        data = jwt.decode(headers[0][7:], key, algorithms=["HS256"], issuer=ISSUER,
                          audience=AUDIENCE, options={"strict_aud": True,
                          "require": ["iss", "aud", "sub", "iat", "exp", "ver"]})
        if (any(type(data[k]) is not int for k in ("iat", "exp", "ver"))
                or data["exp"] - data["iat"] != TTL or data["ver"] < 1
                or not re.fullmatch("[1-9][0-9]{0,18}", data["sub"])
                or int(data["sub"]) >= 2**63):
            raise ValueError
        return int(data["sub"]), data["ver"]
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
        raise HTTPException(401) from None


def allowed(actor: Profile, action: str, *, requester_id=None, technician_id=None):
    """Política RF01 para um recurso. IDs devem vir de registros do servidor."""
    if not actor.active:
        return False
    if action in {"categories", "self", "queue"}:
        return True
    if actor.role == "admin":
        return action in {"users", "read", "triage", "assign", "reassign", "close"}
    if actor.role == "requester":
        return action == "create" or (actor.id == requester_id and action in {"read", "close"})
    return actor.role == "technician" and actor.id == technician_id and action in {
        "read", "start", "resolve"
    }
