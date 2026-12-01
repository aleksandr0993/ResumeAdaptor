# Vacancy Engineering Lab / Skill Atlas bridge (v1)

## Ownership and boundary

ResumeAdaptor owns the current evidence-based vacancy match and knowledge base. Vacancy Engineering Lab turns unresolved requirements into practical tasks. Skill Atlas is the diagnostic UI/attempt registry concept; its existing hosted implementation is not modified here. Its native JSON schema/source is not available, so this repository implements a versioned portable JSON contract and an offline browser client. A native Site adapter must map that contract explicitly; do not claim that the hosted Site already imports it.

All session data is local under data/lab/ (ignored by Git). No remote upload, no job application, no private project content is required. The HTML client has no external dependencies or network requests. Exported JSON may contain vacancy excerpts, answers or artifact references: keep it private.

## Run

    python cli.py lab start examples/lab_vacancy.json --role ml_engineer
    python cli.py lab next PACK_ID --output task.json

Open lab/skill-atlas-bridge.html in a browser. Import task.json; choose Solo, Documentation, AI Engineering or Defense; complete the task without seeing a solution; export attempt.json.

    python cli.py lab submit PACK_ID attempt.json --review-output review_packet.json

A human reviewer examines the actual artifact, checks each criterion and conducts a defense. The bridge can generate review JSON after importing the task and the CLI-issued review_packet.json (includes the exact attempt fingerprint). It is an entry form, not a reviewer or a test runner. Save review.json, then:

    python cli.py lab review PACK_ID review.json
    python cli.py lab status PACK_ID

Pass advances S0–S5; failure repeats difficulty, then reduces it after two failures (S0 can stop). Repeated tasks are practice only. Only one task can be active; pending attempts must be reviewed before a new task. ResumeAdaptor does not execute submitted code.

When the status shows sufficient eligible evidence, a human adjudicator may record a level:

    python cli.py lab confirm PACK_ID Python beginner --reviewer REVIEWER --reference REVIEWED_ARTIFACT_ID
    python cli.py analyze examples/sample_vacancy.txt

Do not fabricate references or claim external verification. The local operator is the trust boundary. The reviewer must examine the work and attest independence/defense; a browser checkbox is not proof. A successful review alone never changes the skill KB. A separate confirm is required. If the vacancy requires commercial experience or years, record verified actual work evidence separately using record-work-evidence; a lab task cannot meet that constraint.

For a real vacancy use its hh.ru URL/text or the JSON cache produced by analyze. The CLI recomputes from the current KB. A pack includes only unresolved requirements, so lab status is NOT the full vacancy score; rerun analyze for that.

## Protocol

- schema_version: vel.skill-atlas.v1. Unknown versions/extra fields are rejected.
- Task envelope: kind=task_envelope, task (role, skill, stage, prompt, context, inputs, constraints, expected_output, criteria, task_id, pack_id), task_fingerprint (SHA-256 of exact issued task JSON). No solution or KB is exported.
- Attempt: kind=attempt, pack_id, task_id, task_fingerprint, mode, ai_used, ai_disclosure, answer, artifact_reference, elapsed_minutes, self_confidence, notes.
- Review packet: kind=review_packet, exact pending task and attempt with their fingerprints. Re-export using lab review-packet PACK_ID --output review_packet.json.
- Review: kind=human_review, pack_id, task_id, attempt_fingerprint, reviewer, review_reference, criteria (boolean for every criterion ID), feedback, independence_confirmed, defense_passed.
- Receipt: issued task + attempt + human review + pass and independent eligibility; stored locally in the pack.
- Confirmation: explicit reviewer, reference, requested level and supporting task IDs; stored in pack and registered as an assessment in KB.

Imported attempts/reviews must bind to the issued task; replay of the same active task is blocked. Exact repeated answer/artifact references within a pack disqualify independence. This is not cryptographic identity verification, anti-cheat, or cross-pack deduplication. No public artifacts are uploaded.

## Conservative calibration

S0 foundations, S1 routine, S2 integration, S3 production, S4 reliability, S5 design/defense. Stages describe exercise complexity, not job grades. A level adjudication needs two distinct independently passed stages at or above target minus one, including at least one at target: beginner S1, intermediate S2, advanced S4, expert S5. These provisional ceilings are deliberately conservative and must be calibrated against real interviews. No automatic grade from stage or test pass.

A task is eligible only when all criteria pass, a human attests independence and defense, the mode is Solo, no AI was used, the stage is fresh, the exact skill has a curated task family, and the answer/reference was not reused in this pack. Documentation, AI Engineering and Defense modes contribute useful practice/portfolio evidence but do not grant independent level. Broad aliases or unknown skills produce manual-only tasks, not certification. A higher adjudication supersedes only an earlier decision for the same skill and pack (decision history remains); other assessment evidence is preserved and conflicting assessments remain conservative.

## Hosted Skill Atlas handoff

The local HTML bridge is deliberately small; it is not a second hosted cockpit. Generate JSON model schemas with python cli.py lab schema --output lab-schema.json. To connect the existing Site, use its source/import hook to accept the task envelope, render one task, bind attempt export to the fingerprint, and export a review separately. Do not convert a Site's self-assessment, completion count, imported record or AI-generated response into a human review. Keep personal attempts local or in the existing authorized private workspace.

## Scope / limitations

Curated bank covers common Python, SQL, pandas, scikit-learn, Docker, Airflow, Spark, Kubernetes, FastAPI, MLflow, Git, LLM and A/B testing tasks across the three roles. Generic fallback requires a reviewer-specified task and cannot certify. Exercises are synthetic, manually reviewed and do not claim production/commercial experience. No automatic execution of arbitrary code, live Site update, interview-grade prediction, or automatic applications. Local JSON is single-operator storage; concurrent writers and cross-file transaction/recovery are not supported. Keep backups before changing the KB; if a KB write fails after a confirmation is saved, retry the same confirm with the same reviewer and reference; the original decision is reused.

## Browser regression tests

The separate Playwright E2E suite opens the actual offline HTML via a file URL
and drives its file inputs, controls and JSON downloads. It calls the real CLI
in a temporary directory with synthetic vacancies and a private temporary KB.
No network calls from the bridge, uncaught JavaScript errors, or accidental
promotion of skills are allowed. Review decisions here are fixtures, not real
assessments.

    python -m pip install playwright
    python -m playwright install chromium firefox
    python -m unittest discover -s e2e -v
    E2E_BROWSER=firefox python -m unittest discover -s e2e -v

Install the regular project dependencies first. On Linux, install browser
system dependencies if needed with playwright install --with-deps.
Set E2E_ARTIFACTS=e2e-artifacts to collect Playwright traces, then inspect one
with python -m playwright show-trace PATH.zip. Do not run these tests against
personal vacancy files. CI runs both Chromium and Firefox; both jobs and the
unit job must pass on the PR head before browser verification is claimed.
The hosted Skill Atlas and Safari/WebKit are not covered by this suite.
