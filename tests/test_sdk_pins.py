import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts import prepare


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "functions/word-stats/python"
PIN = json.loads((PROJECT / "deploy.yaml").read_text())["sdkSource"]


@pytest.mark.parametrize("key, value", [("git", "https://example.org/fork"), ("rev", "0" * 40), ("version", "1.2.3")])
def test_pin(key, value):
    with pytest.raises(ValueError, match=key):
        prepare.verify_checkout(ROOT / ".nanofaas/sdk", {**PIN, key: value})


@pytest.mark.parametrize("file", ["uv.lock", "pyproject.toml", "Cargo.lock", "Cargo.toml"])
def test_lock_mismatch(tmp_path, file):
    sdk = "rust" if file.startswith("Cargo") else "python"
    for src in (PROJECT.parent / sdk).glob("*"):
        if src.suffix in (".toml", ".lock"):
            shutil.copyfile(src, tmp_path / src.name)
    target = tmp_path / file
    target.write_text(target.read_text().replace(PIN["rev"], "0" * 40))
    with pytest.raises(ValueError, match="pin"):
        prepare.verify_lock(tmp_path, sdk, PIN)


def test_catalog_sdk_pins():
    prepare.verify_checkout(ROOT / ".nanofaas/sdk", PIN)
    manifests = [*ROOT.glob("functions/*/*/deploy.yaml"), *ROOT.glob("services/*/*/deploy.yaml")]
    for manifest in manifests:
        deploy = prepare.read(manifest)
        assert deploy["sdkSource"] == PIN, manifest.relative_to(ROOT)
        sdk = deploy["catalog"]["runtime"]
        if sdk in ("python", "rust") and "buildFrom" not in deploy:
            prepare.verify_lock(manifest.parent, sdk, PIN)


def test_external_hook_keeps_checkout_clean(tmp_path):
    checkout = tmp_path / "catalog"
    hook = Path("gradle/prepare-recipe-inputs.py")
    files = [hook, Path("scripts/__init__.py"), Path("scripts/prepare.py")]
    for relative in files:
        (checkout / relative).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / relative, checkout / relative)

    context = checkout / "build/recipe-inputs/python"
    subprocess.run([sys.executable, "-I", checkout / hook, PROJECT, context, "python",
                    ROOT / ".nanofaas/sdk", json.dumps(PIN)], cwd=checkout, check=True)
    assert (context / ".nanofaas/sdk/sdks/python/pyproject.toml").is_file()
    assert not list(checkout.rglob("*.pyc"))


def test_npm_archive_integrity(tmp_path):
    project = tmp_path / "consumer"
    project.mkdir()
    for name in ("Dockerfile", "package-lock.json"):
        shutil.copyfile(PROJECT.parent / "javascript" / name, project / name)
    archive = tmp_path / "bad.tgz"
    archive.write_bytes(b"unexpected archive")
    with pytest.raises(ValueError, match=r"integrity.*\.node-version"):
        prepare.stage_inputs(project, "javascript", ROOT / ".nanofaas/sdk",
                             PIN, {"javascript": archive}, tmp_path)
    assert not (project / "sdk.tgz").exists()


def test_docker_sdk():
    docker = (PROJECT / "Dockerfile").read_text()
    prepare.verify_docker(docker, "python")
    for different in (docker.replace(".nanofaas/sdk/", "other/"), docker + "\nRUN git clone https://example.org/other"):
        with pytest.raises(ValueError, match="Dockerfile"):
            prepare.verify_docker(different, "python")


def test_isolation():
    assert len(prepare.reference_pairs()) == 21
    for family, sdk in prepare.reference_pairs():
        project = ROOT / "functions" / family / sdk
        prepare.verify_docker((project / "Dockerfile").read_text(), sdk)
        assert not (project / "settings.gradle.docker").exists()


def test_prepare_rejects_linked_output(tmp_path, monkeypatch):
    monkeypatch.setattr(prepare, "ROOT", tmp_path)
    project = tmp_path / "consumer"
    dest = project / ".nanofaas/sdk"
    dest.mkdir(parents=True)
    for name in ("deploy.yaml", "uv.lock", "pyproject.toml", "Dockerfile"):
        shutil.copyfile(PROJECT / name, project / name)
    other = tmp_path / "outside"
    (other / "python").mkdir(parents=True)
    marker = other / "python/keep"
    marker.write_text("unchanged")
    (dest / "sdks").symlink_to(other, target_is_directory=True)

    with pytest.raises(ValueError, match="overwrite"):
        prepare.prepare(project, "python", ROOT / ".nanofaas/sdk", {}, tmp_path)
    assert marker.read_text() == "unchanged"


@pytest.mark.parametrize("sdk,output", [
    ("rust", ".nanofaas/config.toml"),
    ("rust", ".nanofaas/crates"),
    ("javascript", "sdk.tgz"),
    ("go", "vendor"),
])
def test_linked_native_output(tmp_path, monkeypatch, sdk, output):
    monkeypatch.setattr(prepare, "ROOT", tmp_path)
    project = tmp_path / "consumer"
    project.mkdir()
    source = PROJECT.parent / sdk
    for name in ("deploy.yaml", "Dockerfile", "Cargo.toml", "Cargo.lock", "package-lock.json"):
        if (source / name).is_file():
            shutil.copyfile(source / name, project / name)
    target = project / output
    target.parent.mkdir(exist_ok=True)
    marker = tmp_path / "keep"
    marker.write_text("unchanged")
    target.symlink_to(marker)
    # No native command should be reached for a linked output.
    monkeypatch.setattr(prepare, "prepare_go", lambda *_: pytest.fail("launched go"))
    monkeypatch.setattr(prepare, "pack_node", lambda *_: pytest.fail("launched npm"))
    real_run = prepare.run

    def stop_cargo(path, *args, **kwargs):
        if args[0] == "cargo":
            pytest.fail("launched cargo")
        return real_run(path, *args, **kwargs)

    monkeypatch.setattr(prepare, "run", stop_cargo)
    with pytest.raises(ValueError, match="overwrite"):
        prepare.prepare(project, sdk, ROOT / ".nanofaas/sdk", {}, tmp_path)
    assert marker.read_text() == "unchanged"
