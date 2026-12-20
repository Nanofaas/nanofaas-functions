"""Check the catalog against the committed deployment and payload inventory."""
from hashlib import sha256
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / "tests/inventory.json").read_text())


def read(path):
    return yaml.safe_load((ROOT / path).read_text())


def test_mapping():
    catalog = read("catalog.yaml")
    paths = set()
    for name, row in catalog["entries"].items():
        family = ROOT / row["path"]
        assert read(family / "function.yaml")["name"] == name
        if row.get("kind") == "service":
            assert name == "warm-echo" and (family / "deploy.yaml").is_file()
            paths.add(row["path"])
        else:
            assert row["path"] == f"functions/{name}"
            manifests = list(family.glob("*/deploy.yaml"))
            assert manifests, name
            paths.update(str(p.parent.relative_to(ROOT)) for p in manifests)
    assert paths == set(BASELINE["implementations"]) and len(paths) == 43
    assert "functions/word-stats/java-lite" in paths


def test_preserve():
    for src, row in BASELINE["implementations"].items():
        dest = ROOT / src
        manifest = read(dest / "deploy.yaml")
        for key, value in row["fields"].items():
            assert manifest[key] == value, (src, key)
        assert manifest["catalog"]["runtime"] == row["runtime"]
        assert manifest["executionMode"] == "DEPLOYMENT"
        build = manifest["x-cli"]["build"]
        if src.startswith("services/"):
            assert (dest / "build.gradle").is_file()
        else:
            assert (dest / build["context"] / build["dockerfile"]).is_file(), src
        for key, value in row["flags"].items():
            assert build[key] == value, (src, key)


def test_payloads():
    actual = {
        str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
        for pattern in ("*/payloads/*.json", "*/*/payloads/*.json")
        for path in (ROOT / "functions").glob(pattern)
    }
    assert actual == BASELINE["payloads"]
    for name in ("word-stats", "roman-numeral", "json-transform", "qr-code"):
        assert (ROOT / "functions" / name / "tests/correctness.json").is_file()


def test_envelope_examples_have_unique_catalog_function_names():
    for family in ("qr-code", "roman-numeral"):
        names = set()
        for path in (ROOT / "functions" / family).glob("*/deploy.yaml"):
            manifest = read(path)
            name = manifest["name"]
            assert name not in names, (family, name)
            names.add(name)
            assert manifest["catalog"]["defaultPayload"] == f"{family}-sample.json"
        for runtime in ("exec", "go", "java", "javascript", "python", "rust"):
            assert f"{family}-{runtime}" in names
