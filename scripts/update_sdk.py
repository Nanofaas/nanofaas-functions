"""Update the catalog's SDK dependency explicitly, outside the build."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from scripts import prepare
from scripts.prepare import output, read, require, run


def version_number(value):
    require(re.fullmatch(r"\d+\.\d+\.\d+", value), f"Invalid SDK version: {value}")
    return tuple(map(int, value.split(".")))


def release(sdk, version):
    tags = [f"refs/tags/{prefix}v{version}" for prefix in ("", "sdks/go/")]
    run(sdk, "git", "fetch", "--atomic", "--no-tags", "origin", *(f"{tag}:{tag}" for tag in tags))
    rev, go_rev = [output(sdk, "git", "rev-parse", tag + "^{commit}") for tag in tags]
    require(rev == go_rev, "SDK and Go tags resolve to different commits")
    catalog = json.loads(output(sdk, "git", "show", f"{rev}:catalog.yaml"))
    require(catalog["version"] == version, "SDK catalog version differs from the tag")
    return rev


def replace(path, old, new):
    text = path.read_text()
    require(text.count(old) == 1, f"Expected exactly one {old} in {path}")
    path.write_text(text.replace(old, new))


def refresh(project, runtime, old, new, archive):
    before, after = old["version"], new["version"]
    if runtime in ("java", "java-lite"):
        artifact = f"io.github.nanofaas:sdk-{runtime}:"
        replace(project / "build.gradle", artifact + before + "'", artifact + after + "'")
        return ["build.gradle"]
    if runtime in ("python", "rust"):
        python = runtime == "python"
        manifest, lock = ("pyproject.toml", "uv.lock") if python else ("Cargo.toml", "Cargo.lock")
        prepare.verify_lock(project, runtime, old)
        prefix = "nanofaas-sdk==" if python else 'nanofaas-sdk = { version = "='
        replace(project / manifest, prefix + before + '"', prefix + after + '"')
        replace(project / manifest, old["rev"], new["rev"])
        if python:
            run(project, "uv", "lock")
        else:
            run(project, "cargo", "metadata", "--format-version", "1", stdout=subprocess.DEVNULL)
        prepare.verify_lock(project, runtime, new)
        return [manifest, lock]
    if runtime == "go":
        deps = json.loads(output(project, "go", "mod", "edit", "-json"))
        module = old["git"].removeprefix("https://").removesuffix(".git") + "/sdks/go"
        require(not deps.get("Replace") and any(d["Path"] == module and d["Version"] == "v" + before
                                               for d in deps["Require"]), f"Unexpected Go module in {project}")
        run(project, "go", "mod", "edit", f"-require={module}@v{after}")
        run(project, "go", "mod", "tidy")
        require(output(project, "go", "list", "-mod=readonly", "-m", module) == module + " v" + after,
                f"Unexpected Go selection in {project}")
        return ["go.mod", "go.sum"]
    if runtime == "javascript":
        shutil.copyfile(archive, project / "sdk.tgz")
        run(project, "npm", "install", "--package-lock-only", "--ignore-scripts", "--no-audit",
            "--no-fund", "./sdk.tgz")
        package = read(project / "package-lock.json")["packages"]["node_modules/nanofaas-function-sdk"]
        require(package["version"] == after and package["resolved"] == "file:sdk.tgz",
                f"Unexpected npm selection in {project}")
        return ["package-lock.json"]
    require(runtime == "exec", f"Unsupported runtime {runtime}")
    return []


def clean(root):
    require(not output(root, "git", "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none"),
            "Start from a clean checkout, including the SDK submodule")


def apply_changes(root, stage, changes, sdk, revision):
    # Keep replacements and backups on the destination filesystem for os.replace.
    backup = stage / "originals"
    for path in changes:
        relative = path.relative_to(stage)
        dest = root / relative
        require(dest.is_file() and not dest.is_symlink(), f"Missing or linked input: {dest}")
        (backup / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest, backup / relative)
        shutil.copymode(dest, path)
    clean(root)
    replaced = []
    try:
        for path in changes:
            relative = path.relative_to(stage)
            os.replace(path, root / relative)
            replaced.append(relative)
        run(sdk, "git", "checkout", "--detach", revision)
    except BaseException:
        for relative in reversed(replaced):
            os.replace(backup / relative, root / relative)
        raise


def update(root, version):
    interval = read(root / "catalog.yaml")["sdkRange"]
    require(interval.startswith("[") and interval.endswith(")"), f"Unsupported sdkRange: {interval}")
    low, high = map(version_number, interval[1:-1].split(","))
    require(low <= version_number(version) < high, f"SDK version outside {interval}")
    clean(root)
    sdk = root / ".nanofaas/sdk"
    paths = output(root, "git", "ls-files", "-z", "functions/*/*/deploy.yaml", "services/*/*/deploy.yaml")
    require(paths, "No tracked deploy manifests")
    manifests = paths.rstrip("\0").split("\0")
    old = read(root / manifests[0])["sdkSource"]
    for path in manifests:
        require(read(root / path)["sdkSource"] == old, f"Inconsistent SDK in {path}")
    prepare.verify_checkout(sdk, old)
    new = dict(old, version=version, rev=release(sdk, version))
    if new == old:
        return
    with tempfile.TemporaryDirectory(dir=root / ".nanofaas") as work:
        stage = Path(work)
        for folder in ("functions", "services"):
            prepare.export_tree(root, stage, folder)
        for path in stage.rglob("*"):
            require(not path.is_symlink(), f"Refusing linked catalog input: {path}")
        archive = None
        changes = []
        for path in manifests:
            manifest = stage / path
            data = read(manifest)
            data["sdkSource"] = new
            manifest.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            changes.append(manifest)
            if "buildFrom" in data:
                continue
            runtime = data["catalog"]["runtime"]
            if runtime == "javascript" and archive is None:
                require(output(root, "node", "-v") == "v" + (root / ".node-version").read_text().strip(),
                        "Select Node from .node-version")
                run(stage, "git", "clone", "-q", "--local", "--no-checkout", str(sdk), "release")
                run(stage / "release", "git", "checkout", "-q", "--detach", new["rev"])
                archive = prepare.pack_node(stage / "release", stage)
            files = refresh(manifest.parent, runtime, old, new, archive)
            changes.extend(manifest.with_name(name) for name in files)
        apply_changes(root, stage, changes, sdk, new["rev"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="SDK catalog version, e.g. 0.24.1")
    os.environ["GOWORK"] = "off"
    update(prepare.ROOT, parser.parse_args().version)
