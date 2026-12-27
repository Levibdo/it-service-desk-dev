import json
from pathlib import Path
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event, insert, text

from app import accounts, security
from app.main import app
from app.tickets import Assignment, Opening, Triage, utc

BODY = dict(title="  Falha de rede  ", description="Sem acesso no laboratório", priority="P1", category_id=1)


class TicketContract(unittest.TestCase):
    def test_limits(self):
        for field, low, high in (("title", 5, 120), ("description", 10, 2000)):
            for length in (low, high):
                Opening(**(BODY | {field: "x" * length}))
            for value in ("x" * (low - 1), "x" * (high + 1), " " * low, "a\nb" * 5, None):
                with self.assertRaises(ValidationError):
                    Opening(**(BODY | {field: value}))
        for change in (dict(priority="p1"), dict(category_id=True), dict(category_id="1"),
                       dict(category_id=0), dict(technician_id=1), dict(requester_id=1),
                       dict(created_at="2026-01-01"), dict(status="open")):
            with self.assertRaises(ValidationError):
                Opening(**(BODY | change))

    def test_actions(self):
        for value in (True, "3", None, -1):
            with self.assertRaises(ValidationError):
                Assignment(action="assign", technician_id=value, reason="Teste")
        for reason in ("    ", "1234", "a" * 501):
            with self.assertRaises(ValidationError):
                Triage(action="triage", reason=reason)

    def test_dates(self):
        for value in ("2026-02-29T00:00:00Z", "2026-01-01", "2026-01-01T01:00:00+01:00"):
            with self.assertRaises(ValueError):
                utc(value)

    def test_anonymous(self):
        with patch("app.main.signing_key"), patch("app.main.database_engine"), TestClient(app) as c:
            for path in ("categories", "tickets", "tickets/1", "metrics"):
                self.assertEqual(c.get("/api/v1/" + path).status_code, 401)
            self.assertEqual(c.post("/api/v1/tickets", json=BODY).status_code, 401)


@unittest.skipUnless(os.getenv("API_ENV") == "test" and
                     re.fullmatch("test_[a-f0-9]{16}", os.getenv("DB_NAME", "")),
                     "Use bash tests/integration.sh")
class TicketDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = cls.enterClassContext(TestClient(app, base_url="http://testserver/api/v1/"))
        cls.ids, cls.headers = {}, {}
        with app.state.engine.begin() as db:
            cls.category = db.scalar(text("SELECT id FROM categories WHERE name='Rede'"))
            cls.inactive = db.scalar(text(
                "INSERT INTO categories(name,active) VALUES ('Legado',false) RETURNING id"))
            for label, role in (("admin", "admin"), ("owner", "requester"), ("other", "requester"),
                                ("tech", "technician"), ("next", "technician"), ("race", "technician"),
                                ("off", "technician")):
                uid = db.scalar(insert(accounts.U).values(name="Teste", role=role,
                                active=label != "off").returning(accounts.U.c.id))
                db.execute(insert(accounts.C).values(user_id=uid, username="fixture_" + label,
                           password_hash=security.HASHER.hash(os.environ["E2E_PASSWORD"])))
                cls.ids[label] = uid
                token = security.issue(app.state.key, uid, 1).access_token
                cls.headers[label] = {"Authorization": "Bearer " + token}

    def call(self, role, path, code=200, body=None):
        response = self.client.request("POST" if body is not None else "GET", path,
                                       headers=self.headers[role], json=body)
        self.assertEqual(response.status_code, code)
        if code == 201:
            self.assertEqual(response.headers["location"], "/api/v1/tickets/" + str(response.json()["id"]))
        if code >= 400:
            self.assertEqual(set(response.json()["error"]), {"code", "message", "fields"})
        return response.json()

    def create(self, **fields):
        return self.call("owner", "tickets", 201, BODY | {"category_id": self.category} | fields)

    def action(self, path, action, technician=None, code=200):
        body = dict(action=action, reason="Diagnóstico fictício")
        if technician is not None:
            body["technician_id"] = technician
        return self.call("admin", path + "/actions", code, body)

    def test_open_and_scope(self):
        item = self.create(title="Registro persistente")
        path = f"tickets/{item['id']}"
        self.assertEqual(item["requester_id"], self.ids["owner"])
        self.assertIsNone(item["technician_id"])
        self.assertEqual(item["status"], "open")
        self.assertEqual(self.call("owner", path), item)
        self.assertEqual(self.call("admin", path), item)
        for role in ("other", "tech"):
            self.call(role, path, 404)
            self.assertEqual(self.call(role, "tickets?status=open")["total"], 0)
        for role in ("admin", "tech"):
            self.call(role, "tickets", 403, BODY)
        self.call("owner", path + "/actions", 403, {})
        self.call("owner", "tickets", 422, BODY | {"requester_id": self.ids["other"]})
        for field, minutes in (("response_due_at", 15), ("resolution_due_at", 120)):
            self.assertEqual(utc(item[field]) - utc(item["created_at"]), timedelta(minutes=minutes))

    def test_categories(self):
        data = self.call("owner", "categories?page_size=2")
        self.assertEqual(len(data["items"]), 2)
        self.assertNotIn(self.inactive, [c["id"] for c in self.call("owner", "categories")["items"]])
        for invalid in (self.inactive, 2**63 - 1):
            self.call("owner", "tickets", 422, BODY | {"category_id": invalid})

    def test_filter_and_paging(self):
        stamp = utc("2026-03-01T01:00:00Z")
        with patch("app.tickets.datetime", wraps=datetime) as clock:
            clock.now.return_value = stamp
            a, b = [self.create(priority="P4") for _ in range(2)]
        params = (f"tickets?category_id={self.category}&priority=P4&requester_id={self.ids['owner']}"
                  "&status=open&from=2026-03-01T01:00:00Z&to=2026-03-01T01:00:01Z&page_size=1")
        for page, expected in enumerate(([b["id"]], [a["id"]], []), 1):
            result = self.call("admin", params + f"&page={page}")
            self.assertEqual(result["total"], 2)
            self.assertEqual([t["id"] for t in result["items"]], expected)
            for row in result["items"]:
                self.assertNotIn("description", row)
        self.assertEqual(self.call("other", params)["total"], 0)
        self.assertEqual(self.call("owner", "tickets?priority=P4&to=2026-03-01T01:00:00Z")["total"], 0)
        for query in ("page=0", "page_size=101", "x=1", "page=1&page=2", "status=wrong",
                      "from=oops", "from=2026-03-02T00:00:00Z&to=2026-03-01T00:00:00Z"):
            self.call("admin", "tickets?" + query, 422)

    def test_assignment(self):
        path = "tickets/" + str(self.create()["id"])
        tech = self.ids["tech"]
        self.action(path, "assign", tech, 409)
        self.action(path, "triage")
        for invalid in (self.ids["off"], self.ids["owner"], 2**63 - 1):
            self.action(path, "assign", invalid, 422)
        self.action(path, "assign", tech)
        self.assertEqual(self.call("tech", path)["technician_id"], tech)
        self.action(path, "reassign", tech, 409)
        self.action(path, "reassign", self.ids["next"])
        self.call("tech", path, 404)
        self.assertEqual(self.call("next", path)["technician_id"], self.ids["next"])

    def race(self, first, second):
        gate = Barrier(2, timeout=10)

        def submit(request):
            gate.wait()
            return request().status_code

        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(submit, [first, second]))

    def test_concurrent_assignment(self):
        identifier = self.create()["id"]
        path = f"tickets/{identifier}"
        self.action(path, "triage")

        def assign():
            return self.client.post(path + "/actions", headers=self.headers["admin"], json=dict(
                action="assign", reason="Teste de disputa", technician_id=self.ids["tech"]))

        self.assertEqual(sorted(self.race(assign, assign)), [200, 409])
        with app.state.engine.connect() as db:
            events = db.execute(text("SELECT sequence, action FROM ticket_events WHERE ticket_id=:id "
                                     "ORDER BY sequence"), {"id": identifier}).all()
            self.assertEqual(events, [(1, "create"), (2, "triage"), (3, "assign")])

    def test_deactivation_race(self):
        path = "tickets/" + str(self.create()["id"])
        self.action(path, "triage")
        uid = self.ids["race"]
        headers = self.headers["admin"]
        result = self.race(
            lambda: self.client.post(path + "/actions", headers=headers, json=dict(
                action="assign", reason="Teste de disputa", technician_id=uid)),
            lambda: self.client.patch(f"users/{uid}", headers=headers, json={"active": False}))
        self.assertIn(result, ([200, 409], [422, 200]))

    def test_atomic_rollback(self):
        def fail(connection, cursor, statement, parameters, context, many):
            if statement.startswith("INSERT INTO ticket_events"):
                connection.exec_driver_sql("SELECT 1/0")

        before = self.call("owner", "tickets")["total"]
        event.listen(app.state.engine, "before_cursor_execute", fail)
        try:
            self.call("owner", "tickets", 503, BODY | {"category_id": self.category})
        finally:
            event.remove(app.state.engine, "before_cursor_execute", fail)
        self.assertEqual(self.call("owner", "tickets")["total"], before)

    def assigned(self):
        path = "tickets/" + str(self.create()["id"])
        self.action(path, "triage")
        self.action(path, "assign", self.ids["tech"])
        return path

    def progress(self, role, path, action, code=200):
        return self.call(role, path + "/actions", code, dict(action=action, reason="  Teste de fluxo  "))

    def test_workflow_transfer_and_permissions(self):
        path = self.assigned()
        self.progress("admin", path, "start", 403)
        self.progress("owner", path, "start", 403)
        self.progress("next", path, "start", 404)
        self.progress("tech", path, "resolve", 409)
        self.progress("owner", path, "close", 409)
        self.call("tech", path + "/actions", 422, dict(action="start", reason="    "))
        first = self.progress("tech", path, "start")
        self.action(path, "reassign", self.ids["next"])
        self.call("tech", path + "/history", 404)
        self.progress("tech", path, "resolve", 404)
        self.progress("next", path, "start", 409)
        self.progress("next", path, "resolve")
        self.progress("next", path, "close", 403)
        self.progress("other", path, "close", 404)
        last = self.progress("admin", path, "close")
        self.assertEqual(last["started_at"], first["started_at"])
        self.assertEqual(last["technician_id"], self.ids["next"])
        self.progress("next", path, "start", 409)
        self.progress("owner", path, "close", 409)
        self.action(path, "reassign", self.ids["tech"], 409)
        history = self.call("owner", path + "/history")
        self.assertEqual(history["total"], 7)
        rows = history["items"]
        self.assertEqual([row["sequence"] for row in rows], list(range(1, 8)))
        self.assertEqual([row["from_status"] for row in rows],
                         [None] + [row["to_status"] for row in rows[:-1]])
        self.assertEqual(rows[4]["to_status"], "in_progress")
        self.assertEqual(self.call("next", path + "/history?page=5&page_size=1")["items"], rows[4:5])
        for index, role, field in ((3, "tech", "started_at"), (5, "next", "resolved_at"),
                                   (6, "admin", "closed_at")):
            self.assertEqual(rows[index]["at"], last[field])
            self.assertEqual(rows[index]["actor_id"], self.ids[role])
            self.assertEqual(rows[index]["reason"], "Teste de fluxo")

    def test_workflow_concurrent_start(self):
        path = self.assigned()

        def start():
            return self.client.post(path + "/actions", headers=self.headers["tech"],
                                    json=dict(action="start", reason="Teste simultâneo"))

        self.assertEqual(sorted(self.race(start, start)), [200, 409])
        rows = self.call("tech", path + "/history")["items"]
        self.assertEqual([r["action"] for r in rows], ["create", "triage", "assign", "start"])
        self.assertEqual(rows[-1]["at"], self.call("owner", path)["started_at"])

    def test_workflow_rollback(self):
        path = self.assigned()
        before = self.progress("tech", path, "start")
        history = self.call("owner", path + "/history")

        def fail(connection, cursor, statement, parameters, context, many):
            if statement.startswith("INSERT INTO ticket_events"):
                connection.exec_driver_sql("SELECT 1/0")

        event.listen(app.state.engine, "before_cursor_execute", fail)
        try:
            self.progress("tech", path, "resolve", 503)
        finally:
            event.remove(app.state.engine, "before_cursor_execute", fail)
        self.assertEqual(self.call("owner", path), before)
        self.assertEqual(self.call("owner", path + "/history"), history)
        self.progress("tech", path, "resolve")

    def test_workflow_sample(self):
        sample = json.loads((Path(__file__).resolve().parents[2] / "examples/tickets.json").read_text())
        roles = {1: "owner", 2: "other", 3: "tech", 4: "next", 5: "admin"}
        delays = {101: (0, 0), 102: (60, 60), 103: (3600, 0), 104: (0, 0), 105: (0, 0)}
        categories = {c["name"]: c["id"] for c in self.call("admin", "categories")["items"]}
        mapping = {c["id"]: categories[c["name"]] for c in sample["categories"] if c["active"]}
        with patch("app.tickets.now_utc") as clock:
            ids = {}
            for ticket in sample["tickets"]:
                for entry in ticket["events"]:
                    clock.return_value = utc(entry["at"])
                    role = roles[entry["actor_id"]]
                    if entry["action"] == "create":
                        body = {k: ticket[k] for k in ("title", "description", "priority")}
                        body["category_id"] = mapping[ticket["category_id"]]
                        path = "tickets/" + str(self.call(role, "tickets", 201, body)["id"])
                    else:
                        body = dict(action=entry["action"], reason=entry["reason"])
                        if "technician_id" in entry:
                            body["technician_id"] = self.ids[roles[entry["technician_id"]]]
                        self.call(role, path + "/actions", 200, body)
                clock.return_value = utc(sample["as_of"])
                ids[ticket["id"]] = int(path.split("/")[-1])
                detail = self.call("admin", path)
                for key, value in ticket["expected"].items():
                    self.assertEqual(detail[key], value)
                self.assertEqual((detail["response_delay_seconds"], detail["resolution_delay_seconds"]),
                                 delays[ticket["id"]])
                if ticket["id"] == 105:
                    clock.return_value += timedelta(seconds=1)
                    overdue = self.call("owner", path)
                    self.assertEqual((overdue["response_sla"], overdue["response_delay_seconds"]),
                                     ("overdue", 1))


            clock.return_value = utc(sample["as_of"])
            self.check_sample_metrics(ids)

    def check_sample_metrics(self, ids):
        interval = "?from=2026-03-01T03:00:00Z&to=2026-03-02T12:00:00Z"
        data = self.call("admin", "metrics" + interval)
        self.assertEqual((data["total"], data["active"]), (5, 3))
        self.assertEqual(data["states"], dict(open=1, triaged=0, assigned=1, in_progress=1,
                                             resolved=1, closed=1))
        self.assertEqual(data["priorities"], dict(P1=2, P2=1, P3=1, P4=1))
        self.assertEqual(data["categories"], dict(Rede=2, Acesso=1, Software=1, Equipamento=1))
        self.assertEqual(data["response"], dict(percent="66.67", counts=dict(
            met=2, late=1, pending=1, overdue=1)))
        self.assertEqual(data["resolution"], dict(percent="50.00", counts=dict(
            met=1, late=1, pending=3, overdue=0)))
        for page, expected in enumerate(([105, 101], [103, 102], [104], []), 1):
            result = self.call("admin", "tickets" + interval + f"&page_size=2&page={page}")
            self.assertEqual(result["total"], 5)
            self.assertEqual([r["id"] for r in result["items"]], [ids[i] for i in expected])
        for role, total in (("owner", 3), ("other", 2), ("next", 2)):
            self.assertEqual(self.call(role, "metrics" + interval)["total"], total)
        query = interval + "&status=open&priority=P1&response_sla=pending&resolution_sla=pending"
        only = self.call("owner", "metrics" + query)
        self.assertEqual(only["total"], 1)
        for key in ("response", "resolution"):
            self.assertIsNone(only[key]["percent"])
        self.assertEqual(self.call("owner", "tickets" + query)["items"][0]["id"], ids[105])
        self.assertEqual(self.call("admin", "metrics" + interval + "&response_sla=overdue")["total"], 1)

    def test_metrics_independent_sql(self):
        with patch("app.tickets.now_utc", return_value=utc("2026-05-01T12:00:00Z")):
            path = self.assigned()
            self.progress("tech", path, "start")
            self.create()
        instant = utc("2026-05-01T12:30:00Z")
        with patch("app.tickets.now_utc", return_value=instant):
            result = self.call("owner", "metrics?from=2026-05-01T12:00:00Z&to=2026-05-01T12:01:00Z")
        with app.state.engine.connect() as db:
            totals = db.execute(text("""
                SELECT count(DISTINCT id), count(*) FILTER (WHERE status NOT IN ('closed','resolved')),
                    count(*) FILTER (WHERE started_at <= created_at + interval '15 minutes'),
                    count(*) FILTER (WHERE started_at IS NULL AND :now > created_at + interval '15 minutes'),
                    count(*) FILTER (WHERE resolved_at IS NULL AND :now <= created_at + interval '2 hours')
                FROM tickets WHERE requester_id=:owner AND priority='P1'
                AND created_at='2026-05-01 12:00:00+00'
            """), dict(owner=self.ids["owner"], now=instant)).one()
        self.assertEqual(tuple(totals), (2, 2, 1, 1, 2))
        self.assertEqual(tuple(totals), (result["total"], result["active"], result["response"]["counts"]["met"],
                         result["response"]["counts"]["overdue"], result["resolution"]["counts"]["pending"]))

    def test_metrics_filters(self):
        self.create(title="Impressora 50%_XY")
        for resource in ("metrics", "tickets"):
            for query in ("response_sla=no", "resolution_sla=late&resolution_sla=met", "q=%20", "q=a&q=b"):
                self.call("admin", resource + "?" + query, 422)
            self.assertEqual(self.call("owner", resource + "?q=%25_xy")["total"], 1)
            self.assertEqual(self.call("other", resource + "?q=%25_xy")["total"], 0)
        self.call("owner", "metrics?page=1", 422)


class SlaBoundary(unittest.TestCase):
    def test_inclusive_and_frozen(self):
        from app.workflow import evaluate

        due = utc("2026-03-02T12:00:00Z")
        for seconds, pending, completed in ((-1, "pending", "met"), (0, "pending", "met"),
                                            (1, "overdue", "late")):
            instant = due + timedelta(seconds=seconds)
            self.assertEqual(evaluate(due, None, instant), (pending, max(seconds, 0)))
            self.assertEqual(evaluate(due, instant, due + timedelta(days=30)),
                             (completed, max(seconds, 0)))
