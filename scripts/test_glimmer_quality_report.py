"""Regression checks for the offline Glimmer R6 evidence."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import glimmer_quality_report as audit


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.trial = audit.read(audit.RAW / "runs/g6-upsert.json")
        self.pair = audit.read(audit.RAW / "paired/upsert.json")

    def test_replay(self):
        mismatches, rates = audit.validate_pair(self.pair, self.trial)
        self.assertEqual(mismatches, [])
        self.assertEqual(len(self.pair["turns"]), 70)
        self.assertEqual([round(x, 2) for x in rates], [51.26, 56.60])

    def test_correctness_is_computed_over_complete_requests(self):
        with redirect_stdout(StringIO()):
            totals = audit.report(audit.RAW)
        self.assertEqual(totals, {"requests": 222, "tokens": 132045, "agent": 124833, "alternate": 3947})

    def test_bad_solution_still_requires_matching_every_output_token(self):
        trial = audit.read(audit.RAW / "runs/long-upsert.json")
        proof = audit.read(audit.RAW / "replay-control.json")
        pair = audit.read(audit.RAW / "failing-replay.json")
        control = self.pair["control"]
        row = next(r for r in pair["turns"] if r["n"] == proof["edits"][0]["request"])
        row["r5"]["output_sha"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "different output"):
            audit.failed_submission(pair, proof, trial, control)

    def test_dropped_auxiliary_request_invalidates_the_comparison(self):
        self.pair["turns"].remove(next(x for x in self.pair["turns"] if x["group"] == "auxiliary"))
        with self.assertRaisesRegex(ValueError, "completeness"):
            audit.validate_pair(self.pair, self.trial)

    def test_same_length_with_a_different_token_is_a_difference(self):
        first = self.pair["turns"][0]
        first["r6"]["output_sha"] = "0" * 64
        self.assertEqual(audit.validate_pair(self.pair, self.trial)[0], [first["n"]])

    def test_missing_request(self):
        last = self.pair["turns"].pop()
        self.assertEqual(last["group"], "agent")
        with self.assertRaises(ValueError):
            audit.validate_pair(self.pair, self.trial)

    def test_setup_may_not_be_relabelled(self):
        self.pair["turns"][0]["group"] = "auxiliary"
        with self.assertRaisesRegex(ValueError, "setup"):
            audit.validate_pair(self.pair, self.trial)

    def test_control_comparison_is_attached_to_one_specific_trial(self):
        self.pair["trial"] = "other"
        with self.assertRaisesRegex(ValueError, "wrong trial"):
            audit.validate_pair(self.pair, self.trial)

    def test_higher_context_requires_another_replay(self):
        self.pair["context"] *= 2
        with self.assertRaisesRegex(ValueError, "wrong context"):
            audit.validate_pair(self.pair, self.trial)

    def test_extra_cache_hits_cannot_exceed_the_prompt(self):
        row = self.pair["turns"][0]
        row["r5"]["cache"] = row["prompt"] + 1
        with self.assertRaisesRegex(ValueError, "invalid reuse"):
            audit.validate_pair(self.pair, self.trial)

    def test_double_counting_a_skip_is_an_error(self):
        self.trial["grade"]["full"]["passed"] += 1
        with self.assertRaisesRegex(ValueError, "suite accounting"):
            audit.validate_run(self.trial)

    def test_missing_frame_cannot_be_conflated_with_missing_history_at_client(self):
        self.trial["input_checks"]["preserved"] -= 1
        with self.assertRaisesRegex(ValueError, "frame count"):
            audit.validate_run(self.trial)

    def test_profile_requires_matching_sampler_settings(self):
        trial = audit.read(audit.RAW / "runs/pack-upsert.json")
        trial["sampling"][0]["temperature"] = 0.2
        with self.assertRaisesRegex(ValueError, "sampler"):
            audit.validate_run(trial)

    def test_declared_precision_must_match(self):
        trial = audit.read(audit.RAW / "runs/truth-review.json")
        trial["profile"]["experimental_a4"] = "all"
        with self.assertRaisesRegex(ValueError, "precision"):
            audit.validate_run(trial)

    def test_instruction_comparison_requires_every_step(self):
        trial = audit.read(audit.RAW / "runs/prove-upsert.json")
        proof = audit.read(audit.RAW / "workflow.json")
        text = (audit.RAW.parent / "workflow.txt").read_bytes()
        audit.check_policy(proof, text, trial)
        proof["copies"][0] = 0
        with self.assertRaisesRegex(ValueError, "missing or repeated guide"):
            audit.check_policy(proof, text, trial)

    def test_signed_counters_cannot_hide_a_difference(self):
        call = self.trial["calls"][0]
        call["fresh"] = -1
        call["cached"] = call["context"] + 1
        with self.assertRaisesRegex(ValueError, "counter"):
            audit.validate_run(self.trial)

    def test_extra_writes_are_distinct_from_payload_changes(self):
        original = audit.read(audit.RAW / "runs/old6-upsert.json")
        self.assertIn("payload 104/104  writes 52/104", audit.validate_run(original))
        original["probes"]["tiny-6-6"]["trace"] = True
        with self.assertRaises(ValueError):
            audit.validate_run(original)

    def test_branch_tokens_cannot_be_added_to_total(self):
        self.trial["stats"]["tokens"] += self.trial["stats"]["alt_tokens"]
        with self.assertRaises(ValueError):
            audit.validate_run(self.trial)

    def test_duplicating_a_passing_case_does_not_replace_a_failure(self):
        trial = audit.read(audit.RAW / "runs/old6-upsert.json")
        trial["revisions"][5] = dict(trial["revisions"][4])
        with self.assertRaisesRegex(ValueError, "revision probe"):
            audit.validate_run(trial)

    def test_changing_both_counts_cannot_change_a_fixture_length(self):
        probe = self.trial["probes"]["tiny-6-6"]
        probe.update(expected=8, writes=8)
        with self.assertRaisesRegex(ValueError, "probe row count"):
            audit.validate_run(self.trial)

    def test_missing_trace_with_correct_count_requires_mismatch(self):
        self.trial["probes"]["tiny-6-6"]["trace"] = False
        with self.assertRaisesRegex(ValueError, "trace mismatch"):
            audit.validate_run(self.trial)

    def test_repairs_cannot_pass_by_changing_the_batching_or_the_original_patch(self):
        trial = audit.read(audit.RAW / "runs/old6-upsert.json")
        repaired = audit.read(audit.RAW / "repairs/old6.json")
        delta = (audit.RAW.parent / "repairs/old6.diff").read_bytes()
        audit.validate_repair(trial, repaired, delta)
        with self.assertRaisesRegex(ValueError, "wrong correction"):
            audit.validate_repair(trial, repaired, delta + b"\n")
        with self.assertRaisesRegex(ValueError, "wrong input patch"):
            audit.validate_repair(self.trial, repaired, delta)
        repaired["shape"]["two_runs"]["writes"] = 200
        with self.assertRaisesRegex(ValueError, "changed batching"):
            audit.validate_repair(trial, repaired, delta)

    def test_missed_fork_check(self):
        proof = audit.read(audit.RAW / "prefix.json")
        audit.validate_prefix(proof, self.pair)
        proof["forks"].pop()
        with self.assertRaises(ValueError):
            audit.validate_prefix(proof, self.pair)

    def test_interruption_cannot_be_a_grade(self):
        controls = audit.read(audit.RAW / "review-controls.json")
        runs = {("old5", "review"): audit.read(audit.RAW / "runs/old5-review.json")}
        audit.validate_controls(controls, runs)
        row = controls["incidents"][0]
        runs[row["trial"], row["task"]] = {}
        with self.assertRaisesRegex(ValueError, "interrupted attempt"):
            audit.validate_controls(controls, runs)

    def test_review_needs_both_revisions(self):
        controls = audit.read(audit.RAW / "review-controls.json")
        runs = {("old5", "review"): audit.read(audit.RAW / "runs/old5-review.json")}
        controls["independent"].pop()
        with self.assertRaisesRegex(ValueError, "missing base or candidate"):
            audit.validate_controls(controls, runs)

    def test_partial_and_extra_observations_do_not_raise_target_count(self):
        sheet = audit.read(audit.RAW / "review-grades.json")
        scores = audit.review_scores(sheet)
        self.assertEqual(scores["old6"], "block  0/4  tracked extras 1")
        self.assertEqual(scores["g5"], "merge  1/4  tracked extras 0")
        sheet["grades"]["g5"]["targets"].pop("view_cell")
        with self.assertRaisesRegex(ValueError, "incomplete review"):
            audit.review_scores(sheet)


if __name__ == "__main__":
    unittest.main()
