"""Select PR checks from changed paths. Pushes run the complete catalog."""

import os
from pathlib import Path
import subprocess

import yaml

from scripts.prepare import REFERENCE, ROOT


PROJECTS = {f"{p.parent.parent.name}/{p.parent.name}": p.parent.relative_to(ROOT)
            for p in ROOT.glob("functions/*/*/deploy.yaml")}
PROJECTS["warm-echo/java"] = Path("services/java/warm-echo")
CONTRACTS = set(REFERENCE) | {"qr-code"}
WORKLOAD = "one-shot-workload/rust"


def select(changes):
    recipes = {p.stem: p for p in (ROOT / "recipes").glob("*.yaml")}
    full = set(PROJECTS), set(recipes), True
    if changes is None:
        return full
    pairs, selected_recipes = set(), set()
    for change in changes:
        path = Path(change)
        if path in (Path("README.md"), Path("MIGRATION.md")) or path.parts[0] == "docs":
            continue
        if path.parent == Path("recipes") and path.stem in recipes:
            selected_recipes.add(path.stem)
            continue
        matches = {pair for pair, project in PROJECTS.items() if path.is_relative_to(project)}
        if not matches and path.parts[0] == "functions":
            # Family-level fixtures, payloads and metadata are shared by all implementations.
            matches = {pair for pair, project in PROJECTS.items() if path.is_relative_to(project.parent)}
        if not matches:
            return full
        pairs.update(matches)

    if any(pair.startswith("one-shot-") for pair in pairs):
        pairs.update(pair for pair in PROJECTS if pair.startswith("one-shot-"))
    for name, file in recipes.items():
        spec = yaml.safe_load(file.read_text())
        components = spec.get("functions", []) + spec.get("services", [])
        if any(f"{item['name']}/{item['sdk']}" in pairs for item in components):
            selected_recipes.add(name)
    return pairs, selected_recipes, False


def checks(changes):
    pairs, recipes, full = select(changes)
    contracts = {pair for pair in pairs if pair.split("/")[0] in CONTRACTS}
    if contracts:
        yield Path("."), ["./functions/contract-tests/run.sh", *sorted(contracts)]

    # The five Rust variants are exercised by the recipe using one shared binary.
    native = sorted(pair for pair in pairs - contracts
                    if pair == WORKLOAD or not pair.startswith("one-shot-"))
    if native:
        yield Path("."), ["python3", "scripts/prepare.py", *native]
    for pair in native:
        project = PROJECTS[pair]
        sdk = pair.split("/")[1]
        if pair == "figlet/bash":
            yield project, ["bash", "-euo", "pipefail", "-c", """
                image=$(docker build --quiet .)
                echo '{"input":"test"}' | docker run --rm -i --entrypoint bash "$image" /app/handler.sh |
                    jq -e '.output | length > 0'
            """]
        elif sdk == "javascript":
            yield project, ["npm", "ci"]
            yield project, ["npm", "test"]
        else:
            yield project, {
                "java": ["./gradlew", "--max-workers=2", "test", "build"],
                "python": ["uv", "run", "--locked", "python", "-m", "pytest", "-q"],
                "rust": ["cargo", "test", "--locked"],
                "go": ["go", "test", "-mod=readonly", "./..."],
                "bash": ["bash", "test_handler.sh"],
            }[sdk]
        if pair == "warm-echo/java":
            yield Path("."), ["python3", "scripts/test-warm-echo.py"]
            yield project, ["./gradlew", "--max-workers=2", "-PnanofaasRecipeBuildMode=native",
                            "processAot", "processTestAot"]
    if recipes:
        yield Path("."), ["python3", "scripts/test-recipes.py", *sorted(recipes)]
    if full:
        yield Path("."), ["python3", "scripts/test-sources.py"]


if __name__ == "__main__":
    base = os.environ.get("PR_BASE")
    changes = None
    if base:
        diff = subprocess.check_output(
            ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"], cwd=ROOT, text=True)
        changes = diff.split("\0")[:-1]
    for directory, command in checks(changes):
        print(f"[{directory}]", *command, flush=True)
        subprocess.run(command, cwd=ROOT / directory, check=True)
