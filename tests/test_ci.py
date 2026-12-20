"""Check which native builds, image contracts and recipes a change selects."""
import json
from pathlib import Path
import subprocess

import pytest

from scripts import ci


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = json.loads((ROOT / "tests/inventory.json").read_text())["implementations"]


@pytest.mark.parametrize("path", INVENTORY)
def test_implementation_change(path):
    kind, first, second = path.split("/")
    pair = f"{first}/{second}" if kind == "functions" else f"{second}/{first}"
    selected, recipes, full = ci.select([path + "/deploy.yaml"])
    assert not full
    if pair.startswith("one-shot-"):
        assert "one-shot-workload/rust" in selected and pair in selected
        assert recipes == {"one-shot"}
    else:
        assert selected == {pair}
        if pair == "warm-echo/java":
            assert recipes == {"warm-echo"}
        elif pair in {"word-stats/python", "word-stats/java-lite"}:
            assert recipes == {"words"}
        else:
            assert not recipes


def test_family_fixture_and_unrelated_implementation():
    pairs, recipes, full = ci.select(["functions/word-stats/tests/correctness.json",
                                      "functions/qr-code/go/main.go"])
    assert pairs == {"word-stats/" + sdk for sdk in
                     ("java", "java-lite", "python", "rust", "go", "javascript", "bash")} | {"qr-code/go"}
    assert recipes == {"words"} and not full


def test_recipe_only_and_docs_only():
    assert ci.select(["recipes/warm-echo.yaml"]) == (set(), {"warm-echo"}, False)
    assert ci.select(["README.md"]) == (set(), set(), False)


def test_changed_paths_handles_missing_history_and_both_owners_of_rename(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.org",
                        *args], cwd=tmp_path, check=True)

    git("init", "-q")
    old = "functions/qr-code/go/old name.go"
    new = "functions/word-stats/go/new\nname.go"
    for path in (old, new):
        (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / old).write_text("package main\n")
    git("add", ".")
    git("commit", "-qm", "base")
    git("mv", old, new)
    git("commit", "-qm", "move")
    paths = ci.changed_paths("HEAD^", tmp_path)
    assert set(paths) == {old, new}
    assert ci.select(paths) == ({"qr-code/go", "word-stats/go"}, set(), False)
    for base in (None, "", "missing", "HEAD"):
        assert ci.select(ci.changed_paths(base, tmp_path)) == ci.select(None)


@pytest.mark.parametrize("changes", [None, [], ["docs/example.yaml"], ["recipes/words.sh"],
                                     ["catalog.yaml"], [".nanofaas/sdk"],
                                     ["scripts/prepare.py"], ["functions/contract-tests/images.py"]])
def test_full_checks(changes):
    pairs, recipes, full = ci.select(changes)
    assert full and len(pairs) == 43
    assert recipes == {"warm-echo", "words", "one-shot"}
    commands = list(ci.checks(changes))
    contracts, = [args for _, args in commands if args[0] == "./functions/contract-tests/run.sh"]
    reference = {f"{family}/{sdk}" for family in ("word-stats", "json-transform", "roman-numeral")
                 for sdk in ("java", "java-lite", "python", "javascript", "go", "rust", "bash")}
    assert reference <= set(contracts[1:])
    assert len(contracts[1:]) == len(set(contracts[1:])) == 27
    assert all(pair.split("/")[0] in {"word-stats", "json-transform", "roman-numeral", "qr-code"}
               for pair in contracts[1:])
    assert sum(args[0] == "cargo" for _, args in commands) == 1
    assert sum("scripts/test-sources.py" in args for _, args in commands) == 1


def test_selected_commands_do_not_fall_back_to_full_suites():
    assert list(ci.checks(["functions/qr-code/go/main.go"])) == [
        (Path("."), ["./functions/contract-tests/run.sh", "qr-code/go"]),
    ]
    assert list(ci.checks(["services/java/warm-echo/build.gradle"])) == [
        (Path("."), ["python3", "scripts/prepare.py", "warm-echo/java"]),
        (Path("services/java/warm-echo"), ["./gradlew", "--max-workers=2", "test", "build"]),
        (Path("."), ["python3", "scripts/test-warm-echo.py"]),
        (Path("services/java/warm-echo"), ["./gradlew", "--max-workers=2",
                                         "-PnanofaasRecipeBuildMode=native", "processAot", "processTestAot"]),
        (Path("."), ["python3", "scripts/test-recipes.py", "warm-echo"]),
    ]
    assert list(ci.checks(["README.md"])) == []


