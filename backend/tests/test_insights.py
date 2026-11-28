import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

import app.main as main_module
from app.db.database import Database
from app.services.insights import find_cycles
from app.services.metrics import compute_file_metrics


class MetricsTest(unittest.TestCase):
    def test_python_complexity_and_docstrings(self):
        code = (
            "def simple():\n    '''doc'''\n    return 1\n\n"
            "def branchy(a, b):\n    if a and b:\n        for i in range(3):\n            if i:\n                return i\n    return 0\n"
        )
        m = compute_file_metrics(code, "Python", [])
        by_name = {f["name"]: f for f in m["functions"]}
        self.assertEqual(by_name["simple"]["complexity"], 1)
        self.assertEqual(by_name["branchy"]["complexity"], 5)  # base + if + and + for + if
        self.assertEqual((m["public_defs"], m["documented_defs"]), (2, 1))
        self.assertFalse(m["approximate"])

    def test_brace_language_function_length(self):
        code = "function a() {\n  if (x) { return 1; }\n  return 2;\n}\n\nconst b = (p) => {\n  return p ? 1 : 2;\n};\n"
        symbols = [{"kind": "function", "name": "a", "line": 1}, {"kind": "function", "name": "b", "line": 6}]
        m = compute_file_metrics(code, "TypeScript", symbols)
        by_name = {f["name"]: f for f in m["functions"]}
        self.assertEqual(by_name["a"]["length"], 4)
        self.assertEqual(by_name["b"]["length"], 3)
        self.assertTrue(m["approximate"])

    def test_destructured_params_do_not_end_function_early(self):
        code = "const View = ({ a, b }: Props) => {\n  const x = { k: 1 };\n  return x;\n};\n"
        m = compute_file_metrics(code, "TypeScript JSX", [{"kind": "function", "name": "View", "line": 1}])
        self.assertEqual(m["functions"][0]["length"], 4)


class CycleTest(unittest.TestCase):
    def test_detects_cycle_and_reports_path(self):
        edges = [{"from": "a.py", "to": "b.py", "label": ""}, {"from": "b.py", "to": "c.py", "label": ""}, {"from": "c.py", "to": "a.py", "label": ""}, {"from": "c.py", "to": "d.py", "label": ""}]
        cycles = find_cycles(edges)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0]["members"], ["a.py", "b.py", "c.py"])
        self.assertEqual(cycles[0]["path"][0], cycles[0]["path"][-1])

    def test_acyclic_graph_has_no_cycles(self):
        self.assertEqual(find_cycles([{"from": "a", "to": "b", "label": ""}]), [])


class InsightsApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="repomind_insights_"))
        main_module.db = Database(str(self.tmp / "t.db"))
        self.client = TestClient(main_module.app)
        self.repo = self.tmp / "svc"
        (self.repo / "backend" / "app").mkdir(parents=True)
        (self.repo / "backend" / "tests").mkdir(parents=True)
        (self.repo / "README.md").write_text("# Svc\n\nTiny.\n")
        (self.repo / "backend" / "requirements.txt").write_text("fastapi>=0.1\npytest>=8\n")
        (self.repo / ".env").write_text("SECRET=abc\n")
        (self.repo / "backend" / "app" / "a.py").write_text("from app.b import fb\n\ndef fa():\n    return fb()\n")
        (self.repo / "backend" / "app" / "b.py").write_text("from app.a import fa\n\ndef fb():\n    return fa\n")
        (self.repo / "backend" / "app" / "main.py").write_text(
            "import os\nfrom app.a import fa\nKEY = os.getenv('SVC_KEY')\n"
            "def run(cur, name):\n    cur.execute(f\"SELECT * FROM t WHERE n = '{name}'\")\n"
            "    q = f\"SELECT * FROM t WHERE n = '{name}'\"  # repomind:ignore\n"
        )
        (self.repo / "backend" / "tests" / "test_a.py").write_text("from app.a import fa\n\ndef test_fa():\n    assert fa\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _import(self):
        r = self.client.post("/api/repos/import", json={"source": str(self.repo)})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_insights_shape_and_findings(self):
        data = self._import()
        ins = data["insights"]
        self.assertEqual({c["key"] for c in ins["health"]["categories"]}, {"security", "maintainability", "testing", "architecture", "documentation", "devops"})
        self.assertTrue(0 <= ins["health"]["score"] <= 100)
        self.assertEqual(len(ins["architecture"]["cycles"]), 1)

        rules = [(i["rule"], i["file"]) for i in data["issues"]]
        self.assertIn(("committed-env", ".env"), rules)
        # the inline-suppressed second SQL line must not be reported, the first must
        sql_lines = [i["line"] for i in data["issues"] if i["rule"] == "sql-injection"]
        self.assertEqual(sql_lines, [5])

        ids = [a["id"] for a in ins["action_plan"]]
        self.assertTrue(any(i.startswith("sec-") for i in ids))
        self.assertIn("cycle-0", ids)
        ci = next(a for a in ins["action_plan"] if a["id"] == "devops-ci")
        self.assertIn("working-directory: backend", ci["snippet"]["code"])
        self.assertIn("pytest", ci["snippet"]["code"])
        env = next(a for a in ins["action_plan"] if a["id"] == "devops-env")
        self.assertIn("SVC_KEY=", env["snippet"]["code"])
        # priorities must be sorted P0 first and every action carries a numeric gain
        prios = [a["priority"] for a in ins["action_plan"]]
        self.assertEqual(prios, sorted(prios))
        self.assertTrue(all(isinstance(a["gain"], float) for a in ins["action_plan"]))
        self.assertGreaterEqual(ins["projection"]["after_all"], ins["projection"]["current"])

    def test_rescan_reports_resolved_findings_and_history(self):
        first = self._import()
        self.assertIsNone(first["changes"])
        (self.repo / ".env").unlink()
        second = self._import()
        self.assertGreaterEqual(second["changes"]["resolved"], 1)
        self.assertGreaterEqual(second["changes"]["quality_delta"], 0)
        hist = self.client.get(f"/api/repos/{second['id']}/history").json()["history"]
        self.assertEqual(len(hist), 2)

    def test_report_endpoint_and_chat_intents(self):
        data = self._import()
        rep = self.client.get(f"/api/repos/{data['id']}/report")
        self.assertEqual(rep.status_code, 200)
        self.assertIn("## Action plan", rep.text)
        self.assertIn("attachment", rep.headers["content-disposition"])

        chat = self.client.post(f"/api/repos/{data['id']}/chat", json={"question": "What should I fix first?"}).json()
        self.assertIn("Do these first", chat["assistant_message"]["text"])
        cyc = self.client.post(f"/api/repos/{data['id']}/chat", json={"question": "Are there circular dependencies?"}).json()
        self.assertIn("app/a.py", cyc["assistant_message"]["text"])

    def test_history_listing_exposes_health(self):
        data = self._import()
        repos = self.client.get("/api/repos").json()["repositories"]
        self.assertEqual(repos[0]["health_score"], data["insights"]["health"]["score"])

    def test_gemini_failure_never_leaks_api_key(self):
        data = self._import()
        secret = "AIzaSyTOPSECRETKEY1234567890abcdefghij"

        def boom(*a, **k):
            raise RuntimeError(f"401 for url https://x/y?key={secret}")

        with mock.patch("app.services.chat_engine._query_gemini_rag", side_effect=boom):
            r = self.client.post(f"/api/repos/{data['id']}/chat", json={"question": "explain a.py", "gemini_api_key": secret}).json()
        self.assertNotIn(secret, r["assistant_message"]["text"])
        stored = self.client.get(f"/api/repos/{data['id']}/chat").json()["messages"]
        self.assertFalse(any(secret in m["text"] for m in stored))

    def test_local_paths_can_be_disabled(self):
        with mock.patch("app.services.ingestion.settings.allow_local_paths", False):
            r = self.client.post("/api/repos/import", json={"source": str(self.repo)})
        self.assertEqual(r.status_code, 400)
        self.assertIn("disabled", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
