"""Stage the pinned SDK for a selected implementation, without rewriting locks."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ("word-stats", "json-transform", "roman-numeral")
SDKS = ("java", "java-lite", "python", "go", "javascript", "bash", "rust")


def reference_pairs():
    return [(family, sdk) for sdk in SDKS for family in REFERENCE]


def read(path):
    return json.loads(path.read_text())


def run(path, *args, **kwargs):
    return subprocess.run(args, cwd=path, check=True, **kwargs)


def output(path, *args):
    return run(path, *args, stdout=subprocess.PIPE, text=True).stdout.strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_checkout(root, pin):
    require((root / ".git").exists(), f"Initialize SDK submodule in {root}")
    origin = output(root, "git", "config", "--get", "remote.origin.url")
    require(origin.removesuffix(".git") == pin["git"].removesuffix(".git"), "SDK git origin mismatch")
    require(output(root, "git", "rev-parse", "HEAD") == pin["rev"], "SDK rev mismatch")
    require(not output(root, "git", "status", "--porcelain"), "Uncommitted SDK changes")
    require(read(root / "catalog.yaml")["version"] == pin["version"], "SDK version mismatch")


def verify_lock(project, sdk, pin):
    python = sdk == "python"
    manifest = tomllib.loads((project / ("pyproject.toml" if python else "Cargo.toml")).read_text())
    dependencies = manifest["tool"]["uv"]["sources"] if python else manifest["dependencies"]
    spec = dependencies["nanofaas-sdk"]
    lock = tomllib.loads((project / ("uv.lock" if python else "Cargo.lock")).read_text())
    package, = [pkg for pkg in lock["package"] if pkg["name"] == "nanofaas-sdk"]
    source = package["source"]
    url = urlsplit(source["git"] if python else source.removeprefix("git+"))
    query = parse_qs(url.query)
    require(package["version"] == pin["version"] and spec["git"] == pin["git"]
            and url._replace(query="", fragment="").geturl() == pin["git"]
            and spec["rev"] == pin["rev"] == url.fragment and query.get("rev") == [pin["rev"]],
            f"{sdk} SDK pin mismatch")
    if python:
        require(query.get("subdirectory") == [spec["subdirectory"]] == ["sdks/python"], "Python SDK pin subdir")
    else:
        require("patch" not in manifest and "replace" not in manifest, "Cargo pin override")


def verify_docker(text, sdk):
    """Check the catalog's supported Docker recipes, not arbitrary third-party shell programs."""
    inputs = {
        "java": ("COPY build/libs/",),
        "java-lite": ("COPY build/install/",),
        "javascript": ("sdk.tgz", "npm ci"),
        "go": ("COPY vendor/", "go build -mod=vendor"),
        "rust": ("COPY .nanofaas/", "--locked --offline"),
        "python": ("COPY .nanofaas/sdk/sdks/python/", "uv sync --frozen", "--no-install-package nanofaas-sdk"),
        "bash": (".nanofaas/sdk/runtimes/watchdog/src", "cargo build --locked", "COPY --from=watchdog-builder /watchdog"),
    }
    instructions = "\n".join(line.strip() for line in text.splitlines() if not line.lstrip().startswith("#"))
    require(all(token in instructions for token in inputs[sdk])
            and not re.search(r"git\s+clone|git\+|github.com/Nanofaas/nanofaas-sdks|(?:pip|npm) install .*nanofaas",
                              instructions, re.I), f"{sdk} Dockerfile bypasses prepared SDK")


def export_tree(sdk, dest, path):
    dest.mkdir(parents=True, exist_ok=True)
    data = run(sdk, "git", "archive", "HEAD", path, stdout=subprocess.PIPE).stdout
    run(dest, "tar", "-xf", "-", input=data)


def pack_node(sdk, temp):
    export_tree(sdk, temp, "sdks/javascript")
    source = temp / "sdks/javascript"
    run(source, "npm", "ci")
    run(source, "npm", "run", "build")
    run(source, "npm", "pack", "--silent", "--pack-destination", str(temp))
    archive, = temp.glob("*.tgz")
    return archive


