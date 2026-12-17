"""Build prepared function images and check their shared HTTP contracts."""

import argparse
import base64
import json
import struct
import subprocess
import time
from contextlib import ExitStack
from http.client import HTTPConnection
from pathlib import Path
from uuid import uuid4

FUNCTIONS = Path(__file__).resolve().parents[1]


def docker(*args, stdin=None):
    return subprocess.check_output(["docker", *args], input=stdin, text=True).strip()


def same_json(actual, expected):
    """JSON booleans differ from numbers, even though Python considers True == 1."""
    if isinstance(actual, dict) and isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            same_json(value, expected[key]) for key, value in actual.items()
        )
    if isinstance(actual, list) and isinstance(expected, list):
        return len(actual) == len(expected) and all(
            same_json(a, b) for a, b in zip(actual, expected)
        )
    return actual == expected and isinstance(actual, bool) == isinstance(expected, bool)


def check_png(encoded, size):
    png = base64.b64decode(encoded, validate=True)
    if not png.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR") or not png.endswith(b"IEND\xaeB`\x82"):
        raise ValueError("invalid or truncated PNG")
    dimensions = struct.unpack_from(">II", png, 16)
    if dimensions != (size, size):
        raise ValueError(f"PNG dimensions {dimensions}, expected {size}x{size}")


def check_case(case, status, headers, body):
    expected = case.get("expectedStatusCode", 200)
    if status != expected:
        raise ValueError(f"expected HTTP {expected}, got {status} with {body!r}")
    if "expected" in case:
        if not same_json(body, case["expected"]):
            raise ValueError(f"expected {case['expected']!r}, got {body!r}")
    else:
        if (headers.get("Content-Type", "").split(";")[0] != "image/png"
                or headers.get("X-NanoFaaS-Encoding") != "base64"):
            raise ValueError(f"expected a base64 PNG, got headers {headers}")
        check_png(body, case["input"].get("size", 256))


def invoke(port, payload, deadline):
    while True:
        connection = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            connection.request("POST", "/invoke", payload, {
                "Content-Type": "application/json", "X-Execution-Id": str(uuid4())
            })
            response = connection.getresponse()
            return response.status, response.headers, json.loads(response.read())
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)
        finally:
            connection.close()


def check_bash(container, case, payload):
    """Check raw handler output separately, before the watchdog unwraps it."""
    raw = json.loads(docker("exec", "-i", container, "bash", "/app/handler.sh", stdin=payload))
    predicate = """
        if $case | has("expectedStatusCode") then
            .__nanofaas_envelope__ == true and .statusCode == $case.expectedStatusCode and
            (if $case | has("expected") then .output == $case.expected
             else .headers["Content-Type"] == "image/png" and .encoding == "base64" end)
        else . == $case.expected end
    """
    result = subprocess.run(
        ["jq", "-e", "--argjson", "case", json.dumps(case), predicate],
        input=json.dumps(raw), text=True, stdout=subprocess.DEVNULL,
    )
    if result.returncode:
        raise ValueError(f"unexpected raw Bash response {raw!r}")
    if "expected" not in case:
        check_png(raw["output"], case["input"].get("size", 256))


def check_lite_classpath(lib, version):
    for name in ("sdk-java-lite", "handler-api", "invocation-api", "logging-runtime"):
        jars = sorted(path.name for path in lib.glob(f"{name}-*.jar"))
        if jars != [f"{name}-{version}.jar"]:
            raise ValueError(f"expected only {name}-{version}.jar in {lib}, found {jars}")


def check_image(family, sdk):
    project = FUNCTIONS / family / sdk
    image = f"nanofaas-contract:{uuid4().hex}"
    step = "fixtures"
    try:
        cases = json.loads((project.parent / "tests/correctness.json").read_text())["cases"]
        if not cases:
            raise ValueError("empty correctness corpus")
        if family == "word-stats":
            runtime = json.loads((project.parent / "tests/runtime-contract.json").read_text())
            if runtime["contract"] != "word-stats-runtime-v1" or not runtime["cases"]:
                raise ValueError("missing word-stats runtime contract")
            cases.extend(case for case in runtime["cases"] if case not in cases)
        if sdk == "java-lite":
            step = "packaged SDK"
            version = json.loads((project / "deploy.yaml").read_text())["sdkSource"]["version"]
            check_lite_classpath(project / f"build/install/{family}-lite/lib", version)
        with ExitStack() as cleanup:
            step = "build"
            result = subprocess.run(["docker", "build", "-t", image, project],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if result.returncode:
                raise RuntimeError(result.stdout)
            cleanup.callback(docker, "image", "rm", image)
            step = "startup"
            container = docker("create", "-p", "127.0.0.1::8080", image)
            cleanup.callback(docker, "rm", "-f", container)
            docker("start", container)
            port = int(docker("port", container, "8080/tcp").rsplit(":", 1)[1])
            deadline = time.monotonic() + 60
            for case in cases:
                step = case["name"]
                payload = json.dumps({"input": case["input"]})
                check_case(case, *invoke(port, payload, deadline))
                deadline = 0  # Retry only during startup.
                if sdk == "bash":
                    check_bash(container, case, payload)
    except Exception as error:
        raise RuntimeError(f"{family}/{sdk} [{step}] {error}") from error
    print(f"{family}/{sdk} passed {len(cases)} cases", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", metavar="FAMILY SDK", nargs="+")
    pairs = parser.parse_args().pairs
    if len(pairs) % 2:
        parser.error("provide a family and SDK for each image")
    for family, sdk in zip(pairs[::2], pairs[1::2]):
        check_image(family, sdk)


if __name__ == "__main__":
    main()
