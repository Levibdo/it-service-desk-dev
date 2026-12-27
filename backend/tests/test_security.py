import os
import re
import secrets
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import jwt
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text

from app import accounts, security
from app.main import app
from app.security import Change, Create, Profile, allowed


class Security(unittest.TestCase):
    def test_permissions(self):
        def actor(role):
            return Profile(id=1, name="Teste", username="teste", role=role, active=True)

        requester, technician, admin = map(actor, ("requester", "technician", "admin"))
        for action in ("read", "close"):
            self.assertTrue(allowed(requester, action, requester_id=1))
            self.assertFalse(allowed(requester, action, requester_id=2))
        for action in ("read", "start", "resolve"):
            self.assertTrue(allowed(technician, action, technician_id=1))
            self.assertFalse(allowed(technician, action, technician_id=2))
        for action in ("users", "assign", "reassign", "triage"):
            self.assertTrue(allowed(admin, action))
            self.assertFalse(allowed(requester, action))
            self.assertFalse(allowed(technician, action))
        self.assertTrue(allowed(requester, "create"))
        self.assertFalse(allowed(admin, "resolve"))
        self.assertFalse(allowed(admin, "unknown"))
        admin.active = False
        self.assertFalse(allowed(admin, "users"))

    def test_jwt(self):
        key = secrets.token_bytes(64)
        token = security.issue(key, 1, 2).access_token
        self.assertEqual(security.decode(key, ["Bearer " + token]), (1, 2))
        claims = jwt.decode(token, key, algorithms=["HS256"], audience=security.AUDIENCE)
        self.assertEqual(claims["exp"] - claims["iat"], 900)
        now = int(time.time())
        invalid = [jwt.encode(claims, key, algorithm="HS512"), token + "bad",
                   jwt.encode(claims, secrets.token_bytes(32))]
        for change in (dict(exp=now-1, iat=now-901), dict(iss="wrong"), dict(aud="wrong"),
                       dict(sub="0"), dict(ver=True), dict(iat=now+60, exp=now+960)):
            invalid.append(jwt.encode(claims | change, key))
        for name in claims:
            invalid.append(jwt.encode({k: v for k, v in claims.items() if k != name}, key))
        for bad in invalid:
            with self.assertRaises(HTTPException) as error:
                security.decode(key, ["Bearer " + bad])
            self.assertEqual(error.exception.status_code, 401)

    def test_key_required(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            security.signing_key()

    def test_hash_and_input(self):
        password = secrets.token_urlsafe()
        a, b = [security.HASHER.hash(password) for _ in range(2)]
        self.assertTrue(a.startswith("$argon2id$") and a != b)
        for length in (11, 129):
            with self.assertRaises(ValidationError):
                Create(username="teste", password=secrets.token_hex(70)[:length],
                       name="Teste", role="admin")
        for data in ({}, {"active": None}, {"role": "owner"}, {"revoke": 1}, {"id": 7}):
            with self.assertRaises(ValidationError):
                Change(**data)

    def test_openapi(self):
        for path, methods in app.openapi()["paths"].items():
            for op in methods.values():
                self.assertEqual(bool(op.get("security")), path not in ("/health", "/api/v1/auth/login"))
                if path.startswith("/api"):
                    self.assertIn("401", op["responses"])
                    if "/users" in path:
                        self.assertIn("403", op["responses"])

    def test_anonymous_and_spoofing(self):
        with patch("app.main.signing_key", return_value=secrets.token_bytes(32)), \
                patch("app.main.database_engine"), TestClient(app) as client:
            for headers in ({"X-Role": "admin", "X-User-Id": "1"}, {"Authorization": "Bearer broken"}):
                r = client.post("/api/v1/users", headers=headers, content="invalid")
                self.assertEqual(r.status_code, 401)
                self.assertEqual(r.headers["www-authenticate"], "Bearer")


@unittest.skipUnless(os.getenv("API_ENV") == "test" and
                     re.fullmatch("test_[a-f0-9]{16}", os.getenv("DB_NAME", "")),
                     "Use bash tests/integration.sh")
class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = cls.enterClassContext(TestClient(app, base_url="http://testserver/api/v1/"))
        cls.password = os.environ["E2E_PASSWORD"]
        cls.first = Create(username="admin_demo", name="Admin Demo", role="admin", password=cls.password)
        cls.root = accounts.create(app.state.engine, cls.first, bootstrap=True)
        cls.admin = cls.login("admin_demo")

    @classmethod
    def login(cls, username):
        result = cls.client.post("auth/login", json=dict(username=username, password=cls.password))
        if result.status_code != 200:
            raise AssertionError("Falha no login de teste")
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    def register(self, role, username):
        data = dict(role=role, username=username, name="Conta fictícia", password=self.password)
        result = self.client.post("users", headers=self.admin, json=data)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(set(result.json()), {"id", "name", "active", "role", "username"})
        return "users/" + str(result.json()["id"]), self.login(username)

    def test_bootstrap_and_conflict(self):
        with self.assertRaises(HTTPException) as error:
            accounts.create(app.state.engine, self.first, bootstrap=True)
        self.assertEqual(error.exception.status_code, 409)
        result = self.client.post("users", headers=self.admin, json=dict(
            username="admin_demo", name="Teste", role="admin", password=self.password))
        self.assertEqual(result.status_code, 409)
        result = self.client.get("users?page_size=1", headers=self.admin)
        self.assertEqual(len(result.json()["items"]), 1)
        self.assertEqual(self.client.get("users?extra=1", headers=self.admin).status_code, 422)

    def test_roles_and_forgery(self):
        for role in ("technician", "requester"):
            path, headers = self.register(role, role + "_demo")
            self.assertEqual(self.client.get("auth/me", headers=headers).json()["role"], role)
            claims = jwt.decode(headers["Authorization"][7:], app.state.key,
                                algorithms=["HS256"], audience=security.AUDIENCE)
            forged = jwt.encode(claims | dict(role="admin"), app.state.key)
            for method in ("GET", "PATCH"):
                r = self.client.request(method, path, headers={
                    "Authorization": "Bearer " + forged, "X-Role": "admin"})
                self.assertEqual(r.status_code, 403)
            self.assertEqual(self.client.post("users", headers=headers).status_code, 403)

    def test_revocation_and_generic_errors(self):
        path, headers = self.register("requester", "revocation_demo")
        for change in (dict(revoke=True), dict(role="technician"), dict(active=False),
                       dict(password=secrets.token_urlsafe())):
            r = self.client.patch(path, json=change, headers=self.admin)
            self.assertEqual(r.status_code, 200)
            if change.get("active") is False:
                inactive = self.client.post("auth/login", json=dict(
                    username="revocation_demo", password=self.password))
                self.assertEqual(inactive.status_code, 401)
                self.assertEqual(self.client.patch(path, json={"active": True},
                                                   headers=self.admin).status_code, 200)
            self.assertEqual(self.client.get("auth/me", headers=headers).status_code, 401)
            if "password" not in change:
                headers = self.login("revocation_demo")
        for username in ("missing_demo", "revocation_demo"):
            invalid = self.client.post("auth/login", json=dict(username=username, password=self.password))
            self.assertEqual(invalid.status_code, 401)
            self.assertEqual(invalid.json(), inactive.json())

    def test_last_admin_concurrently(self):
        path, second = self.register("admin", "backup_demo")
        root = "users/" + str(self.root.id)
        gate = Barrier(2, timeout=10)

        def deactivate(pair):
            target, headers = pair
            gate.wait()
            return self.client.patch(target, headers=headers, json={"active": False}).status_code

        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(deactivate, [(root, self.admin), (path, second)]))
        self.assertEqual(sorted(codes), [200, 409])
        if codes[0] == 200:
            self.assertEqual(self.client.patch(root, headers=second, json={"active": True}).status_code, 200)
            type(self).admin = self.login("admin_demo")
            self.assertEqual(self.client.patch(path, headers=self.admin, json={"active": False}).status_code, 200)
        self.assertEqual(self.client.patch(root, headers=self.admin, json={"role": "seller"}).status_code, 422)
        self.assertEqual(self.client.patch(root, headers=self.admin, json={"role": "technician"}).status_code, 409)

    def test_busy_technician(self):
        path, _ = self.register("technician", "busy_demo")
        tech = int(path.split("/")[-1])
        requester, _ = self.register("requester", "owner_demo")
        with app.state.engine.begin() as db:
            category = db.scalar(text("INSERT INTO categories(name) VALUES ('Demo') RETURNING id"))
            db.execute(text("""
                INSERT INTO tickets(title,description,requester_id,technician_id,category_id,
                                    priority,status,created_at,response_due_at,resolution_due_at)
                VALUES ('Exemplo','Equipamento de teste',:owner,:tech,:category,'P1','assigned',
                        now(),now()+interval '15 minutes',now()+interval '120 minutes')
            """), dict(owner=int(requester.split("/")[-1]), tech=tech, category=category))
        for change in ({"active": False}, {"role": "requester"}):
            self.assertEqual(self.client.patch(path, headers=self.admin, json=change).status_code, 409)

    def test_privacy(self):
        with self.assertLogs(level="INFO") as logs:
            result = self.client.post("users", headers=self.admin, json=dict(password=self.password))
            listing = self.client.get("users", headers=self.admin)
        self.assertEqual(result.status_code, 422)
        output = str(logs.output) + result.text + listing.text
        for secret in (self.password, self.admin["Authorization"][7:], "$argon2id$", "password_hash",
                       os.environ["JWT_SECRET"], os.environ["DB_PASSWORD"]):
            self.assertFalse(secret in output)
