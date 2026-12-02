#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: bash run.sh REPO ABSOLUTE_VENV_PYTHON PATCH_REVISION" >&2
    exit 2
fi

repo=$(realpath "$1")
python="$2"
head_revision=$(git -C "$repo" rev-parse "$3")
base_revision=ff2546d58fae1ad3c2294273328bdc8d44a4225b
cd -- "$(dirname -- "$0")"

for version in before after; do
    revision="$base_revision"
    if [[ "$version" == after ]]; then
        revision="$head_revision"
    fi
    snapshot=$(mktemp -d)
    git -C "$repo" archive "$revision" open_instruct | tar -x -C "$snapshot"
    for verdict in unequal equal; do
        flags=()
        if [[ "$verdict" == equal ]]; then
            flags+=(--forward-equal)
        fi
        env -u OPEN_INSTRUCT_MATH_VERIFIER_PYTHONPATH PYTHONPATH="$snapshot" \
            "$python" count_requests.py train.jsonl "$revision" "${flags[@]}" \
            > "${version}-${verdict}.jsonl" 2> "${version}-${verdict}.log"
    done
done
"$python" summarize_requests.py before-unequal.jsonl after-unequal.jsonl before-equal.jsonl after-equal.jsonl
