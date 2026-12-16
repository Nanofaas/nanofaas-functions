"""Build the three v3 selections and verify the reports against running images."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from prepare import ROOT, read, require

sys.path.insert(0, str(ROOT / "functions/contract-tests"))
from images import docker, invoke, check_case  # noqa: E402

VARIANTS = ["one-shot-" + name for name in ("arithmetic", "sort", "memory", "matrix", "mixed")]
EXPECTED = {
    "words": [("function", "word-stats", sdk) for sdk in ("java-lite", "python")],
    "warm-echo": [("service", "warm-echo", "java")],
    "one-shot": [("function", name, "rust") for name in VARIANTS],
}


def verify(recipe):
    items = read(ROOT / "build/recipes" / recipe / "distribution.json")["components"]
    actual = [(c["kind"], c["name"], c["sdk"]) for c in items]
    require(sorted(actual) == sorted(EXPECTED[recipe]), f"Unexpected selection {actual}")
    binaries = set()
    for item in items:
        name, sdk = item["name"], item["sdk"]
        path = ROOT / read(ROOT / "catalog.yaml")["entries"][name]["path"]
        deploy = read((path if item["kind"] == "service" else path / sdk) / "deploy.yaml")
        pin = deploy["sdkSource"]
        observed = item["sdkSource"]
        for key, field in (("rev", "revision"), ("git", "origin"), ("version", "version")):
            require(pin[key] == observed[field], f"{name}/{sdk}: mismatched SDK {field}")
        image = item["image"]
        reference = image["reference"]
        require(image["status"] == "built" and docker("image", "inspect", "-f", "{{.Id}}", reference)
                == image["id"], f"Wrong image for {name}/{sdk}")
        with ExitStack() as cleanup:
            container = docker("create", "-p", "127.0.0.1::8080", image["id"])
            cleanup.callback(docker, "rm", "-f", container)
            docker("start", container)
            port = int(docker("port", container, "8080/tcp").rsplit(":", 1)[1])
            if recipe == "warm-echo":
                cases = [{"input": {"value": "warm"}, "expected": {"value": "warm"}}]
            elif recipe == "words":
                cases = read(path / "tests/correctness.json")["cases"]
            else:
                require(item["functionHandler"] == deploy["env"]["FUNCTION_HANDLER"] == name,
                        f"Handler mismatch for {name}")
                with tempfile.TemporaryDirectory() as work:
                    binary = Path(work) / "one-shot-workload"
                    docker("cp", container + ":/app/one-shot-workload", str(binary))
                    binaries.add(sha256(binary.read_bytes()).hexdigest())
                vectors = read(ROOT / "functions/one-shot-workload/rust/tests/vectors.json")
                cases = [v for v in vectors if v["function"] == name]
            require(cases, f"No contract cases for {name}")
            for case in cases:
                payload = json.dumps({"input": case["input"]})
                check_case(case, *invoke(port, payload, time.monotonic() + 60))
            print(f"PASS {name}/{sdk}: {len(cases)} HTTP cases", flush=True)
    if recipe == "one-shot":
        require(len(binaries) == 1, "Expected a single binary for all five variants")
        print("Shared binary SHA-256", binaries.pop())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipes", nargs="*")
    parser.add_argument("--verify-only", action="store_true", help="Check builds already present on this host")
    args = parser.parse_args()
    for recipe in args.recipes or EXPECTED:
        require(recipe in EXPECTED, f"Unknown recipe {recipe}")
        if args.verify_only:
            verify(recipe)
            continue
        tag = "contract-" + uuid4().hex
        try:
            subprocess.run(["./gradlew", "assembleRecipe", f"-Precipe=recipes/{recipe}.yaml",
                            f"-PrecipeTag={tag}"], cwd=ROOT, check=True)
            verify(recipe)
        finally:
            # Remove only images tagged by this run, even after a failed build.
            refs = docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}",
                          "--filter", f"reference=localhost:5000/nanofaas/{recipe}/*:{tag}").splitlines()
            for ref in refs:
                if ref.endswith(":" + tag):
                    docker("image", "rm", ref)


if __name__ == "__main__":
    main()
