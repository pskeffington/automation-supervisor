import unittest

from automation_supervisor import policy

SIGNING_KEY = b"policy-test-signing-key"
APPROVERS = frozenset({"approver-alpha"})
NOW = 1_800_000_000.0
DIGEST = "b" * 64


def make_request(operation="merge_protected_branch", ceiling="TIER_2_PRIVILEGED", requester="operator-alpha"):
    return policy.OperationRequest(
        task_id="task-7",
        requester_actor_id=requester,
        ceiling_tier=ceiling,
        operation=operation,
        target="branch://main",
        artifact_sha256=DIGEST,
    )


def make_fields(**overrides):
    fields = {
        "receipt_id": "receipt-1",
        "task_id": "task-7",
        "operation": "merge_protected_branch",
        "target": "branch://main",
        "artifact_sha256": DIGEST,
        "requester_actor_id": "operator-alpha",
        "approver_actor_id": "approver-alpha",
        "issued_at": NOW - 60,
        "expires_at": NOW + 600,
    }
    fields.update(overrides)
    return fields


def make_receipt(**overrides):
    return policy.issue_receipt(SIGNING_KEY, make_fields(**overrides))


def decide(request, receipt=None, approvers=APPROVERS, now=NOW, key=SIGNING_KEY):
    return policy.authorize_operation(request, receipt, key, approvers, now)


class OperationTierTests(unittest.TestCase):
    def test_tier_zero_operation_within_ceiling_is_allowed(self):
        decision = decide(make_request("read_repository", "TIER_0_READONLY"))
        self.assertEqual((decision.allowed, decision.reason), (True, "within_tier_ceiling"))

    def test_tier_one_operation_within_tier_one_ceiling_is_allowed(self):
        self.assertTrue(decide(make_request("write_worktree_patch", "TIER_1_REVERSIBLE")).allowed)

    def test_privileged_operation_from_tier_one_ceiling_is_hard_denied(self):
        decision = decide(make_request(ceiling="TIER_1_REVERSIBLE"), make_receipt())
        self.assertEqual((decision.allowed, decision.reason), (False, "tier_ceiling_exceeded"))

    def test_unknown_operation_is_default_denied(self):
        self.assertEqual(decide(make_request("rm_rf_everything")).reason, "unknown_operation")

    def test_unknown_ceiling_is_denied(self):
        self.assertEqual(decide(make_request("read_repository", "TIER_9")).reason, "invalid_ceiling")

    def test_privileged_operation_without_receipt_requires_approval(self):
        self.assertEqual(decide(make_request()).reason, "approval_required")


class ApprovalReceiptTests(unittest.TestCase):
    def test_valid_receipt_authorizes_exact_operation(self):
        decision = decide(make_request(), make_receipt())
        self.assertEqual((decision.allowed, decision.reason), (True, "approved_receipt"))

    def test_altered_field_after_signing_invalidates_signature(self):
        receipt = make_receipt()
        receipt["target"] = "branch://release"
        self.assertEqual(decide(make_request(), receipt).reason, "invalid_signature")

    def test_receipt_signed_with_other_key_is_rejected(self):
        receipt = policy.issue_receipt(b"attacker-key", make_fields())
        self.assertEqual(decide(make_request(), receipt).reason, "invalid_signature")

    def test_receipt_without_signature_is_rejected(self):
        receipt = make_receipt()
        del receipt["signature"]
        self.assertEqual(decide(make_request(), receipt).reason, "invalid_signature")

    def test_digest_mismatch_is_rejected(self):
        self.assertEqual(decide(make_request(), make_receipt(artifact_sha256="c" * 64)).reason, "digest_mismatch")

    def test_operation_mismatch_is_rejected(self):
        receipt = make_receipt(operation="mutate_cluster_manifest")
        self.assertEqual(decide(make_request(), receipt).reason, "operation_mismatch")

    def test_task_mismatch_is_rejected(self):
        self.assertEqual(decide(make_request(), make_receipt(task_id="task-8")).reason, "task_mismatch")

    def test_target_mismatch_is_rejected(self):
        self.assertEqual(decide(make_request(), make_receipt(target="branch://release")).reason, "target_mismatch")

    def test_unauthorized_approver_is_rejected(self):
        self.assertEqual(decide(make_request(), make_receipt(approver_actor_id="mallory")).reason, "approver_not_authorized")

    def test_self_approval_is_rejected(self):
        approvers = frozenset({"operator-alpha", "approver-alpha"})
        receipt = make_receipt(approver_actor_id="operator-alpha")
        self.assertEqual(decide(make_request(), receipt, approvers=approvers).reason, "two_person_rule")

    def test_expired_receipt_is_rejected(self):
        self.assertEqual(decide(make_request(), make_receipt(), now=NOW + 601).reason, "receipt_expired")
