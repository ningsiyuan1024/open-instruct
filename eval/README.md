# Offline judge request counts for Open Instruct #2360

The fixed [Nemotron-RL-Math-v2 snapshot](https://huggingface.co/datasets/nvidia/Nemotron-RL-Math-v2/resolve/804418c1d4eceeaa453d895954887c0975e79121/data/train.jsonl) contains 7,732 unique row IDs and 3,748 nonempty reference answers. The two observed row schemas differ only by `_hf_question_placeholder`. Neither schema has a completion field. All 7,732 messages under `responses_create_params.input` have role `user`. The base Git tree has generation fixtures for other tasks. Its documentation describes opt-in rollout artifacts under `output.root/rollouts`, and the checkout contains no matching captured rollout pairs for this dataset. [Rollout capture configuration](https://github.com/allenai/open-instruct/blob/ff2546d58fae1ad3c2294273328bdc8d44a4225b/docs/miles/configuration-intro.md#rollout-capture)

The script selects 512 rows with nonempty references by sorting the SHA-256 of a fixed seed and each row's UUID. Each complete-copy input boxes the reference text, with one enclosing math delimiter pair removed when a single math span fills the reference. A second input boxes the first delimited math span when that span covers only part of the reference. Both sets contain constructed responses. The complete-copy set measures whether the fast path survives for copies and the first-span set checks what happens to partial matches. The first-span set can include semantically sufficient answers. These cohorts provide no estimate of their incidence in live rollouts.

Each of four passes runs the production `general_judge_score` entry point with the `nvidia/math-with-judge-v1` binding and the real subprocess Math-Verify worker. The replacement `_request` counts transport invocations and returns a fixed verdict. One pass per revision says unequal in the forward order and the other says equal in both orders. The comparator checks the MILES diagnostics against the transport count, confirms that reward routes respond to the fixed verdicts, and excludes any row with a symbolic worker error or timeout in any pass. The experiment measures request counts. It does not produce judge accuracy, retry-frequency, token, billing, or throughput estimates.

## Results

All 20 previously accepted first-span candidates reached the judge after the patch. All 501 complete-reference copies that completed without a symbolic timeout kept the symbolic fast path.

| Constructed response | Compared | Excluded for symbolic timeouts | Newly sent to judge | Requests with forward unequal | Requests with forward equal |
| --- | ---: | ---: | ---: | ---: | ---: |
| Complete reference copy | 501 | 11 | 0 | 0 → 0 | 0 → 0 |
| First span from a multi-part reference | 106 | 1 | 20 | 85 → 105 | 170 → 210 |
| #2360 reproduction | 1 | 0 | 1 | 0 → 1 | 0 → 2 |
| Equivalent numeric control | 1 | 0 | 0 | 0 → 0 | 0 → 0 |
| Wrong numeric control | 1 | 0 | 0 | 1 → 1 | 2 → 2 |
| Missing box control | 1 | 0 | 0 | 0 → 0 | 0 → 0 |

One first-span pair already had no extractable box and remained in that route. The comparator observed no worker errors or judge retries. Every compared sample kept its raw Math-Verify score across both revisions and both verdict settings. [Paired counts](summary.txt)

Each newly routed response adds one attempt when the forward judge says unequal and two when it says equal, before retries. The production wrapper allows up to three attempts in each reached order. The transport count excludes the optional managed judge tokenizer preflight inside each attempt. [Judge dispatch and transport](https://github.com/allenai/open-instruct/blob/ff2546d58fae1ad3c2294273328bdc8d44a4225b/open_instruct/miles/rewards/general_judge.py#L246)

The logs record Python 3.12.16 and Math-Verify 0.9.0. Both variants ran from Git archives. The baseline is `ff2546d58fae1ad3c2294273328bdc8d44a4225b`. The patch is `276bac72bb5e705d3bac0f1be0c6e25c42b71073`. The two functional files in the patch archive match the SHA-256 digests of their Git blob contents. [Patched source hashes](patched-source.sha256)

## Rerun on Linux

Use a Python 3.12 environment with the dependencies in [requirements-repro.txt](../requirements-repro.txt). Put the pinned snapshot at `train.jsonl` in this directory. Its SHA-256 is `2d79822d5361e1390dc910e144a6af07efa4def0d82a1a4f87ce64f68670f1ad`. Run from this directory with an absolute interpreter path and a repository containing both commits.

```bash
bash run.sh /path/to/open-instruct /path/to/venv/bin/python PATCH_REVISION
```

The script archives each revision before running it. It writes the per-row JSONL and stderr logs, and prints the pairing summary. The exclusion count can vary with symbolic parsing timeouts. No judge service is contacted.