def prepare_go(project, sdk_root, pin):
    module = urlsplit(pin["git"])
    name = module.netloc + module.path.removesuffix(".git") + "/sdks/go"
    version = "v" + pin["version"]
    tag = "refs/tags/sdks/go/" + version + "^{commit}"
    require(output(sdk_root, "git", "rev-parse", tag) == pin["rev"], "Go tag does not match SDK pin")
    # go list emits consecutive JSON objects, including all transitive module selections.
    modules = output(project, "go", "list", "-mod=readonly", "-m", "-json", "all")
    decoder = json.JSONDecoder()
    selected = []
    while modules:
        module, end = decoder.raw_decode(modules)
        if module["Path"] == name:
            selected.append(module)
        modules = modules[end:].lstrip()
    require(len(selected) == 1, "Go SDK module missing")
    mod = selected[0]
    require("Replace" not in mod and mod["Version"] == version, "Go SDK version or origin mismatch")
    sums = (project / "go.sum").read_text().splitlines()
    require(f"{name} {version} {mod['Sum']}" in sums, "Missing Go SDK checksum")
    run(project, "go", "mod", "vendor")


def prepare(project, sdk, sdk_root, archives, temp):
    deploy = read(project / "deploy.yaml")
    pin = deploy["sdkSource"]
    require(deploy["catalog"]["runtime"] == ("exec" if sdk == "bash" else sdk), "Mismatched runtime")
    if "buildFrom" in deploy:
        shared = ROOT / "functions" / deploy["buildFrom"] / sdk
        require(shared.resolve().parent.parent == ROOT / "functions" and sdk == "rust", "Invalid shared build")
        require(read(shared / "deploy.yaml")["sdkSource"] == pin, "Shared build SDK mismatch")
        project = shared
    stage_inputs(project, sdk, sdk_root, pin, archives, temp)


def stage_inputs(project, sdk, sdk_root, pin, archives, temp):
    verify_checkout(sdk_root, pin)
    verify_docker((project / "Dockerfile").read_text(), sdk)
    if sdk in ("python", "rust"):
        verify_lock(project, sdk, pin)
    outputs = {"rust": (".nanofaas/config.toml", ".nanofaas/crates"),
               "javascript": ("sdk.tgz",), "go": ("vendor",)}
    for relative in outputs.get(sdk, ()):
        target = project / relative
        require(target.resolve() == target and not (target / ".git").exists(),
                f"Refusing to overwrite a linked output or checkout in {target}")
    if sdk in ("python", "bash"):
        path = "sdks/python" if sdk == "python" else "runtimes/watchdog"
        dest = project / ".nanofaas/sdk"
        target = dest / path
        require(target.resolve() == target and not (dest / ".git").exists() and not (target / ".git").exists(),
                f"Refusing to overwrite a linked directory or SDK checkout in {dest}")
        if target.exists():
            shutil.rmtree(target)
        export_tree(sdk_root, dest, path)
    elif sdk == "rust":
        stage = project / ".nanofaas"
        stage.mkdir(exist_ok=True)
        with (stage / "config.toml").open("w") as config:
            # Cargo registry files often share timestamps and sizes across releases.
            # Versioned paths keep Docker's incremental context from reusing stale bytes.
            run(project, "cargo", "vendor", "--locked", "--versioned-dirs", ".nanofaas/crates", stdout=config)
        require((stage / "config.toml").stat().st_size, "Missing offline Cargo configuration")
    elif sdk == "javascript":
        if "javascript" not in archives:
            archives["javascript"] = pack_node(sdk_root, temp)
        archive = archives["javascript"]
        integrity = "sha512-" + base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()
        package = read(project / "package-lock.json")["packages"]["node_modules/nanofaas-function-sdk"]
        require(package["resolved"] == "file:sdk.tgz" and package["version"] == pin["version"],
                "npm SDK source or version mismatch")
        require(package["integrity"] == integrity,
                f"{project}: SDK archive integrity mismatch. Check the SDK pin and use Node from .node-version.")
        shutil.copyfile(archive, project / "sdk.tgz")
    elif sdk == "go":
        prepare_go(project, sdk_root, pin)
    print(f"Verified {project.relative_to(ROOT)} with {pin['git']}@{pin['rev']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selections", nargs="+", help="family/sdk pairs, e.g. word-stats/python")
    args = parser.parse_args()
    os.environ["GOWORK"] = "off"
    sdk_root = Path(os.environ.get("NANOFAAS_SDK", ROOT / ".nanofaas/sdk")).resolve()
    entries = read(ROOT / "catalog.yaml")["entries"]
    with tempfile.TemporaryDirectory() as work:
        archives = {}
        for pair in args.selections:
            name, sdk = pair.split("/")
            require(sdk in SDKS, f"Unknown SDK {sdk}")
            entry = entries[name]
            project = ROOT / entry["path"]
            if entry.get("kind") != "service":
                project /= sdk
            prepare(project, sdk, sdk_root, archives, Path(work))


if __name__ == "__main__":
    main()
