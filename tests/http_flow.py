"""HTTP real no projeto efêmero, sem imprimir respostas ou credenciais."""
import json
import os
import re
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.client import HTTPConnection
from threading import Barrier


def send(path, token=None, data=None, port=8010):
    client = HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        client.request("GET" if data is None else "POST", "/api/v1/" + path,
                       json.dumps(data) if data is not None else None, headers)
        response = client.getresponse()
        return response.status, json.loads(response.read())
    finally:
        client.close()


class LiveDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = os.environ["DB_NAME"]
        if not re.fullmatch("test_[a-f0-9]{16}", name):
            raise RuntimeError("Use a integração isolada")
        cls.tokens = {}
        for role in ("admin", "requester", "technician", "owner"):
            code, result = send("auth/login", data=dict(username=role + "_demo",
                                password=os.environ["E2E_PASSWORD"]), port=5175)
            if code != 200:
                raise RuntimeError("Login da instalação isolada falhou")
            cls.tokens[role] = result["access_token"]

    def call(self, role, path, code=200, data=None):
        status, result = send(path, self.tokens.get(role), data)
        self.assertEqual(status, code)
        return result

    def test_identity(self):
        self.call(None, "metrics", 401)
        for role in ("requester", "technician"):
            self.call(role, "users", 403)
            self.assertEqual(self.call(role, "auth/me")["role"], role)
        self.call("admin", "tickets", 403, {})
        self.call("requester", "tickets", 422, {"title": " "})

    def test_lifecycle(self):
        tech = self.call("technician", "auth/me")["id"]
        category = next(c for c in self.call("admin", "categories")["items"] if c["name"] == "Rede")
        item = self.call("requester", "tickets", 201, dict(title="Enlace HTTP fictício",
                         category_id=category["id"], priority="P2", description="Teste de conectividade"))
        path = f"tickets/{item['id']}"
        for key, minutes in (("response", 60), ("resolution", 480)):
            self.assertEqual(datetime.fromisoformat(item[key + "_due_at"]) -
                             datetime.fromisoformat(item["created_at"]), timedelta(minutes=minutes))
        for role in ("owner", "technician"):
            self.call(role, path, 404)
            self.call(role, path + "/history", 404)
            self.assertEqual(self.call(role, "metrics?q=Enlace%20HTTP")["total"], 0)
        actions = path + "/actions"
        self.call("owner", actions, 404, dict(action="close", reason="x"))
        self.call("requester", actions, 422, dict(action="close", reason="x"))
        self.call("requester", actions, 403, dict(action="triage", reason="Diagnóstico"))
        self.call("admin", actions, data=dict(action="triage", reason="Diagnóstico"))
        self.call("admin", actions, data=dict(action="assign", technician_id=tech, reason="Atribuição"))
        self.call("technician", actions, 409, dict(action="resolve", reason="Prematuro"))
        gate = Barrier(2, timeout=10)

        def start():
            gate.wait()
            return send(actions, self.tokens["technician"], dict(action="start", reason="Analisando"))[0]

        with ThreadPoolExecutor(2) as pool:
            attempts = [pool.submit(start) for _ in range(2)]
            self.assertEqual(sorted(task.result() for task in attempts), [200, 409])
        self.call("technician", actions, data=dict(action="resolve", reason="Restaurado"))
        self.call("requester", actions, data=dict(action="close", reason="Confirmado"))
        events = self.call("admin", path + "/history")["items"]
        self.assertEqual([e["action"] for e in events], ["create", "triage", "assign", "start", "resolve", "close"])
        self.assertEqual([e["sequence"] for e in events], list(range(1, 7)))
        metrics = self.call("admin", "metrics?q=Enlace%20HTTP")
        # Recalcular pelo histórico, sem usar prazos nem classificações da API.
        db = os.environ["DB_NAME"]
        sql = """
            WITH times AS (
                SELECT t.id, min(at) FILTER (WHERE action='create') AS opened,
                       min(at) FILTER (WHERE action='start') AS started,
                       min(at) FILTER (WHERE action='resolve') AS solved,
                       count(*) FILTER (WHERE action='close') AS closed
                FROM tickets t JOIN ticket_events e ON t.id=e.ticket_id
                WHERE t.title='Enlace HTTP fictício' AND priority='P2' GROUP BY t.id
            )
            SELECT count(*), sum(closed),
                   round(100.0 * count(*) FILTER (WHERE started-opened <= interval '1 hour')
                         / nullif(count(started),0), 2),
                   round(100.0 * count(*) FILTER (WHERE solved-opened <= interval '8 hours')
                         / nullif(count(solved),0), 2)
            FROM times
        """
        output = subprocess.check_output([
            "docker", "compose", "-p", "desk-dev-test-" + db[5:], "--env-file", "/dev/null",
            "-f", "compose.yaml", "exec", "-T", "db", "psql", "-XAt", "-U", "postgres",
            "-d", db, "-c", sql], text=True)
        self.assertEqual(output.strip().split("|"), [str(metrics["total"]), str(metrics["states"]["closed"]),
                         metrics["response"]["percent"], metrics["resolution"]["percent"]])
        self.assertEqual((metrics["active"], metrics["total"]), (0, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
