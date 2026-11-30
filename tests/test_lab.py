import json
import tempfile
import unittest
from pathlib import Path

from core.lab import (
    Attempt, HumanReview, Mode, Role, confirm_skill, create_pack, eligible_receipts,
    export_task, export_review_packet, load_pack, next_task, pack_path, review_attempt, save_pack, submit_attempt,
)
from core.matcher import match_vacancy
from core.models import (
    KnowledgeBase, RequirementImportance, SkillLevel, SkillMatchStatus, Vacancy, VacancyRequirement,
)
from core.config import Settings


def vacancy(*skills):
    return Vacancy(title="Demo", requirements=[VacancyRequirement(skill=s) for s in skills])


def make_pack(*skills, role=Role.ML_ENGINEER):
    return create_pack(match_vacancy(vacancy(*skills), KnowledgeBase(), Settings(_env_file=None)), role)


def attempt(task, mode=Mode.SOLO, answer=None):
    return Attempt(pack_id=task.pack_id, task_id=task.task_id, task_fingerprint=task.fingerprint(),
        mode=mode, ai_used=mode == Mode.AI_ENGINEERING, ai_disclosure="declared",
        answer=answer or f"Unique synthetic work {task.task_id}", elapsed_minutes=10, self_confidence=50)


def review(task, submitted, passed=True, independent=True, defense=True):
    return HumanReview(pack_id=task.pack_id, task_id=task.task_id, attempt_fingerprint=submitted.fingerprint(), reviewer="Human reviewer",
        review_reference=f"review:{task.task_id}", criteria={c.id:passed for c in task.criteria},
        feedback="Reviewed artifact and explained results", independence_confirmed=independent, defense_passed=defense)


def complete(pack, mode=Mode.SOLO, passed=True, answer=None, independent=True, defense=True):
    task = next_task(pack)
    submitted = attempt(task, mode, answer)
    submit_attempt(pack, submitted)
    return review_attempt(pack, review(task, submitted, passed, independent, defense))


