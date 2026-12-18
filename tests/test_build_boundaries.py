"""Check the per-function build contexts shipped by this catalog."""
import json
import re
import runpy
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mask", [0o077, 0o022], ids=["077", "022"])
def test_jvm_recipe_permissions(tmp_path, mask):
    """Run the recipe's permission step against both Spring Boot and Java Lite inputs."""
    dockerfile = (ROOT / "deploy/recipes/Dockerfile.jvm").read_text()
    builder, runtime = dockerfile.split("FROM ${RUNTIME_IMAGE}\n")
    staged, _ = builder.split("FROM staged AS jre-builder\n")
    after_copy = staged.split("COPY . .\n", 1)[1]
    chmod = re.search(r"^RUN chmod -R ([ugoa=rwxX,]+) \.$", after_copy, re.MULTILINE)
    assert chmod
    assert "COPY --from=staged --chown=0:nonroot /tmp/build/ /app/" in runtime
    assert "COPY . /app/" not in runtime

    files = ["app.jar", "jvm.options", "launch.args", "lib/function.jar"]
    for name in files:
        path = tmp_path / name
        if path.parent != tmp_path:
            path.parent.mkdir(exist_ok=True)
            path.parent.chmod(0o777 & ~mask)
        path.touch()
        path.chmod(0o666 & ~mask)

    subprocess.run(["chmod", "-R", chmod.group(1), "."], cwd=tmp_path, check=True)
    for path in tmp_path.rglob("*"):
        assert path.stat().st_mode & 0o777 == (0o750 if path.is_dir() else 0o640), path


def test_java_images():
    projects = [ROOT / "services/java/warm-echo", *ROOT.glob("functions/*/java")]
    for project in projects:
        image = (project / "Dockerfile").read_text()
        assert "eclipse-temurin:25-jdk" in image, project
        assert "jlink" in image, project
        assert "gcr.io/distroless/base-debian13:nonroot" in image, project
        assert "'BP_NATIVE_IMAGE': 'true'" not in (project / "build.gradle").read_text()


def test_figlet_native_image_includes_bundled_fonts():
    # The handler chooses its font at runtime, so Native Image cannot infer the resource names.
    root = ROOT / "functions/figlet/java/src/main/resources/META-INF/native-image"
    resources = {
        entry["glob"]
        for metadata in root.rglob("reachability-metadata.json")
        for entry in json.loads(metadata.read_text()).get("resources", [])
        if "glob" in entry and "condition" not in entry
    }
    assert {"standard.flf", "slant.flf"} <= resources


@pytest.mark.parametrize("family", ["word-stats", "json-transform", "roman-numeral"])
def test_java_lite(family):
    project = ROOT / "functions" / family / "java-lite"
    image = (project / "Dockerfile").read_text()
    build = (project / "build.gradle").read_text()
    assert "includeBuild(sdk)" in (project / "settings.gradle").read_text()
    assert "io.github.nanofaas:sdk-java-lite:" in build
    assert ":common" not in build
    assert "gcr.io/distroless/java25-debian13:nonroot" in image
    assert f"COPY build/install/{family}-lite/lib/ lib/" in image
    assert '"lib/*"' in image


@pytest.mark.parametrize("project", sorted(ROOT.glob("functions/*/javascript")))
def test_javascript_images(project):
    package = json.loads((project / "package.json").read_text())
    assert package["dependencies"]["nanofaas-function-sdk"] == "file:sdk.tgz"
    image = (project / "Dockerfile").read_text()
    assert image.index("sdk.tgz") < image.index("RUN npm ci") < image.index("RUN npm run build")
    assert "RUN npm install" not in image
    assert "sdks/javascript" not in image


def test_lite_classpath(tmp_path):
    check = runpy.run_path(str(ROOT / "functions/contract-tests/images.py"))["check_lite_classpath"]
    for name in ("sdk-java-lite", "handler-api", "invocation-api"):
        (tmp_path / f"{name}-1.0.0.jar").touch()
    with pytest.raises(ValueError, match="logging-runtime"):
        check(tmp_path, "1.0.0")
    (tmp_path / "logging-runtime-1.0.0.jar").touch()
    check(tmp_path, "1.0.0")
    (tmp_path / "invocation-api-0.9.0.jar").touch()
    with pytest.raises(ValueError, match="invocation-api"):
        check(tmp_path, "1.0.0")
