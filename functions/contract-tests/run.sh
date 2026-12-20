#!/usr/bin/env bash
# Verify selected consumers only. Do not run SDK or control-plane test suites.
set -euo pipefail
cd "$(dirname "$0")/../.."
export GOWORK=off
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/build/cargo-target}"
mode=full
case "${1:-}" in
    --jvm|--unit-only) mode=$1; shift ;;
esac
projects=()
if [[ $# -eq 0 ]]; then
    for sdk in java-lite python javascript go bash rust java; do
        for family in word-stats json-transform roman-numeral qr-code; do
            if [[ "$family/$sdk" != qr-code/java-lite ]]; then projects+=("$family/$sdk"); fi
        done
    done
else
    projects=("$@")
fi

python3 scripts/prepare.py "${projects[@]}"
for project in "${projects[@]}"; do
    echo "Testing $project"
    family=${project%/*}
    sdk=${project#*/}
    (
        cd "functions/$project"
        case "$sdk" in
            java|java-lite)
                ./gradlew --max-workers=2 test build
                if [[ "$mode" == full && "$project" == word-stats/java ]]; then
                    ./gradlew --max-workers=2 -PnanofaasRecipeBuildMode=native processAot processTestAot
                fi
                ;;
            python) uv sync --locked && uv run --locked python -m pytest -q ;;
            go) go test -mod=readonly ./... ;;
            rust) cargo test --locked ;;
            javascript) npm ci && npm test ;;
            bash)
                # The only Bash test runs jq against raw responses inside the image.
                if [[ "$mode" == --unit-only ]]; then echo "Bash requires image tests" >&2; exit 2; fi
                ;;
            *) exit 2 ;;
        esac
    )
    if [[ "$mode" != --unit-only ]]; then
        python3 functions/contract-tests/images.py "$family" "$sdk"
    fi
done
echo "Passed ${#projects[@]} consumer checks ($mode)."