def test_node_packaging_version():
    import re
    import yaml

    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    setup, = [step["with"] for step in workflow["jobs"]["check"]["steps"]
              if step.get("uses", "").startswith("actions/setup-node@")]
    assert "node-version" not in setup
    assert setup["node-version-file"] == ".node-version"
    assert re.fullmatch(r"\d+\.\d+\.\d+", (ROOT / ".node-version").read_text().strip())


def test_release_and_plugin():
    import re
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "tags: ['v*']" in workflow
    assert "steps.scope.outputs.base" in workflow
    assert "contents: write" not in workflow and "docker push" not in workflow
    for override in ("nanofaas-gradle-plugin", "NANOFAAS_PLUGIN_DIR", "nanofaasPluginDir"):
        assert override not in workflow
    properties = (ROOT / "gradle.properties").read_text()
    assert re.search(r"^nanofaasPluginVersion=\d+\.\d+\.\d+$", properties, re.MULTILINE)
    assert "scripts.ci" in workflow and "./gradlew check" in workflow


def test_checks_are_conditioned_on_plan():
    import yaml
    steps = yaml.safe_load(Path(".github/workflows/ci.yml").read_text())["jobs"]["check"]["steps"]
    scope = next(s for s in steps if s.get("id") == "scope")
    assert "Nanofaas/.github/actions/ci-scope@" in scope["uses"]
    selected = next(s for s in steps if "python -m scripts.ci" in s.get("run", "")
                    or "python3 -m scripts.ci" in s.get("run", ""))
    assert selected["env"]["PR_BASE"] == "${{ steps.scope.outputs.base }}"
    assert selected["id"] == "verify"
    for step in steps[steps.index(scope)+1:-1]:
        assert "steps.scope.outputs.scope" in step["if"]
    assert steps[-1]["if"] == "always()"
    assert "steps.verify.outcome" in str(steps[-1])


def test_regular_shared_changes_keep_every_consumer_and_sample_images():
    commands = [args for _, args in ci.checks(["catalog.yaml"], regular=True)]
    contracts = [args for args in commands if args[0] == "./functions/contract-tests/run.sh"]
    images, units = contracts
    assert images[1] == "--jvm" and units[1] == "--unit-only"
    assert set(images[2:]).isdisjoint(units[2:])
    assert set(images[2:] + units[2:]) == {pair for pair in ci.PROJECTS
                                         if pair.split("/")[0] in ci.CONTRACTS}
    assert set(images[2:]) == {pair for pair in ci.PROJECTS if pair.startswith("word-stats/")
                               or (pair.endswith("/bash") and pair.split("/")[0] in ci.CONTRACTS)}
    assert not any("processAot" in args for args in commands)
    assert any("scripts/test-sources.py" in args for args in commands)
    assert any("scripts/test-recipes.py" in args for args in commands)


def test_regular_changes_keep_explicit_contract_images_even_with_shared_edits():
    path = "functions/roman-numeral/go/main.go"
    for changes in [[path], [path, "catalog.yaml"]]:
        checks = [args for _, args in ci.checks(changes, regular=True)]
        assert any("--jvm" in args and "roman-numeral/go" in args for args in checks)
    family = ["functions/qr-code/tests/correctness.json", "catalog.yaml"]
    images, = [args for _, args in ci.checks(family, regular=True) if "--jvm" in args]
    assert {pair for pair in ci.PROJECTS if pair.startswith("qr-code/")} <= set(images)


def test_regular_workflow_keeps_extended_checks_for_manual_runs_and_tags():
    import yaml
    workflow = yaml.load((ROOT / ".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
    assert "workflow_dispatch" in workflow["on"]
    job = workflow["jobs"]["check"]
    assert job["runs-on"] == "ubuntu-24.04"
    verify, = [step for step in job["steps"] if step.get("id") == "verify"]
    assert verify["env"]["REGULAR_CI"] == (
        "${{ github.event_name == 'pull_request' || (github.event_name == 'push' && github.ref == 'refs/heads/main') }}")
