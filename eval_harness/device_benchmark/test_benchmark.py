import unittest

from eval_harness.device_benchmark.benchmark import FIELDS, errors, percentile, score


class TestBenchmark(unittest.TestCase):
    def test_unicode(self):
        self.assertEqual(errors("मैंने Python सीखा।", "मैंने python सीखा")[0], 0)
        self.assertEqual(errors("నేను పరీక్ష చేశాను", "నేను పరీక్ష")[0], 1)

    def test_percentile(self):
        self.assertEqual(percentile(list(range(1, 21)), 0.95), 19)
        self.assertIsNone(percentile([], 0.95))

    def test_early_and_missing(self):
        plan = {
            "condition": "quiet",
            "trials": [
                {"trial_id": "x", "id": "x", "kind": "answer", "language": "en-IN"}
            ],
        }
        r = dict.fromkeys(FIELDS, "")
        r.update(
            trial_id="x",
            status="observed",
            evidence="local.mp4",
            reference="one two",
            hypothesis="one",
            speech_start_ms="100",
            speech_end_ms="2000",
            commit_ms="1500",
            reply_audio_ms="1600",
            tail_ok="no",
            action_ok="no",
        )
        s = score(plan, [r])["languages"]["en-IN"]
        self.assertEqual(s["premature"], 1)
        self.assertEqual(s["response_n"], 0)
        self.assertEqual(s["wer"], 0.5)
        self.assertEqual(s["verdict"], "INCOMPLETE")
        with self.assertRaises(ValueError):
            score(plan, [])
        r.update(commit_ms="", reply_audio_ms="")
        self.assertEqual(score(plan, [r])["languages"]["en-IN"]["missing_commit"], 1)

    def test_not_run(self):
        plan = {
            "condition": "quiet",
            "trials": [
                {"trial_id": "x", "id": "x", "kind": "interrupt", "language": "te-IN"}
            ],
        }
        r = dict.fromkeys(FIELDS, "")
        r.update(trial_id="x", status="not_run")
        self.assertEqual(score(plan, [r])["verdict"], "NOT_PASS")


if __name__ == "__main__":
    unittest.main()


def test_complete_synthetic_plan_and_latency_boundary():
    import json
    from pathlib import Path

    fixtures = json.loads(
        Path(__file__).with_name("fixtures.json").read_text(encoding="utf-8")
    )
    trials = [
        dict(case, trial_id=case["id"] + str(i)) for case in fixtures for i in range(5)
    ]
    plan = {"condition": "quiet", "trials": trials}
    rows = []
    for t in trials:
        row = dict.fromkeys(FIELDS, "")
        row.update(
            trial_id=t["trial_id"],
            status="observed",
            action_ok="yes",
            evidence="synthetic-test",
        )
        if t["kind"] == "answer":
            row.update(
                reference=t["prompt"],
                hypothesis=t["prompt"],
                tail_ok="yes",
                speech_start_ms="0",
                speech_end_ms="1000",
                commit_ms="1250",
                reply_audio_ms="1700",
            )
        if t["kind"] == "interrupt":
            row.update(interrupt_start_ms="20", old_audio_stop_ms="190")
        rows.append(row)
    assert score(plan, rows)["verdict"] == "PASS"
    for row in rows:
        if row["reply_audio_ms"]:
            row["reply_audio_ms"] = "1800"
    assert score(plan, rows)["verdict"] == "NOT_PASS"
