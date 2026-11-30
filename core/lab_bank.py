"""Curated synthetic tasks. No solution or hidden personal data is exported."""
from __future__ import annotations

from core.skill_names import normalize_skill

# Each stage has a distinct task and an observable primary criterion.
# A stage is task difficulty, not a candidate grade.
BANK = {
    "python": (
        ("Aggregate paid records by entity using only built-ins; handle None, zero and duplicate IDs; sort by total descending, ID ascending.", "Correct totals, counts, tie order and no input mutation."),
        ("Implement a streaming CSV validator/aggregator with typed errors and malformed-row handling.", "Valid rows aggregate correctly; rejected rows carry reasons; memory does not grow with all rows."),
        ("Build a small package with typed transformations, CLI and unit tests for normal and adversarial inputs.", "Repeatable CLI, clean module boundaries and meaningful edge-case tests."),
        ("Diagnose a slow or memory-heavy transformation; benchmark baseline and improved implementation on synthetic data.", "Reproducible measurements, equivalent output and justified complexity."),
        ("Design and test retry-safe concurrent processing of records with deterministic output and failure recovery.", "No duplicate effects on retry, race/failure tests and explicit invariants."),
        ("Defend a production ingestion design under throughput, memory, observability and failure constraints.", "Quantified trade-offs, failure isolation and a testable migration plan."),
    ),
    "sql": (
        ("Write a SELECT that returns count and sum of successful records per entity, excluding NULL amount.", "Correct GROUP BY, filtering and deterministic ordering."),
        ("Join entities to events without inflating totals; return entities with no events and explain NULL handling.", "Correct cardinality, LEFT JOIN semantics and duplicate checks."),
        ("Compute rolling seven-day features and a deterministic top-N per segment using window functions.", "Correct windows, dates, tie-breaks and no future leakage."),
        ("Design an incremental daily fact table and idempotent upsert with late-arriving rows.", "Correct grain, unique key, replay and late-data tests."),
        ("Compare two query plans on a synthetic large table; propose and validate indexes or partitioning.", "Equivalent results and measured plan/cost trade-offs."),
        ("Defend a warehouse schema and recovery strategy for backfills, privacy and changing metric definitions.", "Clear lineage, data contracts, reconciliation and rollback."),
    ),
    "docker": (
        ("Write a Dockerfile for a minimal Python service exposing /health; explain image versus container.", "Reproducible build and correct health response without embedded secrets."),
        ("Containerize service and database with Compose, named volume, environment variables and healthchecks.", "Services start reproducibly; data persists; credentials are not committed."),
        ("Build a small multi-stage image, non-root runtime and pinned dependencies; test cold start.", "Image is reproducible and smaller or justified; runs non-root; smoke test passes."),
        ("Debug a failing service under resource limits, network and healthcheck faults.", "Evidence-based diagnosis and repeatable recovery without disabling safeguards."),
        ("Set up CI image build, vulnerability reporting and an immutable promotion/rollback exercise.", "Build provenance, clear gate criteria and rollback test."),
        ("Defend an image and runtime strategy for multiple services, cost, supply chain and isolation.", "Concrete trade-offs, threat model and operable migration."),
    ),
    "airflow": (
        ("Sketch a DAG that extracts, validates and loads daily data; identify dependencies and logical date.", "Acyclic dependencies and correct logical date/data interval reasoning."),
        ("Implement a small DAG with explicit schedule, retries and a failure path.", "Importable DAG, reproducible task order and bounded retries."),
        ("Implement incremental ingestion with a date-partitioned output and idempotent load.", "Backfill and retry produce no duplicate effects; interval boundaries correct."),
        ("Separate training and batch inference DAGs using versioned artifacts and freshness checks.", "No training/inference mixing; artifact lineage and failure gates."),
        ("Exercise missed schedules, late data, overlapping runs and worker failure in a local test setup.", "Observable recovery, concurrency control and no silent corruption."),
        ("Defend orchestration architecture with SLAs, dependency isolation, backfill, cost and incident response.", "Trade-offs, SLO metrics, failure tests and rollback plan."),
    ),
    "pandas": (
        ("Load synthetic records, filter invalid amounts, aggregate by entity and sort results.", "Correct dtypes, NULL handling and totals."),
        ("Merge entity and event tables with explicit cardinality validation; report duplicates.", "No row explosion and clear reconciliation."),
        ("Build time-aware features using only historical rows; split train and evaluation chronologically.", "No leakage; stable schema and tested edge cases."),
        ("Implement a reusable preprocessing pipeline with missing/unknown categories and tests.", "Train/inference consistency, deterministic transforms and validation."),
        ("Profile a large synthetic dataset and optimize memory and runtime without changing semantics.", "Measured improvement and equality tests."),
        ("Defend a migration from pandas to a distributed/columnar pipeline with correctness checks.", "Quantified constraints and reconciliation plan."),
    ),
    "scikit-learn": (
        ("Train a baseline classifier on synthetic tabular data and report appropriate metrics on a held-out split.", "Reproducible split, baseline and correctly interpreted metrics."),
        ("Build a preprocessing/model Pipeline with categorical and missing-value handling.", "Fit only on training data; handles unseen categories."),
        ("Compare cross-validation and temporal/group split choices; tune a small search without leakage.", "Valid split rationale, untouched evaluation and reproducibility."),
        ("Package a model for batch inference with schema validation and artifact versioning.", "Train/inference parity and tested failure handling."),
        ("Diagnose drift and performance regression; define monitoring and a safe retraining rule.", "Reliable metrics and evaluation gate; no automatic unsafe promotion."),
        ("Defend model choice, evaluation, deployment and rollback against business and reliability constraints.", "Measurable business trade-offs and operational design."),
    ),
    "mlflow": (
        ("Create a local experiment and log one run with parameters, metrics and an artifact.", "Run can be retrieved; metrics and artifact are reproducible."),
        ("Compare two runs on identical data; log data/split and code identifiers.", "Fair comparison and traceable provenance."),
        ("Package and load a model with signature and reproducible inference.", "Input validation and reproducible prediction from logged artifact."),
        ("Implement a promotion gate using evaluation metrics and immutable model versions.", "Failed candidate cannot promote; rollback target recorded."),
        ("Simulate missing artifacts and incompatible signatures; test recovery and monitoring.", "Fail-closed behavior and verified recovery."),
        ("Defend experiment tracking and registry design across environments, access and retention.", "Provenance, isolation, cost and rollback strategy."),
    ),
    "fastapi": (
        ("Implement /health and a typed POST /predict endpoint for a simple deterministic function.", "Valid requests work; malformed input gets an appropriate error."),
        ("Add schema validation, error responses and tests with a local test client.", "Contract and negative tests; no secrets in errors."),
        ("Load a versioned model once, implement prediction and integration tests.", "Reproducible startup and schema-compatible responses."),
        ("Implement timeout, logging, metrics and health/readiness behavior under dependency failure.", "Bounded failures and observable service state."),
        ("Measure load and latency, address bottlenecks and test graceful rollout/rollback.", "Evidence-based performance and reliable version transition."),
        ("Defend a serving architecture across scale, availability, cost, security and model updates.", "SLOs, failure modes, trade-offs and migration."),
    ),
    "spark": (
        ("Use a DataFrame to filter and aggregate synthetic events; explain lazy evaluation.", "Correct aggregates and valid transformation/action explanation."),
        ("Join tables with duplicate keys and nulls; validate cardinality and inspect the plan.", "Correct join output and identified shuffle."),
        ("Implement partitioned feature generation with time-aware windows and deterministic results.", "No future leakage, correct partitions and tests."),
        ("Design an incremental job that handles skew, late data and idempotent writes.", "Correct replay and partition strategy."),
        ("Measure performance and compare partitioning/broadcast choices on synthetic skew.", "Equivalent outputs and measured resource effects."),
        ("Defend batch/distributed architecture with cost, recovery, schema evolution and SLOs.", "Quantified trade-offs and reconciliation plan."),
    ),
    "kubernetes": (
        ("Write Deployment and Service manifests for a synthetic HTTP service; explain pod versus deployment.", "Valid manifests, consistent selectors and correct routing."),
        ("Add resource requests/limits, readiness/liveness and ConfigMap without plaintext secrets.", "Health and configuration work; invalid config fails visibly."),
        ("Deploy a versioned service in a local cluster and test rollout and rollback.", "Reproducible rollout with immutable version and failure recovery."),
        ("Exercise crash loops, resource pressure and dependency outages.", "Diagnostic evidence, alert criteria and safe remediation."),
        ("Design HPA/load testing and disruption handling; validate availability assumptions.", "Measured behavior and bounded resource use."),
        ("Defend multi-environment deployment, access, supply chain, SLOs and disaster recovery.", "Clear threat model, trade-offs and recovery drills."),
    ),
    "llm": (
        ("Define a structured JSON output contract for a synthetic support-ticket classifier and test malformed responses.", "Schema validation rejects invalid outputs; no invented labels."),
        ("Implement a small offline evaluator with a fixed labeled dataset, baseline and error analysis.", "Metrics reproducible; errors categorized; no test leakage."),
        ("Build retrieval or tool-call pipeline with explicit provenance and mock providers.", "Grounded output, bounded tool use, deterministic tests."),
        ("Implement a fail-closed evaluator gate and versioned prompt/model regression suite.", "Negative cases block release; evidence is traceable."),
        ("Simulate prompt injection, timeout, malformed tool output and cost overruns.", "No unauthorized action; bounded retries; measurable recovery."),
        ("Defend an agent/evaluation architecture for quality, latency, cost, privacy and rollback.", "Quantified trade-offs and auditable controls."),
    ),
    "git": (
        ("Create a repository, make two commits and show how to inspect history and diff.", "History and diff correctly reflect changes."),
        ("Resolve a synthetic merge conflict and explain merge versus rebase.", "No changes lost; clean history and reproducible conflict resolution."),
        ("Create a branch with tests, a PR description and a revert of an intentional faulty change.", "Reviewable commits and tested revert."),
        ("Demonstrate bisect or equivalent regression isolation on a synthetic history.", "Correct offending commit and evidence."),
        ("Design branch protection/CI and reproduce a stale-head or conflicting update scenario.", "No unsafe force push; ownership/rollback policy verified."),
        ("Defend release strategy for multiple services, migration and incident rollback.", "Traceable versions, trade-offs and reproducibility."),
    ),
    "a/b testing": (
        ("Compute conversion rate and absolute/relative lift from synthetic randomized groups.", "Correct denominators, effect and interpretation."),
        ("Check randomization balance and calculate a confidence interval for conversion difference.", "Correct unit of analysis and uncertainty interpretation."),
        ("Plan sample size, primary metric and guardrails before a synthetic experiment.", "Explicit assumptions, decision rule and no post-hoc metric selection."),
        ("Diagnose SRM, repeated observations and peeking in a synthetic experiment.", "Correct invalidation criteria and analysis limitations."),
        ("Design sensitivity checks for heterogeneity, multiple tests and missing data.", "Controlled error rates and credible interpretation."),
        ("Defend experiment governance, business trade-offs and rollout/rollback policy.", "Predefined decision rules, auditability and credible causal claims."),
    ),
}
_ALIASES = {
    "pyspark": "spark", "ab testing": "a/b testing", "a/b-тестирование": "a/b testing",
    "a/b-тесты": "a/b testing", "rag": "llm", "llm engineering": "llm",
}
# Aliases here select a task family, never imply that the skills are equivalent.
# Broad task families (e.g. RAG -> LLM) cannot auto-certify the narrower skill.
ROLE_CONTEXT = {
    "data_scientist": "Prioritize correct analysis, validation, leakage prevention and business interpretation.",
    "ml_engineer": "Prioritize reproducibility, integration, deployment and operational failure handling.",
    "applied_ai_engineer": "Prioritize verifiable outputs, evaluation, reliability, cost and safe integration.",
}
STAGES = ("Foundations", "Routine task", "Integration", "Production", "Reliability", "Design and defense")


