"""Check the per-function build contexts shipped by this catalog."""
import json
import runpy
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_java_images():
    projects = [ROOT / "services/java/warm-echo", *ROOT.glob("functions/*/java")]
    for project in projects:
        image = (project / "Dockerfile").read_text()
        assert "eclipse-temurin:25-jdk" in image, project
        assert "jlink" in image, project
        assert "gcr.io/distroless/base-debian13:nonroot" in image, project
        assert "'BP_NATIVE_IMAGE': 'true'" not in (project / "build.gradle").read_text()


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
