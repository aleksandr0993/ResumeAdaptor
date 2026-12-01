import unittest

from core.config import Settings
from core.gap_plan import generate_gap_plan
from core.ingest.github import _infer_skills_from_text
from core.ingest.qa import _extract_skills_from_answer
from core.knowledge_base import merge_skills
from core.matcher import match_vacancy
from core.models import (
    AssessmentMode, EvidenceSource, KnowledgeBase, MatchResult, Project,
    RequirementImportance, Skill, SkillEvidence, SkillLevel, SkillMatch,
    SkillMatchStatus, Vacancy, VacancyRequirement, WorkExperience,
)
from core.tailor import tailor_resume
from core.cover_letter import generate_cover_letter


def requirement(name, **kwargs):
    return VacancyRequirement(skill=name, **kwargs)


def assessed(name, level=SkillLevel.INTERMEDIATE, mode=AssessmentMode.INDEPENDENT):
    return Skill(name=name, evidence=[SkillEvidence(
        source=EvidenceSource.ASSESSMENT, verified_level=level,
        assessment_mode=mode, reference="review-1", description="Human-reviewed practical task",
    )])


class MatchingTests(unittest.TestCase):
    def match(self, requirements, skills=(), **kwargs):
        return match_vacancy(
            Vacancy(title="ML Engineer", requirements=requirements),
            KnowledgeBase(skills=list(skills), **kwargs),
            Settings(_env_file=None),
        )

    def test_empty_kb_cannot_reach_target(self):
        result = self.match([requirement("Python"), requirement("SQL"), requirement("Docker")])
        self.assertEqual(result.coverage_percent, 0)
        self.assertEqual(result.evidence_presence_percent, 0)
        self.assertFalse(result.target_reached)
        self.assertFalse(any(m.will_add for m in result.matches))
        self.assertEqual(len(result.skills_to_develop), 3)
        self.assertEqual(len(generate_gap_plan(result).items), 3)

    def test_planned_additions_never_count(self):
        match = MatchResult(vacancy=Vacancy(), matches=[
            SkillMatch(requirement=requirement("Python"), will_add=True, matched=True)
        ])
        match.compute_coverage()
        self.assertEqual(match.coverage_percent, 0)
        self.assertEqual(match.skills_to_add, [])

    def test_legacy_and_resume_are_not_verified(self):
        github = Skill(name="Python", confirmed=True, level=SkillLevel.EXPERT, evidence=[
            SkillEvidence(source=EvidenceSource.GITHUB, description="Used in project fake")
        ])
        declared = Skill(name="SQL", confirmed=True, evidence=[
            SkillEvidence(source=EvidenceSource.HH_RESUME, description="Listed on hh.ru resume")
        ])
        result = self.match([requirement("Python"), requirement("SQL")], [github, declared])
        self.assertEqual([m.status for m in result.matches], [SkillMatchStatus.MENTIONED, SkillMatchStatus.DECLARED])
        self.assertEqual(result.coverage_percent, 0)
        self.assertEqual(result.evidence_presence_percent, 100)

    def test_no_fuzzy_or_substring_matches(self):
        result = self.match([requirement("Java"), requirement("SQL"), requirement("R")],
            [assessed("JavaScript"), assessed("PostgreSQL")],
            experience=[WorkExperience(id="1", company="C", position="P", description="Spark and JavaScript")])
        self.assertEqual([m.status for m in result.matches], [SkillMatchStatus.UNKNOWN] * 3)
        self.assertNotIn("R", _infer_skills_from_text("Spark repository"))
        self.assertNotIn("SQL", _infer_skills_from_text("PostgreSQL"))
        self.assertNotIn("SQL", _extract_skills_from_answer("PostgreSQL"))

    def test_negation_not_verification(self):
        result = self.match([requirement("Airflow")],
            experience=[WorkExperience(id="1", company="C", position="P", description="No Airflow experience")])
        self.assertEqual(result.matches[0].status, SkillMatchStatus.MENTIONED)
        self.assertEqual(result.coverage_percent, 0)

    def test_alias_and_weighted_coverage(self):
        result = self.match([
            requirement("Postgres"), requirement("PostgreSQL", importance=RequirementImportance.NICE_TO_HAVE),
            requirement("Docker", importance=RequirementImportance.NICE_TO_HAVE),
        ], [assessed("PostgreSQL")])
        self.assertEqual(len(result.matches), 2)
        self.assertAlmostEqual(result.coverage_percent, 200 / 3)
        self.assertEqual(result.must_have_coverage, 1)

    def test_ai_assisted_and_insufficient_level_are_partial(self):
        result = self.match([
            requirement("Python", required_level=SkillLevel.ADVANCED),
            requirement("Docker"),
        ], [assessed("Python"), assessed("Docker", mode=AssessmentMode.AI_ASSISTED)])
        self.assertEqual([m.status for m in result.matches], [SkillMatchStatus.PARTIAL] * 2)
        self.assertEqual(result.coverage_percent, 0)

    def test_required_work_experience_is_separate(self):
        python = assessed("Python")
        req = requirement("Python", min_years=3, commercial_required=True)
        self.assertEqual(self.match([req], [python]).coverage_percent, 0)
        python.evidence.append(SkillEvidence(
            source=EvidenceSource.WORK_VERIFICATION, verified_years=4, commercial=False,
            reference="work-1", description="Non-commercial practice",
        ))
        python.evidence.append(SkillEvidence(
            source=EvidenceSource.WORK_VERIFICATION, verified_years=1, commercial=True,
            reference="work-2", description="Commercial work",
        ))
        self.assertEqual(self.match([req], [python]).coverage_percent, 0)
        python.evidence.append(SkillEvidence(
            source=EvidenceSource.WORK_VERIFICATION, verified_years=3, commercial=True,
            reference="work-3", description="Reviewed records",
        ))
        self.assertEqual(self.match([req], [python]).coverage_percent, 100)

    def test_conflicting_assessments_and_merges_do_not_upgrade(self):
        kb = KnowledgeBase(skills=[assessed("Python", SkillLevel.BEGINNER)])
        merge_skills(kb, [assessed("Python", SkillLevel.ADVANCED)])
        merge_skills(kb, [Skill(name="Python", level=SkillLevel.EXPERT, confirmed=True)])
        self.assertEqual(self.match([requirement("Python", required_level=SkillLevel.INTERMEDIATE)], kb.skills).coverage_percent, 0)
        self.assertFalse(kb.skills[0].confirmed)

    def test_verified_score_does_not_hide_unverified_must_have(self):
        reqs = [requirement("A"), requirement("B")]
        reqs += [requirement(f"N{i}", importance=RequirementImportance.NICE_TO_HAVE) for i in range(10)]
        result = self.match(reqs, [assessed("A")] + [assessed(f"N{i}") for i in range(10)])
        self.assertGreater(result.coverage_percent, 80)
        self.assertFalse(result.target_reached)

    def test_resume_and_letter_do_not_invent_missing_skills(self):
        kb = KnowledgeBase(
            skills=[assessed("Python"), Skill(name="Kubernetes", confirmed=True, evidence=[
                SkillEvidence(source=EvidenceSource.GITHUB, description="README mention")
            ])],
            experience=[WorkExperience(id="1", company="C", position="P", achievements=["Original fact"])],
            projects=[Project(id="p", name="Repo")],
        )
        result = match_vacancy(Vacancy(title="ML Engineer", requirements=[
            requirement("Python"), requirement("Kubernetes"), requirement("AWS")
        ]), kb, Settings(_env_file=None))
        resume = tailor_resume(kb, result)
        letter = generate_cover_letter(kb, result, resume)
        self.assertEqual(resume.skills, ["Python"])
        self.assertEqual(resume.experience[0].achievements, ["Original fact"])
        self.assertNotIn("Kubernetes", letter.text)
        self.assertNotIn("AWS", letter.text)

    def test_assessment_without_reference_not_verified(self):
        skill = assessed("Python")
        skill.evidence[0].reference = None
        self.assertEqual(self.match([requirement("Python")], [skill]).coverage_percent, 0)

    def test_legacy_application_version_and_empty_requirements(self):
        self.assertEqual(MatchResult(vacancy=Vacancy()).coverage_version, 1)
        result = self.match([])
        self.assertEqual(result.coverage_percent, 0)
        self.assertFalse(result.target_reached)


if __name__ == "__main__":
    unittest.main()