def task_spec(skill: str, stage: int, role: str, variant: int) -> dict:
    key = normalize_skill(skill)
    family = _ALIASES.get(key, key)
    scenario = (
        "Synthetic student events: entity_id, event_id, timestamp, status, amount; include nulls, duplicate IDs, late rows and zero amounts."
        if variant % 2 == 0 else
        "Synthetic order events: entity_id, event_id, timestamp, status, amount; include nulls, duplicate IDs, late rows and zero amounts."
    )
    if family in BANK:
        prompt, criterion = BANK[family][stage]
        if stage == 0 and family in {"python", "sql", "pandas"}:
            scenario += (" Example rows (entity_id, event_id, timestamp, status, amount): "
                         "(A, 1, 2026-01-01, paid, 10), (B, 2, 2026-01-02, paid, 0), "
                         "(A, 3, 2026-01-02, paid, 5), (B, 4, 2026-01-03, failed, 20), "
                         "(A, 5, 2026-01-03, paid, null), (C, 6, 2026-01-04, paid, 15). "
                         "For this stage treat each input row as a distinct record; add your own duplicate-ID case and explain the policy. "
                         "Return entity_id, total_amount, paid_count; order by total descending, entity_id ascending.")
    else:
        prompt = (
            f"Define and implement a small, reproducible {skill} exercise at S{stage} "
            "based on the exact vacancy excerpt; obtain a reviewer-approved specification before attempting."
        )
        criterion = "Reviewer-approved skill-specific acceptance criteria and reproducible artifact."
    return {
        "title": f"{skill} — S{stage}: {STAGES[stage]}",
        "objective": ROLE_CONTEXT[role],
        "prompt": prompt,
        "inputs": scenario,
        "constraints": [
            "Use only synthetic/public-safe data; no real employer or student data.",
            "Choose and declare a mode before attempting; disclose all AI/documentation use.",
            "Do not inspect a solution before the attempt; record time and uncertainties.",
        ],
        "expected_output": "Code/SQL/design or a reproducible artifact reference, test/check results, and a short explanation of decisions.",
        "criteria": [
            {"id": "functional", "description": criterion},
            {"id": "edge_cases", "description": "At least two relevant edge/failure cases with expected and observed behavior."},
            {"id": "reproducibility", "description": "Clear instructions and concrete evidence sufficient to reproduce or inspect the result."},
            {"id": "explanation", "description": "Candidate explains assumptions, limitations and a meaningful trade-off."},
            {"id": "vacancy_fit", "description": "Reviewer confirms that the exercise tests a relevant part of the actual vacancy requirement, noting any untested specialized conditions."},
        ],
        # Only exact curated skill families can support level adjudication.
        "manual_only": family not in BANK or family != key,
    }
