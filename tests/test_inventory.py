"""Check the migration against the independently captured legacy inventory."""
from hashlib import sha256
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / "tests/legacy.json").read_text())


def read(path):
    return yaml.safe_load((ROOT / path).read_text())


def test_mapping():
    catalog = read("catalog.yaml")
    pairs = set()
    for name, row in catalog["entries"].items():
        family = ROOT / row["path"]
        assert read(family / "function.yaml")["name"] == name
        if row.get("kind") == "service":
            assert name == "warm-echo" and (family / "deploy.yaml").is_file()
            continue
        for manifest in family.glob("*/deploy.yaml"):
            pairs.add((name, manifest.parent.name))
    expected = {(v["family"], v["sdk"]) for k, v in BASELINE.items() if k.startswith("functions/")}
    assert pairs == expected and len(pairs) == 42
    assert ("word-stats", "java-lite") in pairs
    assert "word-stats-lite" not in catalog["entries"]


def test_preserve():
    for src, row in BASELINE.items():
        dest = ROOT / row["dest"]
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
    locations = {}
    for src, row in BASELINE.items():
        impl = ROOT / row["dest"]
        for filename, digest in row["payloads"].items():
            own = impl / "payloads" / filename
            shared = impl.parent / "payloads" / filename
            actual = own if own.exists() else shared
            assert sha256(actual.read_bytes()).hexdigest() == digest, src
            locations.setdefault((row["family"], filename, digest), set()).add(actual)
    assert locations and all(len(paths) == 1 for paths in locations.values())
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