class LabTests(unittest.TestCase):
    def test_priority_and_roles(self):
        v = Vacancy(requirements=[
            VacancyRequirement(skill="Docker", importance=RequirementImportance.NICE_TO_HAVE),
            VacancyRequirement(skill="Python"),
        ])
        for role in Role:
            p = create_pack(match_vacancy(v, KnowledgeBase(), Settings(_env_file=None)), role)
            t = next_task(p)
            self.assertEqual(t.skill, "Python")
            self.assertEqual(t.role, role)
            self.assertEqual(t.stage, 0)
            self.assertIs(next_task(p), t)
            self.assertIn("Aggregate", t.prompt)

    def test_e2e_no_promotion_until_confirm(self):
        p, kb = make_pack("Python"), KnowledgeBase()
        r0 = complete(p)
        self.assertTrue(r0.eligible_independent)
        self.assertFalse(eligible_receipts(p, "Python", SkillLevel.BEGINNER))
        self.assertEqual(match_vacancy(vacancy("Python"), kb).coverage_percent, 0)
        r1 = complete(p)
        self.assertEqual(r1.task.stage, 1)
        self.assertTrue(r1.eligible_independent)
        self.assertEqual(len(eligible_receipts(p, "Python", SkillLevel.BEGINNER)), 2)
        self.assertEqual(match_vacancy(vacancy("Python"), kb).coverage_percent, 0)
        confirm_skill(p, kb, "Python", SkillLevel.BEGINNER, "Reviewer", "reference")
        self.assertEqual(match_vacancy(vacancy("Python"), kb).coverage_percent, 100)
        self.assertTrue(p.gaps[0].done)
        self.assertIsNone(next_task(p))

    def test_ai_docs_defense_and_unverified_independence(self):
        for mode in (Mode.AI_ENGINEERING, Mode.DOCUMENTATION, Mode.DEFENSE):
            p = make_pack("Python")
            self.assertFalse(complete(p, mode).eligible_independent)
            self.assertFalse(complete(p, mode).eligible_independent)
            with self.assertRaises(ValueError):
                confirm_skill(p, KnowledgeBase(), "Python", SkillLevel.BEGINNER, "R", "Ref")
        p = make_pack("Python")
        self.assertFalse(complete(p, independent=False).eligible_independent)
        self.assertFalse(complete(p, defense=False).eligible_independent)

    def test_retry_not_new_evidence(self):
        p = make_pack("Python")
        self.assertFalse(complete(p, passed=False).passed)
        t = next_task(p)
        self.assertEqual(t.stage, 0)
        self.assertTrue(t.repeated)
        submit_attempt(p, attempt(t))
        self.assertFalse(review_attempt(p, review(t, p.pending_attempt)).eligible_independent)
        self.assertEqual(next_task(p).stage, 1)

    def test_two_failures_stop_s0(self):
        p = make_pack("Python")
        complete(p, passed=False)
        complete(p, passed=False)
        self.assertTrue(p.gaps[0].exhausted)
        self.assertIsNone(next_task(p))

    def test_reused_answer_disqualified(self):
        p = make_pack("Python")
        self.assertTrue(complete(p, answer="same answer").eligible_independent)
        self.assertFalse(complete(p, answer="same answer").eligible_independent)

    def test_unknown_and_broad_alias_manual_only(self):
        for skill in ("VendorTool", "RAG", "PySpark"):
            p = make_pack(skill)
            r = complete(p)
            self.assertTrue(r.task.manual_only)
            self.assertFalse(r.eligible_independent)

    def test_binding_and_review_gate(self):
        p = make_pack("Python")
        t = next_task(p)
        a = attempt(t)
        a.task_fingerprint = "wrong"
        with self.assertRaises(ValueError):
            submit_attempt(p, a)
        submit_attempt(p, attempt(t))
        with self.assertRaises(ValueError):
            next_task(p)
        with self.assertRaises(ValueError):
            submit_attempt(p, attempt(t))
        bad = review(t, p.pending_attempt)
        bad.criteria.pop("functional")
        with self.assertRaises(ValueError):
            review_attempt(p, bad)
        valid = review(t, p.pending_attempt)
        forged = valid.model_copy(update={"attempt_fingerprint": "different"})
        with self.assertRaises(ValueError):
            review_attempt(p, forged)
        review_attempt(p, valid)
        with self.assertRaises(ValueError):
            review_attempt(p, valid)

    def test_commercial_requirements_remain(self):
        v = Vacancy(requirements=[VacancyRequirement(skill="Python", min_years=2, commercial_required=True)])
        kb = KnowledgeBase()
        p = create_pack(match_vacancy(v, kb), Role.DATA_SCIENTIST)
        self.assertTrue(p.gaps[0].work_evidence_needed)
        complete(p)
        complete(p)
        confirm_skill(p, kb, "Python", SkillLevel.BEGINNER, "R", "Ref")
        self.assertEqual(match_vacancy(v, kb).matches[0].status, SkillMatchStatus.PARTIAL)

    def test_persistence_export_version_and_private_boundary(self):
        p = make_pack("SQL")
        t = next_task(p)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            save_pack(p, root)
            loaded = load_pack(root, p.id)
            self.assertEqual(loaded.active_task.fingerprint(), t.fingerprint())
            out = root / "task.json"
            export_task(t, out)
            envelope = json.loads(out.read_text())
            self.assertEqual(envelope["kind"], "task_envelope")
            self.assertNotIn("solution", envelope["task"])
            self.assertNotIn("kb", envelope)
            self.assertEqual(envelope["task_fingerprint"], t.fingerprint())
            with self.assertRaises(ValueError):
                pack_path(root, "../etc")
            with self.assertRaises(ValueError):
                Attempt.model_validate({**attempt(t).model_dump(), "schema_version": "v0"})

    def test_review_packet_and_idempotent_confirmation(self):
        p, kb = make_pack("Python"), KnowledgeBase()
        t = next_task(p)
        a = attempt(t)
        submit_attempt(p, a)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "review.json"
            export_review_packet(p, out)
            data = json.loads(out.read_text())
            self.assertEqual(data["kind"], "review_packet")
            self.assertEqual(data["attempt_fingerprint"], a.fingerprint())
            self.assertEqual(data["task_fingerprint"], t.fingerprint())
        review_attempt(p, review(t, a))
        complete(p)
        confirm_skill(p, kb, "Python", SkillLevel.BEGINNER, "R", "Ref")
        restored_kb = KnowledgeBase()
        confirm_skill(p, restored_kb, "Python", SkillLevel.BEGINNER, "R", "Ref")
        self.assertEqual(len(p.confirmations), 1)
        self.assertEqual(match_vacancy(vacancy("Python"), restored_kb).coverage_percent, 100)

    def test_unjustified_level_rejected(self):
        p = make_pack("Python")
        complete(p)
        complete(p)
        with self.assertRaises(ValueError):
            confirm_skill(p, KnowledgeBase(), "Python", SkillLevel.EXPERT, "R", "Ref")

    def test_no_fake_experience_or_automatic_resume_claim(self):
        p = make_pack("Python")
        complete(p)
        complete(p)
        kb = KnowledgeBase()
        self.assertEqual(len(kb.skills), 0)
        confirm_skill(p, kb, "Python", SkillLevel.BEGINNER, "R", "Ref")
        self.assertEqual(len(kb.experience), 0)
        self.assertEqual(len(kb.projects), 0)
        self.assertFalse(kb.skills[0].confirmed)
        self.assertEqual(len(kb.skills[0].evidence), 1)


if __name__ == "__main__":
    unittest.main()
