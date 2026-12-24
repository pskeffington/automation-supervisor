import hashlib
import hmac
import json
from dataclasses import dataclass

TIER_RANK = {"TIER_0_READONLY": 0, "TIER_1_REVERSIBLE": 1, "TIER_2_PRIVILEGED": 2}
OPERATION_TIERS = {
    "read_repository": "TIER_0_READONLY",
    "run_inference": "TIER_0_READONLY",
    "write_worktree_patch": "TIER_1_REVERSIBLE",
    "run_test_suite": "TIER_1_REVERSIBLE",
    "merge_protected_branch": "TIER_2_PRIVILEGED",
    "mutate_cluster_manifest": "TIER_2_PRIVILEGED",
    "delete_persistent_data": "TIER_2_PRIVILEGED",
}
RECEIPT_FIELDS = (
    "receipt_id",
    "task_id",
    "operation",
    "target",
    "artifact_sha256",
    "requester_actor_id",
    "approver_actor_id",
    "issued_at",
    "expires_at",
)


@dataclass(frozen=True)
class OperationRequest:
    task_id: str
    requester_actor_id: str
    ceiling_tier: str
    operation: str
    target: str
    artifact_sha256: str


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


def sign_fields(fields, signing_key):
    serialized = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(signing_key, serialized, hashlib.sha256).hexdigest()


def issue_receipt(signing_key, fields):
    body = {name: fields[name] for name in RECEIPT_FIELDS}
    return {**body, "signature": sign_fields(body, signing_key)}


def verify_receipt(receipt, signing_key):
    if not isinstance(receipt, dict) or not isinstance(receipt.get("signature"), str):
        return False
    body = {name: receipt.get(name) for name in RECEIPT_FIELDS}
    expected = sign_fields(body, signing_key).encode("ascii")
    return hmac.compare_digest(expected, receipt["signature"].encode("utf-8"))


def authorize_operation(request, receipt, signing_key, authorized_approvers, now):
    if request.operation not in OPERATION_TIERS:
        return Decision(False, "unknown_operation")
    if request.ceiling_tier not in TIER_RANK:
        return Decision(False, "invalid_ceiling")
    required_tier = OPERATION_TIERS[request.operation]
    if TIER_RANK[required_tier] > TIER_RANK[request.ceiling_tier]:
        return Decision(False, "tier_ceiling_exceeded")
    if required_tier != "TIER_2_PRIVILEGED":
        return Decision(True, "within_tier_ceiling")
    if receipt is None:
        return Decision(False, "approval_required")
    if not verify_receipt(receipt, signing_key):
        return Decision(False, "invalid_signature")
    if receipt["task_id"] != request.task_id:
        return Decision(False, "task_mismatch")
    if receipt["operation"] != request.operation:
        return Decision(False, "operation_mismatch")
    if receipt["target"] != request.target:
        return Decision(False, "target_mismatch")
    if receipt["artifact_sha256"] != request.artifact_sha256:
        return Decision(False, "digest_mismatch")
    if receipt["approver_actor_id"] not in authorized_approvers:
        return Decision(False, "approver_not_authorized")
    if receipt["approver_actor_id"] == request.requester_actor_id:
        return Decision(False, "two_person_rule")
    if now >= receipt["expires_at"]:
        return Decision(False, "receipt_expired")
    return Decision(True, "approved_receipt")
