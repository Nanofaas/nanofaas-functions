import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def recipe(name):
    data = yaml.safe_load((ROOT / "recipes" / (name + ".yaml")).read_text())
    assert data["schemaVersion"] == 3 and data["name"] == name
    assert "controlPlane" not in data and "cli" not in data
    return data


def test_words():
    data = recipe("words")
    assert "services" not in data
    assert sorted((c["name"], c["sdk"]) for c in data["functions"]) == [
        ("word-stats", "java-lite"), ("word-stats", "python")]
    assert next(c for c in data["functions"] if c["sdk"] == "java-lite")["build"]["mode"] == "jvm"


def test_service():
    data = recipe("warm-echo")
    assert "functions" not in data
    assert [(c["name"], c["sdk"]) for c in data["services"]] == [("warm-echo", "java")]


def test_handlers():
    data = recipe("one-shot")
    contexts = set()
    handlers = set()
    for entry in data["functions"]:
        assert entry["sdk"] == "rust"
        project = ROOT / "functions" / entry["name"] / entry["sdk"]
        deploy = json.loads((project / "deploy.yaml").read_text())
        assert deploy["env"]["FUNCTION_HANDLER"] == entry["name"]
        assert deploy["buildFrom"] == "one-shot-workload"
        handlers.add(deploy["env"]["FUNCTION_HANDLER"])
        contexts.add((project / deploy["x-cli"]["build"]["context"]).resolve(strict=True))
    assert len(handlers) == len(data["functions"]) == 5
    assert contexts == {ROOT / "functions/one-shot-workload/rust"}


def test_single_repo():
    family = ROOT / "functions/word-stats"
    assert json.loads((family / "function.yaml").read_text())["version"]
    assert all((family / sdk / "gradlew").is_file() for sdk in ("java", "java-lite"))
