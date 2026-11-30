import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from cli import app
from core.config import Settings
from core.knowledge_base import load_knowledge_base
from core.models import EvidenceSource


class LabCLITests(unittest.TestCase):
    def test_offline_roundtrip_from_vacancy_to_skill_evidence(self):
        runner = CliRunner()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            vacancy = root / "vacancy.json"
            vacancy.write_text(json.dumps({"title": "Synthetic", "requirements": [
                {"skill": "Python", "required_level": "beginner"}
            ]}))
            settings = Settings(_env_file=None, data_dir=data)
            with patch("core.lab_cli.get_settings", return_value=settings):
                def run(*args):
                    result = runner.invoke(app, ["lab", *args])
                    self.assertEqual(result.exit_code, 0, f"{args}: {result.output} {result.exception!r}")
                    return result.output

                output = run("start", str(vacancy), "--role", "ml_engineer")
                pack_id = re.search(r"Pack ID: ([a-f0-9]{32})", output).group(1)
                for stage in range(2):
                    task_path, attempt_path, packet_path, review_path = [
                        root / f"{n}-{stage}.json" for n in ("task", "attempt", "packet", "review")
                    ]
                    run("next", pack_id, "--output", str(task_path))
                    env = json.loads(task_path.read_text())
                    t = env["task"]
                    self.assertEqual(t["stage"], stage)
                    attempt_path.write_text(json.dumps({
                        "schema_version": env["schema_version"], "kind": "attempt",
                        "pack_id": pack_id, "task_id": t["task_id"],
                        "task_fingerprint": env["task_fingerprint"],
                        "mode": "solo", "ai_used": False, "ai_disclosure": "No assistance",
                        "answer": f"Synthetic fixture answer {stage}", "elapsed_minutes": 10,
                        "self_confidence": 70,
                    }))
                    run("submit", pack_id, str(attempt_path), "--review-output", str(packet_path))
                    packet = json.loads(packet_path.read_text())
                    review_path.write_text(json.dumps({
                        "schema_version": env["schema_version"], "kind": "human_review",
                        "pack_id": pack_id, "task_id": t["task_id"],
                        "attempt_fingerprint": packet["attempt_fingerprint"],
                        "reviewer": "Test fixture", "review_reference": f"fixture-{stage}",
                        "criteria": {c["id"]: True for c in t["criteria"]},
                        "feedback": "Synthetic fixture only", "independence_confirmed": True,
                        "defense_passed": True,
                    }))
                    run("review", pack_id, str(review_path))
                    self.assertFalse(settings.knowledge_base_path.exists())
                self.assertIn("beginner", run("status", pack_id))
                run("confirm", pack_id, "Python", "beginner", "--reviewer", "Test fixture", "--reference", "fixture-adjudication")
                kb = load_knowledge_base(settings.knowledge_base_path)
                self.assertEqual(kb.skills[0].evidence[0].source, EvidenceSource.ASSESSMENT)
                self.assertEqual(kb.skills[0].evidence[0].verified_level.value, "beginner")
                schema = root / "schema.json"
                run("schema", "--output", str(schema))
                self.assertEqual(json.loads(schema.read_text())["schema_version"], "vel.skill-atlas.v1")


if __name__ == "__main__":
    unittest.main()
