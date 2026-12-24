import hashlib
import json
import re
from pathlib import Path

SCHEMA_VERSION = "1.0.0"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "task-lifecycle.v1.0.0.json"
WORKFLOW_TYPES = ("coding_task", "research_task", "inference_batch", "config_change")
POLICY_TIERS = ("TIER_0_READONLY", "TIER_1_REVERSIBLE", "TIER_2_PRIVILEGED")
LIFECYCLE_STATES = (
    "QUEUED",
    "PLANNING_AQC",
    "RUNNING",
    "AWAITING_APPROVAL",
    "ROLLING_BACK",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
    "TIMED_OUT",
)
TERMINAL_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"})
AUTH_SOURCES = ("oidc_user", "service_account", "scheduled_trigger")
ARTIFACT_ROLES = ("input_spec", "aqc_plan", "git_diff", "eval_receipt", "stdout_log")
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")
LEGAL_TRANSITIONS = {
    "QUEUED": frozenset({"PLANNING_AQC", "RUNNING", "CANCELLED"}),
    "PLANNING_AQC": frozenset({"RUNNING", "FAILED", "CANCELLED", "TIMED_OUT"}),
    "RUNNING": frozenset({"AWAITING_APPROVAL", "ROLLING_BACK", "SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"}),
    "AWAITING_APPROVAL": frozenset({"RUNNING", "ROLLING_BACK", "CANCELLED", "TIMED_OUT"}),
    "ROLLING_BACK": frozenset({"CANCELLED", "FAILED"}),
    "SUCCEEDED": frozenset(),
    "FAILED": frozenset(),
    "CANCELLED": frozenset(),
    "TIMED_OUT": frozenset(),
}


class ContractViolation(ValueError):
    pass


def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def assert_transition(current_state, next_state):
    if next_state not in LEGAL_TRANSITIONS.get(current_state, frozenset()):
        raise ContractViolation(f"illegal lifecycle transition {current_state} -> {next_state}")


def is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_valid_artifact(artifact):
    return (
        isinstance(artifact, dict)
        and artifact.get("role") in ARTIFACT_ROLES
        and isinstance(artifact.get("uri"), str)
        and isinstance(artifact.get("sha256"), str)
        and SHA256_PATTERN.match(artifact["sha256"]) is not None
        and is_integer(artifact.get("size_bytes"))
        and artifact["size_bytes"] >= 0
    )


def validate_task_record(record):
    if not isinstance(record, dict):
        return ["task record must be a JSON object"]
    problems = [f"missing required field: {name}" for name in load_schema()["required"] if name not in record]
    if record.get("schema_version") != SCHEMA_VERSION:
        problems.append("schema_version must equal 1.0.0")
    if not isinstance(record.get("task_id"), str) or not record["task_id"]:
        problems.append("task_id must be a non-empty string")
    if not isinstance(record.get("idempotency_key"), str) or len(record["idempotency_key"]) < 16:
        problems.append("idempotency_key must be a string of at least 16 characters")
    if record.get("workflow_type") not in WORKFLOW_TYPES:
        problems.append("workflow_type is outside the permitted set")
    if record.get("policy_tier") not in POLICY_TIERS:
        problems.append("policy_tier is outside the permitted set")
    if record.get("lifecycle_state") not in LIFECYCLE_STATES:
        problems.append("lifecycle_state is outside the permitted set")
    priority = record.get("priority")
    if not isinstance(priority, dict) or not is_integer(priority.get("key")) or not 1 <= priority["key"] <= 5:
        problems.append("priority.key must be an integer from 1 to 5")
    if not isinstance(priority, dict) or not isinstance(priority.get("fairness_key"), str):
        problems.append("priority.fairness_key must be a string")
    principal = record.get("principal")
    if not isinstance(principal, dict) or not isinstance(principal.get("actor_id"), str) or principal.get("auth_source") not in AUTH_SOURCES:
        problems.append("principal requires actor_id and a permitted auth_source")
    retry = record.get("retry_policy")
    if not isinstance(retry, dict) or not is_integer(retry.get("max_attempts")) or not 1 <= retry["max_attempts"] <= 10 or not is_integer(retry.get("current_attempt")) or retry["current_attempt"] < 1:
        problems.append("retry_policy requires max_attempts from 1 to 10 and current_attempt of at least 1")
    artifacts = record.get("artifacts")
    if not isinstance(artifacts, list):
        problems.append("artifacts must be an array")
    else:
        problems.extend(
            f"artifacts[{position}] violates the artifact reference contract"
            for position, artifact in enumerate(artifacts)
            if not is_valid_artifact(artifact)
        )
    timestamps = record.get("timestamps")
    if not isinstance(timestamps, dict) or not isinstance(timestamps.get("created_at"), str) or not isinstance(timestamps.get("updated_at"), str):
        problems.append("timestamps requires created_at and updated_at strings")
    return problems


def build_task_record(task_id, workflow_type, policy_tier, actor_id, created_at, priority_key=3, fairness_key="default", auth_source="service_account", max_attempts=3):
    return {
        "schema_version": SCHEMA_VERSION,
        "task_id": task_id,
        "idempotency_key": hashlib.sha256(f"submission|{task_id}".encode("utf-8")).hexdigest(),
        "workflow_type": workflow_type,
        "policy_tier": policy_tier,
        "priority": {"key": priority_key, "fairness_key": fairness_key, "fairness_weight": 1.0},
        "lifecycle_state": "QUEUED",
        "principal": {"actor_id": actor_id, "auth_source": auth_source},
        "retry_policy": {
            "max_attempts": max_attempts,
            "current_attempt": 1,
            "non_retryable_errors": ["ContractViolation", "PolicyDenied"],
        },
        "artifacts": [],
        "timestamps": {"created_at": created_at, "updated_at": created_at},
        "audit_error": None,
    }
