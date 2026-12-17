"""Local, human-annotated acoustic benchmark. No provider calls or uploads."""

import argparse
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = [
    "trial_id",
    "status",
    "evidence",
    "reference",
    "hypothesis",
    "speech_start_ms",
    "speech_end_ms",
    "commit_ms",
    "reply_audio_ms",
    "interrupt_start_ms",
    "old_audio_stop_ms",
    "tail_ok",
    "action_ok",
    "notes",
]


def normalize(s):
    return " ".join(
        "".join(
            c if unicodedata.category(c)[0] in "LMN" else " "
            for c in unicodedata.normalize("NFKC", s.casefold())
        ).split()
    )


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def errors(ref, hyp):
    a, b = normalize(ref), normalize(hyp)
    return (
        distance(a.split(), b.split()),
        len(a.split()),
        distance(a.replace(" ", ""), b.replace(" ", "")),
        len(a.replace(" ", "")),
    )


def percentile(xs, p):
    return sorted(xs)[math.ceil(p * len(xs)) - 1] if xs else None


def num(row, key):
    v = row[key].strip()
    if not v:
        return None
    n = float(v)
    if not math.isfinite(n) or n < 0:
        raise ValueError(f"{key}: invalid timestamp")
    return n


def prepare(args):
    cases = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))
    trials = [
        dict(c, trial_id=f"{c['id']}-{i:02d}", repeat=i)
        for c in cases
        for i in range(1, args.repeats + 1)
    ]
    random.Random(args.seed).shuffle(trials)
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip()
        dirty = bool(
            subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit = None
        dirty = None
    plan = {
        "schema": 1,
        "path": args.path,
        "policy": args.policy,
        "condition": args.condition,
        "speaker": args.speaker,
        "device": args.device,
        "network": args.network,
        "seed": args.seed,
        "repeats": args.repeats,
        "commit": commit,
        "dirty": dirty,
        "fixture_sha256": hashlib.sha256(
            (HERE / "fixtures.json").read_bytes()
        ).hexdigest(),
        "trials": trials,
    }
    (args.out / "plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (args.out / "observations.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows({"trial_id": t["trial_id"]} for t in trials)
    print(f"Prepared {len(trials)} trials; no results measured.")


def score(plan, rows):
    expected = {t["trial_id"]: t for t in plan["trials"]}
    if len(expected) != len(plan["trials"]):
        raise ValueError("duplicate planned IDs")
    ids = [r["trial_id"] for r in rows]
    if len(set(ids)) != len(ids) or set(ids) != set(expected):
        raise ValueError("missing, extra or duplicate trial IDs")
    groups = defaultdict(list)
    for r in rows:
        t = expected[r["trial_id"]]
        status = r["status"].strip()
        if status not in ("observed", "failed", "not_run"):
            raise ValueError(f"{r['trial_id']}: specify observed/failed/not_run")
        d = {"status": status, "kind": t["kind"], "case": t["id"]}
        if status != "not_run" and not r["evidence"].strip():
            raise ValueError("evidence required for attempted trials")
        if status == "observed":
            if r["action_ok"] not in ("yes", "no"):
                raise ValueError("action_ok required")
            d["action_ok"] = r["action_ok"] == "yes"
            if t["kind"] == "answer":
                start, end, commit, reply = [
                    num(r, k)
                    for k in (
                        "speech_start_ms",
                        "speech_end_ms",
                        "commit_ms",
                        "reply_audio_ms",
                    )
                ]
                if start is None or end is None or end <= start:
                    raise ValueError("speech interval required")
                if commit is not None and commit < start:
                    raise ValueError("commit before speech start")
                if reply is not None and (commit is None or reply < commit):
                    raise ValueError("reply before commit or missing commit")
                if r["tail_ok"] not in ("yes", "no"):
                    raise ValueError("tail_ok required")
                if not normalize(r["reference"]):
                    raise ValueError("actual spoken reference required")
                d.update(
                    early=commit is not None and commit < end,
                    missing_commit=commit is None,
                    tail_ok=r["tail_ok"] == "yes",
                    edits=errors(r["reference"], r["hypothesis"]),
                )
                if commit is not None and commit >= end:
                    d["endpoint_ms"] = commit - end
                if reply is not None and commit >= end:
                    d["response_ms"] = reply - end
            elif t["kind"] == "interrupt":
                start, stop = [
                    num(r, k) for k in ("interrupt_start_ms", "old_audio_stop_ms")
                ]
                if start is None or (stop is not None and stop < start):
                    raise ValueError("invalid interruption interval")
                d["stop_ms"] = None if stop is None else stop - start
        groups[t["language"]].append(d)
    result = {}
    for lang, ds in groups.items():
        observed = [d for d in ds if d["status"] == "observed"]
        answers = [d for d in observed if d["kind"] == "answer"]
        interrupts = [d for d in observed if d["kind"] == "interrupt"]
        controls = [d for d in observed if d["kind"] == "control"]

        def rate(n, den):
            return n / den if den else None

        e = [d["edits"] for d in answers]
        endpoint = [d["endpoint_ms"] for d in answers if "endpoint_ms" in d]
        response = [d["response_ms"] for d in answers if "response_ms" in d]
        stops = [d["stop_ms"] for d in interrupts if d["stop_ms"] is not None]
        s = {
            "planned": len(ds),
            "attempted": sum(d["status"] != "not_run" for d in ds),
            "observed": len(observed),
            "failed": sum(d["status"] == "failed" for d in ds),
            "not_run": sum(d["status"] == "not_run" for d in ds),
            "answer_n": len(answers),
            "interrupt_n": len(interrupts),
            "control_n": len(controls),
            "premature": rate(sum(d["early"] for d in answers), len(answers)),
            "missing_commit": sum(d["missing_commit"] for d in answers),
            "tail_loss": rate(sum(not d["tail_ok"] for d in answers), len(answers)),
            "wer": rate(sum(x[0] for x in e), sum(x[1] for x in e)),
            "cer": rate(sum(x[2] for x in e), sum(x[3] for x in e)),
            "endpoint_n": len(endpoint),
            "endpoint_p50": percentile(endpoint, 0.5),
            "endpoint_p95": percentile(endpoint, 0.95),
            "response_n": len(response),
            "response_p50": percentile(response, 0.5),
            "response_p95": percentile(response, 0.95),
            "stop_n": len(stops),
            "stop_p95": percentile(stops, 0.95),
            "missed_interrupt": sum(
                d["stop_ms"] is None or not d["action_ok"] for d in interrupts
            ),
            "false_action": sum(not d["action_ok"] for d in controls),
            "answer_action_errors": sum(not d["action_ok"] for d in answers),
        }
        checks = {
            "coverage": s["observed"] == s["planned"]
            and len(answers) >= 20
            and len(interrupts) >= 10
            and len(controls) >= 10,
            "cutoff": s["premature"] is not None
            and s["premature"] < 0.05
            and s["tail_loss"] <= 0.05
            and s["missing_commit"] == 0,
            "response": len(response) == len(answers)
            and bool(response)
            and s["response_p50"] < 800
            and s["response_p95"] < 1500,
            "endpoint": len(endpoint) == len(answers)
            and bool(endpoint)
            and s["endpoint_p95"] <= 2500,
            "interrupt": len(stops) == len(interrupts)
            and bool(stops)
            and s["stop_p95"] < 250
            and s["missed_interrupt"] == 0,
            "controls": bool(controls) and s["false_action"] == 0,
            "answer_action": s["answer_action_errors"] == 0,
            "recognition": s["wer"] is not None
            and s["wer"] <= (0.35 if plan["condition"] == "noise" else 0.25),
        }
        s["checks"] = checks
        s["verdict"] = (
            "PASS"
            if all(checks.values())
            else ("INCOMPLETE" if not checks["coverage"] else "FAIL")
        )
        result[lang] = s
    return {
        "schema": 1,
        "measurement": "annotation report; device provenance requires evidence review",
        "configuration": {k: v for k, v in plan.items() if k != "trials"},
        "languages": result,
        "verdict": "PASS"
        if result and all(x["verdict"] == "PASS" for x in result.values())
        else "NOT_PASS",
    }


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--path", choices=["ws", "rtc"], required=True)
    a.add_argument("--policy", required=True)
    a.add_argument("--condition", choices=["quiet", "noise"], required=True)
    a.add_argument("--speaker", required=True)
    a.add_argument("--device", required=True)
    a.add_argument("--network", required=True)
    a.add_argument("--repeats", type=int, default=5)
    a.add_argument("--seed", type=int, default=1810)
    b = sub.add_parser("score")
    b.add_argument("--run", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "prepare":
        if not 1 <= args.repeats <= 100:
            p.error("repeats must be 1..100")
        prepare(args)
        return
    plan = json.loads((args.run / "plan.json").read_text(encoding="utf-8"))
    with (args.run / "observations.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    original = (HERE / "fixtures.json").read_bytes()
    if hashlib.sha256(original).hexdigest() != plan["fixture_sha256"]:
        raise ValueError("Fixture version differs from the prepared run")
    expected = [
        dict(case, trial_id=f"{case['id']}-{i:02d}", repeat=i)
        for case in json.loads(original)
        for i in range(1, plan["repeats"] + 1)
    ]
    random.Random(plan["seed"]).shuffle(expected)
    if expected != plan["trials"]:
        raise ValueError("Plan does not match randomized fixture order and coverage")
    report = score(plan, rows)
    (args.run / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=True, indent=2))
    sys.exit(0 if report["verdict"] == "PASS" else 2)


if __name__ == "__main__":
    main()
