import json
import subprocess

import pytest

from scripts import update_sdk


def git(root, *args):
    return subprocess.check_output(["git", "-c", "user.name=Tests", "-c", "user.email=test@example.com",
                                    *args], cwd=root, text=True).strip()


@pytest.fixture
def catalog(tmp_path):
    source = tmp_path / "source"
    root = tmp_path / "catalog"
    for repo in (source, root):
        repo.mkdir()
        git(repo, "init", "-q")
    for version in ("0.24.0", "0.24.1"):
        (source / "catalog.yaml").write_text(json.dumps({"version": version}))
        git(source, "add", ".")
        git(source, "commit", "-qm", version)
        git(source, "tag", "v" + version)
        git(source, "tag", "sdks/go/v" + version)
    git(root, "-c", "protocol.file.allow=always", "submodule", "add", source.as_uri(), ".nanofaas/sdk")
    git(root / ".nanofaas/sdk", "checkout", "-q", "--detach", "v0.24.0")
    pin = {"git": source.as_uri(), "version": "0.24.0", "rev": git(source, "rev-parse", "v0.24.0")}
    (root / "catalog.yaml").write_text('{"sdkRange":"[0.24.0,0.25.0)"}')
    for path in ("functions/demo/java", "services/java/demo"):
        project = root / path
        project.mkdir(parents=True)
        deploy = {"sdkSource": pin, "catalog": {"runtime": "java"}, "version": "0.24.0"}
        (project / "deploy.yaml").write_text(json.dumps(deploy, indent=2) + "\n")
        (project / "build.gradle").write_text("implementation('io.github.nanofaas:sdk-java:0.24.0')")
    git(root, "add", ".")
    git(root, "commit", "-qm", "Initial")
    return root, source


def test_update_functions_and_services(catalog):
    root, source = catalog
    update_sdk.update(root, "0.24.1")
    sha = git(source, "rev-parse", "v0.24.1")
    assert git(root / ".nanofaas/sdk", "rev-parse", "HEAD") == sha
    for folder in ("functions", "services"):
        manifest, = (root / folder).glob("*/*/deploy.yaml")
        data = json.loads(manifest.read_text())
        assert data["sdkSource"] == {"git": source.as_uri(), "version": "0.24.1", "rev": sha}
        assert data["version"] == "0.24.0"
        assert "sdk-java:0.24.1" in manifest.with_name("build.gradle").read_text()


@pytest.mark.parametrize("version", ["0.25.0", "0.23.9", "0.24.1-rc", "../tag"])
def test_range(catalog, version):
    root, _ = catalog
    with pytest.raises(ValueError, match="version"):
        update_sdk.update(root, version)
    assert not git(root, "status", "--porcelain")


def test_conflicting_remote_tags(catalog):
    root, source = catalog
    git(root / ".nanofaas/sdk", "tag", "-d", "v0.24.1", "sdks/go/v0.24.1")
    git(source, "tag", "-f", "sdks/go/v0.24.1", "v0.24.0")
    with pytest.raises(ValueError, match="different commits"):
        update_sdk.update(root, "0.24.1")
    assert not git(root, "status", "--porcelain")


def test_no_partial_edits(catalog):
    root, _ = catalog
    target = root / "services/java/demo/build.gradle"
    target.write_text("implementation('io.github.nanofaas:sdk-java:0.23.9')")
    with pytest.raises(ValueError, match="clean"):
        update_sdk.update(root, "0.24.1")
    git(root, "commit", "-qam", "Inconsistent dependency")
    with pytest.raises(ValueError, match="build.gradle"):
        update_sdk.update(root, "0.24.1")
    assert not git(root, "status", "--porcelain")


def test_same_version_still_checks_every_manifest(catalog):
    root, _ = catalog
    update_sdk.update(root, "0.24.0")
    assert not git(root, "status", "--porcelain")
    manifest = root / "services/java/demo/deploy.yaml"
    data = json.loads(manifest.read_text())
    data["sdkSource"]["version"] = "0.23.9"
    manifest.write_text(json.dumps(data))
    git(root, "commit", "-qam", "Inconsistent service")
    with pytest.raises(ValueError, match="Inconsistent SDK"):
        update_sdk.update(root, "0.24.0")


def test_mismatched_catalog_version(catalog):
    root, source = catalog
    for tag in ("v0.24.2", "sdks/go/v0.24.2"):
        git(source, "tag", tag)
    with pytest.raises(ValueError, match="catalog version"):
        update_sdk.update(root, "0.24.2")
    assert not git(root, "status", "--porcelain")


def test_link_cannot_modify_external_file(catalog):
    root, _ = catalog
    target = root / "functions/demo/java/build.gradle"
    shared = root.parent / "shared.gradle"
    original = target.read_text()
    target.rename(shared)
    target.symlink_to(shared)
    git(root, "commit", "-qam", "Linked build")
    with pytest.raises(ValueError, match="linked"):
        update_sdk.update(root, "0.24.1")
    assert shared.read_text() == original
    assert not git(root, "status", "--porcelain")


def test_write_failure_restores_files_and_gitlink(catalog, monkeypatch):
    root, _ = catalog
    target = root / "services/java/demo/build.gradle"

    def fail_once(write):
        def guarded(src, dest, *args, **kwargs):
            if dest == target:
                assert "0.24.1" in (root / "functions/demo/java/build.gradle").read_text()
                raise OSError("write failed")
            return write(src, dest, *args, **kwargs)
        return guarded

    monkeypatch.setattr(update_sdk.shutil, "copyfile", fail_once(update_sdk.shutil.copyfile))
    monkeypatch.setattr(update_sdk.os, "replace", fail_once(update_sdk.os.replace))
    with pytest.raises(OSError, match="write failed"):
        update_sdk.update(root, "0.24.1")
    assert not git(root, "status", "--porcelain")
