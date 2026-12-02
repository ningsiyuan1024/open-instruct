"""Pair per-row evidence across revisions and fixed judge verdicts."""

import argparse
from collections import Counter
import json
from pathlib import Path


def read(path):
    with path.open(encoding="utf-8") as source:
        metadata = json.loads(next(source))
        events = [json.loads(line) for line in source]
    assert Counter(event["kind"] for event in events) == metadata["cases"], path
    paired = {(event["kind"], event["uuid"]): event for event in events}
    assert len(paired) == len(events), path
    return metadata, paired


def compare(paths):
    runs = [read(path) for path in paths]
    before_no_run, after_no_run, before_yes_run, after_yes_run = (header for header, _ in runs)
    assert before_no_run["revision"] == before_yes_run["revision"]
    assert after_no_run["revision"] == after_yes_run["revision"]
    assert [header["stub_forward_equal"] for header, _ in runs] == [False, False, True, True]
    baseline = runs[0][1]
    for header, events in runs:
        for field in ("dataset_sha256", "sample_seed", "python", "math_verify"):
            assert header[field] == before_no_run[field], field
        assert events.keys() == baseline.keys()
    totals = {kind: Counter() for kind, _ in baseline}
    for key in baseline:
        before_no, after_no, before_yes, after_yes = (events[key] for _, events in runs)
        total = totals[key[0]]
        total["cases"] += 1
        if any(
            e["symbolic_status"] not in (None, "ok") or e["timeouts"]
            for e in (before_no, after_no, before_yes, after_yes)
        ):
            total["symbolic_timeout_or_error"] += 1
            continue
        assert len({e["library_reward"] for e in (before_no, after_no, before_yes, after_yes)}) == 1, key
        assert before_yes["calls"] == 2 * before_no["calls"], key
        assert after_yes["calls"] == 2 * after_no["calls"], key
        delta = after_no["calls"] - before_no["calls"]
        assert delta in (0, 1), key
        if delta:
            assert before_no["verdict"] == "symbolic_match", key
            assert after_no["verdict"] == "judge_not_equal_forward", key
            assert after_yes["verdict"] == "judge_equal", key
        total["no_boxed_answer"] += before_no["verdict"] == "no_boxed_answer"
        total["baseline_symbolic_matches"] += before_no["verdict"] == "symbolic_match"
        total["newly_sent_to_judge"] += delta
        total["before_requests_forward_unequal"] += before_no["calls"]
        total["after_requests_forward_unequal"] += after_no["calls"]
        total["before_requests_forward_equal"] += before_yes["calls"]
        total["after_requests_forward_equal"] += after_yes["calls"]
    for kind, counts in totals.items():
        print(kind, json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_forward_unequal", type=Path)
    parser.add_argument("head_forward_unequal", type=Path)
    parser.add_argument("base_forward_equal", type=Path)
    parser.add_argument("head_forward_equal", type=Path)
    compare(vars(parser.parse_args()).values())
