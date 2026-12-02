"""Count MILES judge dispatch with real symbolic matching and offline verdicts."""

import argparse
import asyncio
from collections import Counter
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
from types import SimpleNamespace
from unittest.mock import Mock, patch

from open_instruct.miles.rewards import general_judge, judging, math_with_judge


NAME = "math_with_judge"
MATH_SPAN = re.compile(
    r"\\\((?P<inline>.*?)\\\)|\\\[(?P<display>.*?)\\\]|\$\$(?P<double>.*?)\$\$|\$(?P<single>[^$]+)\$",
    re.DOTALL,
)
SEED = "open-instruct-2360-v1"
ISSUE_ID = "ef138a43-0bbf-46de-8c22-b6c93e29c0a9"


def matched_body(match):
    return next(group for group in match.groups() if group is not None).strip()


def cases(rows, size):
    eligible = [row for row in rows if row["expected_answer"].strip()]
    eligible.sort(key=lambda row: hashlib.sha256((SEED + row["uuid"]).encode()).digest())
    for row in eligible[:size]:
        reference = row["expected_answer"].strip()
        fragment = MATH_SPAN.search(reference)
        whole = fragment and fragment.span() == (0, len(reference))
        candidate = matched_body(fragment) if whole else reference
        yield "complete_gold_copy", row["uuid"], candidate, reference, row["question"]
        if fragment and not whole:
            yield "first_math_span", row["uuid"], matched_body(fragment), reference, row["question"]

    issue = next(row for row in eligible if row["uuid"] == ISSUE_ID)
    yield "issue", ISSUE_ID, "M", issue["expected_answer"], issue["question"]
    yield "equivalent_numeric", "control", r"\frac{1}{2}", "0.5", "What is half of one?"
    yield "wrong_numeric", "control", "3", "4", "What is 2 + 2?"
    yield "unboxed", "control", "", "4", "What is 2 + 2?"


async def run(args):
    data = args.dataset.read_bytes()
    rows = [json.loads(line) for line in data.split(b"\n") if line.strip()]
    work = list(cases(rows, args.size))
    print(json.dumps({
        "revision": args.revision,
        "python": platform.python_version(),
        "math_verify": importlib.metadata.version("math-verify"),
        "dataset_sha256": hashlib.sha256(data).hexdigest(),
        "dataset_rows": len(rows),
        "eligible_references": sum(bool(row["expected_answer"].strip()) for row in rows),
        "fields": sorted({tuple(sorted(row)) for row in rows}),
        "prompt_roles": sorted({msg["role"] for row in rows for msg in row["responses_create_params"]["input"]}),
        "sample_seed": SEED,
        "cases": Counter(kind for kind, *_ in work),
        "stub_forward_equal": args.forward_equal,
    }), flush=True)
    settings = {
        "judges": {"general": {"mode": "external", "model": "judge", "endpoint": "http://judge.invalid/v1"}},
        "rubrics": {NAME: {"profile": math_with_judge.PROFILE, "temperature": 0.2, "max_response_tokens": 2048}},
        "judging": {"bindings": {NAME: {"judge": "general", "rubric": NAME}}},
    }
    registry = {judging.REGISTRY_ENV: json.dumps(judging.registry(judging.parse(settings)))}
    result_text = "[[A=B]]" if args.forward_equal else "[[A!=B]]"
    transport = Mock(return_value=result_text)
    lock = asyncio.Semaphore(args.parallel)

    async def grade(kind, uuid, candidate, reference, question):
        async with lock:
            sample = SimpleNamespace(
                response=rf"\boxed{{{candidate}}}" if candidate else "No final box.",
                metadata={"judge_query": question},
            )
            target = {"kind": math_with_judge.KIND, "question": question, "answer": reference}
            reward = await general_judge.general_judge_score(
                SimpleNamespace(llm_judge_failure_policy="raise"), sample, name=NAME, target=target
            )
            diagnostics = sample.metadata["verifier_diagnostics"][NAME]
            assert diagnostics["judge_attempts"] == diagnostics["judge_calls"]
            assert diagnostics["status"] == "ok", diagnostics
            event = {
                "kind": kind,
                "uuid": uuid,
                "candidate_present": bool(candidate),
                "verdict": diagnostics["verdict"],
                "library_reward": diagnostics["library_reward"],
                "reward": reward,
                "calls": diagnostics["judge_calls"],
                "timeouts": diagnostics["symbolic_timeouts"],
                "symbolic_status": diagnostics["symbolic_status"],
            }
            assert diagnostics["judge_called"] == bool(event["calls"]), event
            return event

    with patch.dict(os.environ, registry), patch.object(general_judge, "_request", transport):
        events = await asyncio.gather(*(grade(*case) for case in work))
    assert transport.call_count == sum(event["calls"] for event in events)
    for event in events:
        print(json.dumps(event))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--parallel", type=int, default=8)
    parser.add_argument("--forward-equal", action="store_true")
    asyncio.run(run(parser.parse_args()))
