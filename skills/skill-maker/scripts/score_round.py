#!/usr/bin/env python3
"""Score one round of tests. Needs only Python 3.9 or later.

Usage: python3 score_round.py WORK/round-N

First run: makes a blank grading.json for each run. Fill those in.
Second run: writes benchmark.json (for the review page) and benchmark.md.

Adapted from aggregate_benchmark.py in Anthropic's skill-creator (Apache 2.0).
Changed: makes the blank files, works out totals from the checks, puts the skill
before what it's compared with, and leaves out times and tokens nobody recorded.
"""

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ORDER = ["with_skill", "without_skill", "old_skill"]


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        sys.exit(f"{path} isn't valid JSON: {error}")


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def number(folder):
    return int(folder.name.split("-")[1])


def stats(values):
    return {
        "mean": round(statistics.mean(values), 4),
        "stddev": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "min": min(values),
        "max": max(values),
    }


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    round_dir = Path(sys.argv[1]).resolve()
    run_dirs = [
        (eval_dir, config, run_dir)
        for eval_dir in sorted(round_dir.glob("eval-*"), key=number)
        for config in ORDER
        for run_dir in sorted((eval_dir / config).glob("run-*"), key=number)
    ]
    if not run_dirs:
        sys.exit(f"No runs in {round_dir}. Make them with start_round.py")

    empty = [str(run) for _, _, run in run_dirs
             if not any(p.is_file() for p in (run / "outputs").rglob("*"))]
    if empty:
        print("These runs left nothing in outputs/. Run them again, or grade them as failed:")
        print("\n".join(empty))

    missing = [(e, run) for e, _, run in run_dirs if not (run / "grading.json").exists()]
    if missing:
        tests = load(round_dir.parent / "tests.json")
        for eval_dir, run in missing:
            checks = tests[number(eval_dir) - 1].get("checks", [])
            save(run / "grading.json",
                 {"expectations": [{"text": c, "passed": None, "evidence": ""} for c in checks]})
        print("Made blank grading files. Fill them in as references/grading.md says, then run this again:")
        print("\n".join(str(run / "grading.json") for _, run in missing))
        return 0

    runs, unfinished = [], []
    for eval_dir, config, run in run_dirs:
        grading = load(run / "grading.json")
        checks = grading.get("expectations", [])
        if any(c.get("passed") not in (True, False) for c in checks):
            unfinished.append(str(run / "grading.json"))
            continue
        passed = sum(c["passed"] for c in checks)
        total = len(checks)
        rate = round(passed / total, 4) if total else None
        grading["summary"] = {"passed": passed, "failed": total - passed, "total": total, "pass_rate": rate}
        save(run / "grading.json", grading)
        timing = load(run / "timing.json") if (run / "timing.json").exists() else {}
        runs.append({
            "eval_id": number(eval_dir),
            "eval_name": load(run / "eval_metadata.json")["eval_name"],
            "configuration": config,
            "run_number": number(run),
            "result": {**grading["summary"],
                       "time_seconds": timing.get("total_duration_seconds"),
                       "tokens": timing.get("total_tokens")},
            "expectations": checks,
        })
    if unfinished:
        print("Set 'passed' to true or false for every check in:")
        print("\n".join(unfinished))
        return 1

    summary = {}
    for config in ORDER:
        results = [r["result"] for r in runs if r["configuration"] == config]
        if results:
            summary[config] = {}
            for field in ("pass_rate", "time_seconds", "tokens"):
                values = [r[field] for r in results if r[field] is not None]
                if values:
                    summary[config][field] = stats(values)
    configs = list(summary)
    delta = {}
    if len(configs) == 2:
        a, b = (summary[c] for c in configs)
        for field, form in (("pass_rate", "{:+.2f}"), ("time_seconds", "{:+.1f}"), ("tokens", "{:+.0f}")):
            if field in a and field in b:
                delta[field] = form.format(a[field]["mean"] - b[field]["mean"])
    summary["delta"] = delta

    skills = [p for p in (round_dir.parent / f"{round_dir.name}-skills" / "new").glob("*") if p.is_dir()]
    skill_name = skills[0].name if skills else round_dir.parent.name
    save(round_dir / "benchmark.json", {
        "metadata": {
            "skill_name": skill_name,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": sorted({r["eval_id"] for r in runs}),
            "runs_per_configuration": max(r["run_number"] for r in runs),
        },
        "runs": runs,
        "run_summary": summary,
        "notes": [],
    })

    def label(config):
        return config.replace("_", " ")

    def cell(config, field):
        value = summary[config].get(field)
        if not value:
            return "not recorded" if field != "pass_rate" else "no checks"
        return f"{value['mean'] * 100:.0f}%" if field == "pass_rate" else f"{value['mean']:.0f}"

    lines = [f"# {skill_name}, {round_dir.name}", "",
             "| | " + " | ".join(label(c) for c in configs) + " |",
             "| --- |" + " --- |" * len(configs)]
    for field, title in (("pass_rate", "Checks passed"), ("time_seconds", "Seconds"), ("tokens", "Tokens")):
        lines.append(f"| {title} | " + " | ".join(cell(c, field) for c in configs) + " |")
    lines += ["", "| Test | Check | " + " | ".join(label(c) for c in configs) + " |",
              "| --- | --- |" + " --- |" * len(configs)]
    seen = []
    for run in runs:
        for check in run["expectations"]:
            if (run["eval_id"], check["text"]) not in seen:
                seen.append((run["eval_id"], check["text"]))
    for eval_id, text in seen:
        cells = []
        for config in configs:
            marks = [c["passed"] for r in runs if r["eval_id"] == eval_id and r["configuration"] == config
                     for c in r["expectations"] if c["text"] == text]
            cells.append(f"{sum(marks)} of {len(marks)}")
        lines.append(f"| {eval_id} | {text.replace('|', '/')} | " + " | ".join(cells) + " |")
    report = "\n".join(lines) + "\n"
    (round_dir / "benchmark.md").write_text(report, encoding="utf-8")
    print(report)
    print(f"Saved in {round_dir / 'benchmark.md'}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
