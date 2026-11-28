import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.database import Database
import app.main as main_module


class RepoMindFullStackTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="repomind_test_"))
        main_module.db = Database(str(self.tmp_dir / "test.db"))
        self.client = TestClient(main_module.app)

        # Create Fixture Repo A (4 levels deep, with intentional security/reliability issues)
        self.repo_a = self.tmp_dir / "my-api"
        (self.repo_a / "app" / "api" / "v1").mkdir(parents=True)
        (self.repo_a / "app" / "services").mkdir(parents=True)
        (self.repo_a / "node_modules" / "ignored_pkg").mkdir(parents=True)
        (self.repo_a / "node_modules" / "ignored_pkg" / "junk.js").write_text("console.log('ignored');")
        (self.repo_a / "README.md").write_text("# My API\n\nSimple service.\n")
        (self.repo_a / "requirements.txt").write_text("fastapi==0.115.0\nuvicorn==0.30.6\n")
        (self.repo_a / "app" / "main.py").write_text(
            "from fastapi import FastAPI\n"
            "from app.api.v1.users import router\n"
            "app = FastAPI()\n"
            "@app.get('/health')\n"
            "def health():\n"
            "    return {'ok': True}\n"
        )
        (self.repo_a / "app" / "api" / "v1" / "users.py").write_text(
            "from app.services.db import find_user\n"
            "router = object()\n"
            "def get_user_handler(name, cache=[]):\n"
            "    try:\n"
            "        return find_user(name)\n"
            "    except:\n"
            "        return None\n"
        )
        (self.repo_a / "app" / "services" / "db.py").write_text(
            "def find_user(name: str):\n"
            "    # TODO: parameterize query\n"
            "    q = f\"SELECT * FROM users WHERE name = '{name}'\"\n"
            "    return q\n"
        )

        # Create Fixture Repo B (benchmark repo with tests, Dockerfile, rich README, clean code)
        self.repo_b = self.tmp_dir / "benchmark-api"
        (self.repo_b / "app" / "core").mkdir(parents=True)
        (self.repo_b / "tests").mkdir(parents=True)
        (self.repo_b / ".github" / "workflows").mkdir(parents=True)
        (self.repo_b / "README.md").write_text(
            "# Benchmark API\n\nProduction-ready FastAPI service with full test coverage and Docker support.\n\n"
            + ("Architecture details and operational guide. " * 20)
            + "\n```bash\npip install -r requirements.txt\nuvicorn app.main:app\n```\n"
        )
        (self.repo_b / "requirements.txt").write_text("fastapi==0.115.0\npytest==8.3.0\n")
        (self.repo_b / "Dockerfile").write_text("FROM python:3.12-slim\nCOPY . /app\n")
        (self.repo_b / ".env.example").write_text("DATABASE_URL=sqlite:///./app.db\n")
        (self.repo_b / ".github" / "workflows" / "ci.yml").write_text("name: CI\non: [push]\n")
        (self.repo_b / "app" / "core" / "config.py").write_text("import os\nDB = os.getenv('DATABASE_URL', 'sqlite:///app.db')\n")
        (self.repo_b / "app" / "main.py").write_text(
            "from fastapi import FastAPI\nfrom app.core.config import DB\napp = FastAPI()\n"
            "@app.get('/health')\ndef health():\n    return {'db': DB}\n"
        )
        (self.repo_b / "tests" / "test_health.py").write_text("def test_ok():\n    assert True\n")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_end_to_end_import_evaluate_chat_and_compare(self):
        # 1. Health check
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")

        # 2. Import Repo A (verify 4-level depth traversal, node_modules exclusion, AST & issue scanning)
        r_a = self.client.post("/api/repos/import", json={"source": str(self.repo_a)})
        self.assertEqual(r_a.status_code, 200, r_a.text)
        data_a = r_a.json()
        self.assertGreaterEqual(data_a["max_depth"], 4)
        self.assertGreaterEqual(data_a["excluded_count"], 1)
        indexed_paths = {f["path"] for f in data_a["files_meta"]}
        self.assertIn("app/api/v1/users.py", indexed_paths)
        self.assertNotIn("node_modules/ignored_pkg/junk.js", indexed_paths)

        # Verify SQL injection, bare except, and mutable default AST findings
        issue_titles = [i["title"] for i in data_a["issues"]]
        self.assertTrue(any("SQL" in t for t in issue_titles))
        self.assertTrue(any("Mutable Default" in t for t in issue_titles))
        self.assertTrue(any("Bare except" in t for t in issue_titles))

        # 3. Import Repo B & run Head-to-Head Repo Judge
        r_b = self.client.post("/api/repos/import", json={"source": str(self.repo_b)})
        self.assertEqual(r_b.status_code, 200, r_b.text)
        data_b = r_b.json()
        self.assertGreater(data_b["resume_audit"]["overall_score"], data_a["resume_audit"]["overall_score"])

        r_cmp = self.client.post("/api/compare", json={"repo_a_id": data_a["id"], "repo_b_id": data_b["id"]})
        self.assertEqual(r_cmp.status_code, 200, r_cmp.text)
        cmp_data = r_cmp.json()
        self.assertEqual(cmp_data["winner"], data_b["full_name"])
        self.assertTrue(len(cmp_data["feature_gap_matrix"]) >= 5)

        # 4. Grounded Chat + Anti-Hallucination check
        r_chat1 = self.client.post(f"/api/repos/{data_a['id']}/chat", json={"question": "What security issues exist in db.py?"})
        self.assertEqual(r_chat1.status_code, 200)
        self.assertIn("db.py", r_chat1.json()["assistant_message"]["text"])

        r_chat2 = self.client.post(f"/api/repos/{data_a['id']}/chat", json={"question": "Where is the Kubernetes Helm chart for Kafka?"})
        self.assertEqual(r_chat2.status_code, 200)
        self.assertEqual(r_chat2.json()["assistant_message"]["provenance"], "Not Found in Indexed Files")

        # 5. File content & explainer endpoints
        r_file = self.client.get(f"/api/repos/{data_a['id']}/files/content", params={"path": "app/api/v1/users.py"})
        self.assertEqual(r_file.status_code, 200)
        self.assertIn("get_user_handler", r_file.json()["content"])

        r_exp = self.client.post(f"/api/repos/{data_a['id']}/explain-file", json={"file_path": "app/api/v1/users.py"})
        self.assertEqual(r_exp.status_code, 200)
        self.assertIn("app/services/db.py", r_exp.json()["imports_internal"])


if __name__ == "__main__":
    unittest.main()
