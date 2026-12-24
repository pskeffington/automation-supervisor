import unittest

from automation_supervisor import contracts


def make_record():
    return contracts.build_task_record(
        task_id="task-001",
        workflow_type="coding_task",
        policy_tier="TIER_1_REVERSIBLE",
        actor_id="operator-alpha",
        created_at="2026-12-23T00:00:00Z",
    )


class TaskRecordValidationTests(unittest.TestCase):
    def test_built_record_passes_validation(self):
        self.assertEqual(contracts.validate_task_record(make_record()), [])

    def test_non_object_is_rejected(self):
        self.assertEqual(contracts.validate_task_record([]), ["task record must be a JSON object"])

    def test_missing_required_field_is_named(self):
        record = make_record()
        del record["principal"]
        self.assertIn("missing required field: principal", contracts.validate_task_record(record))

    def test_out_of_range_priority_is_rejected(self):
        record = make_record()
        record["priority"]["key"] = 9
        problems = contracts.validate_task_record(record)
        self.assertTrue(any(problem.startswith("priority.key") for problem in problems))

    def test_boolean_is_not_accepted_as_priority(self):
        record = make_record()
        record["priority"]["key"] = True
        problems = contracts.validate_task_record(record)
        self.assertTrue(any(problem.startswith("priority.key") for problem in problems))

    def test_short_idempotency_key_is_rejected(self):
        record = make_record()
        record["idempotency_key"] = "short"
        problems = contracts.validate_task_record(record)
        self.assertTrue(any("idempotency_key" in problem for problem in problems))

    def test_unknown_policy_tier_is_rejected(self):
        record = make_record()
        record["policy_tier"] = "TIER_9_ROOT"
        problems = contracts.validate_task_record(record)
        self.assertTrue(any("policy_tier" in problem for problem in problems))

    def test_retry_bound_above_ten_is_rejected(self):
        record = make_record()
        record["retry_policy"]["max_attempts"] = 11
        problems = contracts.validate_task_record(record)
        self.assertTrue(any("retry_policy" in problem for problem in problems))

    def test_malformed_artifact_digest_is_rejected(self):
        record = make_record()
        record["artifacts"] = [{"role": "git_diff", "uri": "cas://sha256/x", "sha256": "ABC", "size_bytes": 3}]
        self.assertEqual(
            contracts.validate_task_record(record),
            ["artifacts[0] violates the artifact reference contract"],
        )

    def test_well_formed_artifact_is_accepted(self):
        record = make_record()
        record["artifacts"] = [{"role": "git_diff", "uri": "cas://sha256/" + "a" * 64, "sha256": "a" * 64, "size_bytes": 3}]
        self.assertEqual(contracts.validate_task_record(record), [])


class LifecycleTransitionTests(unittest.TestCase):
    def test_approval_pause_and_resume_is_legal(self):
        for current, following in (
            ("QUEUED", "RUNNING"),
            ("RUNNING", "AWAITING_APPROVAL"),
            ("AWAITING_APPROVAL", "RUNNING"),
            ("RUNNING", "SUCCEEDED"),
        ):
            contracts.assert_transition(current, following)

    def test_rejected_approval_rolls_back_then_cancels(self):
        contracts.assert_transition("AWAITING_APPROVAL", "RUNNING")
        contracts.assert_transition("RUNNING", "ROLLING_BACK")
        contracts.assert_transition("ROLLING_BACK", "CANCELLED")

    def test_terminal_states_admit_no_transition(self):
        for terminal in contracts.TERMINAL_STATES:
            for following in contracts.LIFECYCLE_STATES:
                with self.assertRaises(contracts.ContractViolation):
                    contracts.assert_transition(terminal, following)

    def test_skipping_from_queue_to_success_is_rejected(self):
        with self.assertRaises(contracts.ContractViolation):
            contracts.assert_transition("QUEUED", "SUCCEEDED")

    def test_unknown_state_is_rejected(self):
        with self.assertRaises(contracts.ContractViolation):
            contracts.assert_transition("BOGUS", "RUNNING")

    def test_transition_table_covers_every_state(self):
        self.assertEqual(set(contracts.LEGAL_TRANSITIONS), set(contracts.LIFECYCLE_STATES))
        for targets in contracts.LEGAL_TRANSITIONS.values():
            self.assertTrue(targets <= set(contracts.LIFECYCLE_STATES))


class SchemaConsistencyTests(unittest.TestCase):
    def test_schema_enumerations_match_code_constants(self):
        schema = contracts.load_schema()
        properties = schema["properties"]
        self.assertEqual(properties["schema_version"]["const"], contracts.SCHEMA_VERSION)
        self.assertEqual(tuple(properties["workflow_type"]["enum"]), contracts.WORKFLOW_TYPES)
        self.assertEqual(tuple(properties["policy_tier"]["enum"]), contracts.POLICY_TIERS)
        self.assertEqual(tuple(properties["lifecycle_state"]["enum"]), contracts.LIFECYCLE_STATES)
        self.assertEqual(tuple(properties["principal"]["properties"]["auth_source"]["enum"]), contracts.AUTH_SOURCES)
        self.assertEqual(tuple(properties["artifacts"]["items"]["properties"]["role"]["enum"]), contracts.ARTIFACT_ROLES)

    def test_schema_required_fields_are_produced_by_builder(self):
        self.assertTrue(set(contracts.load_schema()["required"]) <= set(make_record()))
