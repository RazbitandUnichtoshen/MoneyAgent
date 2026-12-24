import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from moneyagent.doctor import run_checks


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / "agent.sqlite3"
        with sqlite3.connect(self.db):
            pass
        self.config = SimpleNamespace(
            db_path=self.db, ollama_url="http://127.0.0.1:11434",
            timeout=30, model="qwen2.5:7b",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_reports_available_model(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps({"models": [{"name": "qwen2.5:7b"}]}).encode()
        with patch("moneyagent.doctor.urlopen", return_value=Response()):
            checks = run_checks(self.config, self.root)
        results = {name: passed for name, passed, detail in checks}
        self.assertTrue(results["SQLite"])
        self.assertTrue(results["Ollama"])
        self.assertTrue(results["Модель"])

    def test_reports_missing_model(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"models":[]}'
        with patch("moneyagent.doctor.urlopen", return_value=Response()):
            checks = run_checks(self.config, self.root)
        model_check = next(item for item in checks if item[0] == "Модель")
        self.assertFalse(model_check[1])


if __name__ == "__main__":
    unittest.main()
