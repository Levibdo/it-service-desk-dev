import os
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.schema import CreateTable

from app.database import database_engine
from app.main import app
from app.models import Base, Ticket, TicketEvent


class Architecture(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(set(app.openapi()["paths"]), {"/health", "/api/v1/auth/login",
                         "/api/v1/auth/me", "/api/v1/users", "/api/v1/users/{id}",
                         "/api/v1/metrics", "/api/v1/categories", "/api/v1/tickets", "/api/v1/tickets/{id}",
                         "/api/v1/tickets/{id}/actions", "/api/v1/tickets/{id}/history"})

    def test_missing_secret(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            database_engine()

    def test_health_failure(self):
        with patch("app.main.signing_key"), patch("app.main.database_engine") as factory, TestClient(app) as client:
            factory.return_value.connect.side_effect = OperationalError(None, None, Exception("private"))
            result = client.get("/health")
            self.assertEqual(result.status_code, 503)
            self.assertNotIn("private", result.text)

    def test_schema(self):
        self.assertEqual(set(Base.metadata.tables),
                         {"users", "credentials", "categories", "sla_policies", "tickets", "ticket_events"})
        self.assertEqual(list(TicketEvent.__table__.primary_key.columns.keys()),
                         ["ticket_id", "sequence"])
        self.assertEqual(len(Ticket.__table__.foreign_keys), 4)
        sql = str(CreateTable(Ticket.__table__).compile(dialect=dialect()))
        self.assertEqual(sql.count("TIMESTAMP(0) WITH TIME ZONE"), 6)


@unittest.skipUnless(os.getenv("API_ENV") == "test" and
                     re.fullmatch("test_[a-f0-9]{16}", os.getenv("DB_NAME", "")),
                     "Execute bash tests/integration.sh")
class Database(unittest.TestCase):
    def setUp(self):
        self.connection = database_engine().connect()
        self.addCleanup(self.connection.close)

    def execute(self, statement, **params):
        return self.connection.execute(text(statement), params)

    def rejects(self, statement, code, **params):
        with self.assertRaises(IntegrityError) as error, self.connection.begin_nested():
            self.execute(statement, **params)
        self.assertEqual(error.exception.orig.sqlstate, code)

    def test_policy(self):
        self.assertEqual(self.execute("SHOW timezone").scalar_one(), "UTC")
        self.assertEqual(self.execute("SELECT * FROM sla_policies ORDER BY priority").all(),
                         [("P1", 15, 120), ("P2", 60, 480), ("P3", 240, 1440), ("P4", 480, 2880)])
        self.assertFalse(self.execute(
            "SELECT has_table_privilege('desk_api','tickets','DELETE')").scalar_one())
        self.rejects("UPDATE sla_policies SET response_minutes=0", "23514")

    def test_integrity(self):
        self.rejects("INSERT INTO users(name,role) VALUES ('Teste','owner')", "23514")
        self.rejects("INSERT INTO users(name,role) VALUES ('Teste',NULL)", "23502")
        actor = self.execute("INSERT INTO users(name,role) VALUES ('Teste','requester') RETURNING id").scalar_one()
        category = self.execute("INSERT INTO categories(name) VALUES ('Rede de teste') RETURNING id").scalar_one()
        self.rejects("INSERT INTO categories(name) VALUES ('Rede de teste')", "23505")
        ticket = self.execute("""
            INSERT INTO tickets(title,description,requester_id,category_id,priority,status,
                                created_at,response_due_at,resolution_due_at)
            VALUES ('Conexão','Sem conexão na sala',:actor,:category,'P1','open',
                    now(),now()+interval '15 minutes',now()+interval '2 hours') RETURNING id
        """, actor=actor, category=category).scalar_one()
        for change, code in [("status='assigned'", "23514"), ("priority='P9'", "23503"),
                             ("title=' abcde'", "23514"), ("category_id=-1", "23503"),
                             ("response_due_at=created_at", "23514")]:
            self.rejects(f"UPDATE tickets SET {change} WHERE id=:ticket", code, ticket=ticket)
        event = """INSERT INTO ticket_events(ticket_id,sequence,actor_id,action,at)
                   VALUES (:ticket,:seq,:actor,:action,now())"""
        args = dict(ticket=ticket, actor=actor, seq=1, action="create")
        self.execute(event, **args)
        self.rejects(event, "23505", **args)
        self.rejects(event, "23514", ticket=ticket, actor=actor, seq=2, action="triage")
        self.rejects("DELETE FROM tickets WHERE id=:ticket", "23503", ticket=ticket)
