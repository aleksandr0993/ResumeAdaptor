"""Real offline browser -> CLI -> browser -> CLI regression tests.

All vacancy/answer/reviewer data is synthetic. The actual bridge and CLI run
without API credentials or writes to the user's knowledge base.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from core.knowledge_base import load_knowledge_base
from core.matcher import match_vacancy
from core.models import EvidenceSource, Vacancy


ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "lab" / "skill-atlas-bridge.html"
BROWSER = os.environ.get("E2E_BROWSER", "chromium")


class BrowserBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        options = {"headless": True}
        if os.environ.get("E2E_EXECUTABLE_PATH"):
            options["executable_path"] = os.environ["E2E_EXECUTABLE_PATH"]
        cls.browser = getattr(cls.pw, BROWSER).launch(**options)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.kb_path = self.data / "knowledge_base.yaml"
        self.context = self.browser.new_context(
            accept_downloads=True, viewport={"width": 1000, "height": 800}
        )
        self.addCleanup(self.context.close)
        self.errors = []
        self.network = []
        self.downloads = []
        self.context.on("request", self.record_request)
        self.context.route("http://**/*", lambda route: route.abort())
        self.context.route("https://**/*", lambda route: route.abort())
        self.context.tracing.start(screenshots=True, snapshots=True, sources=True)
        self.addCleanup(self.save_trace)
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("download", lambda download: self.downloads.append(download.suggested_filename))
        self.page.set_default_timeout(10000)
        self.page.goto(BRIDGE.as_uri())
        expect(self.page.locator("#taskSection")).to_be_hidden()
        expect(self.page.locator("#attemptSection")).to_be_hidden()
        expect(self.page.locator("#reviewSection")).to_be_hidden()

    def record_request(self, request):
        if request.url.startswith(("http://", "https://", "ws://", "wss://")):
            self.network.append(request.url)

    def save_trace(self):
        artifacts = os.environ.get("E2E_ARTIFACTS")
        if artifacts:
            dest = Path(artifacts) / BROWSER
            dest.mkdir(parents=True, exist_ok=True)
            self.context.tracing.stop(path=str(dest / (self._testMethodName + ".zip")))
        else:
            self.context.tracing.stop()

    def tearDown(self):
        self.assertEqual(self.errors, [], "Uncaught browser JavaScript errors")
        self.assertEqual(self.network, [], "Offline bridge attempted network access")

    def cli(self, *args, ok=True):
        env = dict(os.environ, DATA_DIR=str(self.data), OPENAI_API_KEY="",
                   HH_CLIENT_ID="", HH_CLIENT_SECRET="", GITHUB_TOKEN="")
        result = subprocess.run(
            [sys.executable, str(ROOT / "cli.py"), "lab", *map(str, args)],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=30,
        )
        output = result.stdout + result.stderr
        if ok:
            self.assertEqual(result.returncode, 0, f"{args}: {output}")
        else:
            self.assertNotEqual(result.returncode, 0, f"{args}: {output}")
        return output

    def json(self, path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def write_json(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def start_pack(self, role="ml_engineer", **requirement):
        req = {"skill": "Python", "required_level": "beginner", **requirement}
        # A harmless XSS-shaped string checks that imported text is not HTML.
        req["context"] = '<img src="https://invalid.example/test" onerror="window.__injected=true">'
        vacancy = {"title": "Synthetic E2E", "requirements": [req]}
        path = self.write_json("vacancy.json", vacancy)
        output = self.cli("start", path, "--role", role)
        match = re.search(r"Pack ID: ([a-f0-9]{32})", output)
        self.assertIsNotNone(match, output)
        return match.group(1), Vacancy.model_validate(vacancy)

    def pack(self, pack_id):
        return self.json(self.data / "lab" / (pack_id + ".json"))

    def issue(self, pack_id, label):
        path = self.root / f"task-{label}.json"
        self.cli("next", pack_id, "--output", path)
        return path, self.json(path)

    def open_task(self, path, envelope):
        self.page.locator("#taskFile").set_input_files(str(path))
        expect(self.page.locator("#message")).to_have_text("Задание загружено.")
        for section in ("taskSection", "attemptSection", "reviewSection"):
            expect(self.page.locator("#" + section)).to_be_visible()
        task = envelope["task"]
        expect(self.page.locator("#title")).to_have_text(task["title"])
        expect(self.page.locator("#context")).to_have_text(task["vacancy_context"])
        self.assertEqual(self.page.locator("#context img").count(), 0)
        self.assertFalse(self.page.evaluate("Boolean(window.__injected)"))
        expect(self.page.locator("#criteria li")).to_have_count(len(task["criteria"]))
        expect(self.page.locator("#constraints li")).to_have_count(len(task["constraints"]))
        expect(self.page.locator("#reviewForm")).to_be_hidden()

    def fill_attempt(self, answer, mode="solo", ai=False):
        self.page.locator("#mode").select_option(mode)
        self.page.locator("#ai").set_checked(ai)
        self.page.locator("#disclosure").fill("Synthetic: AI used" if ai else "Synthetic: no AI")
        self.page.locator("#answer").fill(answer)
        self.page.locator("#minutes").fill("12")
        self.page.locator("#confidence").fill("70")

    def download_json(self, form, name, filename):
        path = self.root / filename
        with self.page.expect_download() as info:
            self.page.locator(f"#{form} button[type=submit]").click()
        download = info.value
        self.assertEqual(download.suggested_filename, name)
        download.save_as(str(path))
        self.assertIsNone(download.failure())
        return path, self.json(path)

    def export_attempt(self, envelope, label, mode="solo", ai=False, answer=None):
        answer = answer if answer is not None else "Synthetic answer " + label
        self.fill_attempt(answer, mode, ai)
        path, attempt = self.download_json("attemptForm", "attempt.json", f"attempt-{label}.json")
        self.assertEqual(attempt["schema_version"], envelope["schema_version"])
        self.assertEqual(attempt["kind"], "attempt")
        self.assertEqual(attempt["pack_id"], envelope["task"]["pack_id"])
        self.assertEqual(attempt["task_id"], envelope["task"]["task_id"])
        self.assertEqual(attempt["task_fingerprint"], envelope["task_fingerprint"])
        self.assertEqual(attempt["mode"], mode)
        self.assertIs(attempt["ai_used"], ai)
        self.assertEqual(attempt["answer"], answer)
        self.assertEqual(attempt["elapsed_minutes"], 12)
        self.assertEqual(attempt["self_confidence"], 70)
        expect(self.page.locator("#message")).to_contain_text("Попытка экспортирована")
        return path, attempt

    def submit(self, pack_id, path, label):
        packet_path = self.root / f"packet-{label}.json"
        self.cli("submit", pack_id, path, "--review-output", packet_path)
        return packet_path, self.json(packet_path)

    def open_packet(self, path, packet):
        self.page.locator("#attemptFile").set_input_files(str(path))
        expect(self.page.locator("#message")).to_have_text("Попытка загружена для ручной проверки.")
        expect(self.page.locator("#reviewForm")).to_be_visible()
        expect(self.page.locator("#attemptInfo")).to_contain_text(packet["attempt"]["answer"])

    def fill_review(self, label):
        self.page.locator("#reviewer").fill("Synthetic reviewer fixture")
        self.page.locator("#ref").fill("fixture-" + label)
        self.page.locator("#feedback").fill("Synthetic decision for browser regression only")

    def export_review(self, packet, label, passed=True, independent=True):
        self.fill_review(label)
        choices = self.page.locator("#reviewCriteria select")
        expect(choices).to_have_count(len(packet["task"]["criteria"]))
        for criterion in packet["task"]["criteria"]:
            self.page.locator(f'[data-criterion="{criterion["id"]}"]').select_option(
                "pass" if passed else "fail"
            )
        if independent:
            expect(self.page.locator("#independent")).to_be_enabled()
            self.page.locator("#independent").check()
        else:
            expect(self.page.locator("#independent")).to_be_disabled()
            expect(self.page.locator("#independent")).not_to_be_checked()
        self.page.locator("#defense").check()
        path, review = self.download_json("reviewForm", "human_review.json", f"review-{label}.json")
        self.assertEqual(review["kind"], "human_review")
        self.assertEqual(review["pack_id"], packet["task"]["pack_id"])
        self.assertEqual(review["task_id"], packet["task"]["task_id"])
        self.assertEqual(review["attempt_fingerprint"], packet["attempt_fingerprint"])
        self.assertEqual(review["criteria"], {c["id"]: passed for c in packet["task"]["criteria"]})
        self.assertIs(review["independence_confirmed"], independent)
        self.assertIs(review["defense_passed"], True)
        expect(self.page.locator("#message")).to_contain_text("уровень ещё не подтверждён")
        return path, review

    def complete(self, pack_id, label, mode="solo", ai=False, passed=True):
        path, task = self.issue(pack_id, label)
        self.open_task(path, task)
        attempt_path, attempt = self.export_attempt(task, label, mode, ai)
        packet_path, packet = self.submit(pack_id, attempt_path, label)
        self.assertEqual(packet["attempt"]["answer"], attempt["answer"])
        self.open_packet(packet_path, packet)
        review_path, _ = self.export_review(packet, label, passed, mode == "solo")
        self.cli("review", pack_id, review_path)
        self.assertFalse(self.kb_path.exists(), "A review must not write skill evidence")
        return task, self.pack(pack_id)["receipts"][-1]

    def confirm(self, pack_id, ok=True):
        return self.cli("confirm", pack_id, "Python", "beginner", "--reviewer",
                        "Synthetic reviewer", "--reference", "fixture-adjudication", ok=ok)

    def test_solo_round_trip_and_explicit_confirmation(self):
        pack_id, vacancy = self.start_pack()
        t0, r0 = self.complete(pack_id, "s0")
        self.assertEqual(t0["task"]["stage"], 0)
        self.assertTrue(r0["eligible_independent"])
        self.confirm(pack_id, ok=False)
        self.assertFalse(self.kb_path.exists())

        path, task = self.issue(pack_id, "s1")
        self.assertEqual(task["task"]["stage"], 1)
        _, same = self.issue(pack_id, "s1-reexport")
        self.assertEqual(same, task)
        self.open_task(path, task)
        expect(self.page.locator("#answer")).to_have_value("")
        expect(self.page.locator("#attemptInfo")).to_have_text("")
        attempt_path, _ = self.export_attempt(task, "s1")
        packet_path, packet = self.submit(pack_id, attempt_path, "s1")
        self.cli("next", pack_id, "--output", self.root / "blocked.json", ok=False)
        self.cli("submit", pack_id, attempt_path, "--review-output",
                 self.root / "duplicate.json", ok=False)
        self.assertFalse(self.kb_path.exists())
        self.open_packet(packet_path, packet)
        review_path, _ = self.export_review(packet, "s1")
        self.cli("review", pack_id, review_path)
        self.cli("review", pack_id, review_path, ok=False)
        self.assertFalse(self.kb_path.exists())
        self.assertEqual(match_vacancy(vacancy, load_knowledge_base(self.kb_path)).coverage_percent, 0)
        self.confirm(pack_id)
        kb = load_knowledge_base(self.kb_path)
        self.assertEqual(match_vacancy(vacancy, kb).coverage_percent, 100)
        self.assertEqual(len(kb.skills), 1)
        self.assertEqual(len(kb.skills[0].evidence), 1)
        evidence = kb.skills[0].evidence[0]
        self.assertEqual(evidence.source, EvidenceSource.ASSESSMENT)
        self.assertEqual(evidence.verified_level.value, "beginner")
        self.assertFalse(evidence.commercial)
        self.assertIsNone(evidence.verified_years)
        self.assertEqual(kb.experience, [])
        self.assertEqual(kb.projects, [])
        self.assertEqual(len(self.pack(pack_id)["confirmations"]), 1)
        self.page.reload()
        for section in ("taskSection", "attemptSection", "reviewSection", "reviewForm"):
            expect(self.page.locator("#" + section)).to_be_hidden()
        for field in ("answer", "disclosure", "artifact", "minutes", "confidence",
                      "notes", "reviewer", "ref", "feedback", "taskFile", "attemptFile"):
            expect(self.page.locator("#" + field)).to_have_value("")
        expect(self.page.locator("#mode")).to_have_value("solo")
        for field in ("ai", "independent", "defense"):
            expect(self.page.locator("#" + field)).not_to_be_checked()
        expect(self.page.locator("#attemptInfo")).to_have_text("")
        expect(self.page.locator("#reviewCriteria select")).to_have_count(0)

    def test_mode_and_form_validation(self):
        pack_id, _ = self.start_pack(role="applied_ai_engineer")
        path, task = self.issue(pack_id, "validation")
        self.open_task(path, task)
        button = self.page.locator("#attemptForm button[type=submit]")
        self.fill_attempt("Synthetic validation", "solo", True)
        button.click()
        expect(self.page.locator("#message")).to_contain_text("С AI выбери режим")
        self.assertEqual(self.downloads, [])
        self.page.locator("#mode").select_option("ai_engineering")
        self.page.locator("#ai").uncheck()
        button.click()
        expect(self.page.locator("#message")).to_contain_text("Укажи использование AI")
        self.assertEqual(self.downloads, [])
        self.page.locator("#ai").check()
        self.page.locator("#answer").fill(" ")
        button.click()
        expect(self.page.locator("#message")).to_contain_text("Нужен ответ или ссылка")
        self.assertEqual(self.downloads, [])
        self.page.locator("#artifact").fill("synthetic-artifact-id")
        self.page.locator("#disclosure").fill(" ")
        button.click()
        expect(self.page.locator("#message")).to_contain_text("Явно укажи помощь")
        self.assertEqual(self.downloads, [])
        self.page.locator("#disclosure").fill("Synthetic AI disclosure")
        for field, invalid, valid in (("minutes", "0", "12"), ("minutes", "10081", "12"),
                                      ("confidence", "101", "70")):
            self.page.locator("#" + field).fill(invalid)
            self.assertFalse(self.page.locator("#attemptForm").evaluate("(form) => form.checkValidity()"))
            button.click()
            self.assertEqual(self.downloads, [])
            self.page.locator("#" + field).fill(valid)
        attempt_path, attempt = self.download_json("attemptForm", "attempt.json", "artifact-attempt.json")
        self.assertEqual(attempt["artifact_reference"], "synthetic-artifact-id")
        packet_path, packet = self.submit(pack_id, attempt_path, "validation")
        self.open_packet(packet_path, packet)
        expect(self.page.locator("#independent")).to_be_disabled()
        self.fill_review("validation")
        review_button = self.page.locator("#reviewForm button[type=submit]")
        self.assertFalse(self.page.locator("#reviewForm").evaluate("(form) => form.checkValidity()"))
        review_button.click()
        self.assertEqual(self.downloads, ["attempt.json"])
        review_path, _ = self.export_review(packet, "validation", independent=False)
        self.cli("review", pack_id, review_path)
        self.assertFalse(self.pack(pack_id)["receipts"][0]["eligible_independent"])
        self.confirm(pack_id, ok=False)
        self.assertFalse(self.kb_path.exists())

    def test_non_solo_modes_cannot_certify(self):
        for mode, ai, role in (("documentation", False, "data_scientist"),
                               ("ai_engineering", True, "ml_engineer"),
                               ("defense", False, "applied_ai_engineer")):
            with self.subTest(mode=mode):
                pack_id, _ = self.start_pack(role=role)
                for stage in range(2):
                    task, receipt = self.complete(pack_id, f"{mode}-{stage}", mode, ai)
                    self.assertEqual(task["task"]["stage"], stage)
                    self.assertTrue(receipt["passed"])
                    self.assertFalse(receipt["eligible_independent"])
                self.confirm(pack_id, ok=False)
                self.assertFalse(self.kb_path.exists())

    def test_invalid_uploads_and_stale_review_are_rejected(self):
        pack_id, _ = self.start_pack()
        path, task = self.issue(pack_id, "binding")
        invalid = self.root / "invalid.json"
        invalid.write_text("{", encoding="utf-8")
        self.page.locator("#taskFile").set_input_files(str(invalid))
        expect(self.page.locator("#taskSection")).to_be_hidden()
        wrong_version = self.write_json("wrong-version.json", {**task, "schema_version": "v0"})
        self.page.locator("#taskFile").set_input_files(str(wrong_version))
        expect(self.page.locator("#message")).to_contain_text("Несовместимый")
        expect(self.page.locator("#attemptSection")).to_be_hidden()
        self.open_task(path, task)
        attempt_path, attempt = self.export_attempt(task, "binding")
        bad_attempt = self.write_json("bad-attempt.json", {**attempt, "task_fingerprint": "wrong"})
        self.cli("submit", pack_id, bad_attempt, "--review-output", self.root / "bad.json", ok=False)
        self.assertIsNone(self.pack(pack_id)["pending_attempt"])
        packet_path, packet = self.submit(pack_id, attempt_path, "binding")
        self.open_packet(packet_path, packet)
        wrong_packet = self.write_json("wrong-packet.json", {
            **packet, "attempt": {**packet["attempt"], "task_id": "unrelated"}
        })
        self.page.locator("#attemptFile").set_input_files(str(wrong_packet))
        expect(self.page.locator("#message")).to_contain_text("не относится")
        expect(self.page.locator("#reviewForm")).to_be_hidden()
        expect(self.page.locator("#attemptInfo")).to_have_text("")
        self.assertEqual(self.downloads, ["attempt.json"])
        self.open_packet(packet_path, packet)
        review_path, review = self.export_review(packet, "binding")
        bad_review = self.write_json("bad-review.json", {**review, "attempt_fingerprint": "wrong"})
        self.cli("review", pack_id, bad_review, ok=False)
        self.assertEqual(self.pack(pack_id)["receipts"], [])
        self.cli("review", pack_id, review_path)
        next_path, next_task = self.issue(pack_id, "binding-next")
        self.open_task(next_path, next_task)
        self.page.locator("#attemptFile").set_input_files(str(packet_path))
        expect(self.page.locator("#message")).to_contain_text("не относится")
        expect(self.page.locator("#reviewForm")).to_be_hidden()
        expect(self.page.locator("#attemptInfo")).to_have_text("")
        self.assertFalse(self.kb_path.exists())

    def test_failed_reviews_retry_and_stop_at_s0(self):
        pack_id, _ = self.start_pack()
        first, receipt = self.complete(pack_id, "fail-first", passed=False)
        self.assertEqual(first["task"]["stage"], 0)
        self.assertFalse(receipt["passed"])
        self.assertFalse(receipt["eligible_independent"])
        second, receipt = self.complete(pack_id, "fail-second", passed=False)
        self.assertEqual(second["task"]["stage"], 0)
        self.assertTrue(second["task"]["repeated"])
        self.assertNotEqual(first["task"]["task_id"], second["task"]["task_id"])
        expect(self.page.locator("#notice")).to_contain_text("Повторная практика")
        self.assertFalse(receipt["passed"])
        self.assertTrue(self.pack(pack_id)["gaps"][0]["exhausted"])
        output = self.root / "exhausted.json"
        self.cli("next", pack_id, "--output", output)
        self.assertFalse(output.exists())
        self.confirm(pack_id, ok=False)
        self.assertFalse(self.kb_path.exists())

    def test_commercial_experience_remains_unverified(self):
        pack_id, vacancy = self.start_pack(commercial_required=True, min_years=2)
        for stage in range(2):
            self.complete(pack_id, f"commercial-{stage}")
        self.confirm(pack_id)
        kb = load_knowledge_base(self.kb_path)
        match = match_vacancy(vacancy, kb).matches[0]
        self.assertFalse(match.matched)
        self.assertEqual(match.status.value, "partial")
        self.assertTrue(self.pack(pack_id)["gaps"][0]["work_evidence_needed"])
        self.assertFalse(kb.skills[0].evidence[0].commercial)
        self.assertEqual(kb.experience, [])


if __name__ == "__main__":
    unittest.main()
