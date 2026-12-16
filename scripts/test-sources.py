"""Exercise v3 source identity with disposable Git repositories and no registry."""
import json
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from prepare import ROOT, output, read, require, run


def commit(repo):
    run(repo, "git", "init", "-q")
    run(repo, "git", "add", ".")
    run(repo, "git", "-c", "user.name=Tests", "-c", "user.email=tests@example.org",
        "commit", "--no-gpg-sign", "-qm", "Fixture")
    return output(repo, "git", "rev-parse", "HEAD")


def check(work, name, component, *options, reject=None):
    recipe = work / (name + ".yaml")
    recipe.write_text(json.dumps({"schemaVersion": 3, "name": name, "functions": [component]}))
    report = ROOT / "build/recipes" / name / "distribution.json"
    result = subprocess.run(["./gradlew", "--console=plain", f"-Precipe={recipe}",
                             *(options or ("assembleRecipe",))], cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if reject:
        require(result.returncode and reject in result.stdout and ":stageRecipe" not in result.stdout,
                result.stdout)
        print(f"PASS {name} rejected before staging")
        return
    require(result.returncode == 0, result.stdout)
    entry, = read(report)["components"]
    require((entry["name"], entry["sdk"]) == ("word-stats", "java-lite"), str(entry))
    require(entry["files"], "Expected a staged Java Lite distribution")
    print(f"PASS {name} built {entry['name']}/{entry['sdk']}")
    return entry


def test_external_python(work, git):
    family = work / "python-family"
    family.mkdir()
    data = run(ROOT, "git", "archive", "HEAD:functions/word-stats", "function.yaml", "python",
               stdout=subprocess.PIPE).stdout
    run(family, "tar", "-xf", "-", input=data)
    source = {"version": read(family / "function.yaml")["version"]}
    if git:
        source.update(git=family.as_uri(), rev=commit(family))
    else:
        source.update(path=family.name)
        stale = family / "python/.nanofaas/sdk/sdks/python/pyproject.toml"
        stale.parent.mkdir(parents=True)
        stale.write_text("invalid SDK")
    name = "python-git" if git else "python-local"
    tag = "contract-" + uuid4().hex
    repository = "localhost:5000/nanofaas/" + name
    reference = repository + "/word-stats:" + tag
    recipe = work / (name + ".yaml")
    recipe.write_text(json.dumps({
        "schemaVersion": 3, "name": name, "registry": {"repository": repository, "tag": tag},
        "functions": [{"name": "word-stats", "sdk": "python", "source": source,
                       "container": {"image": "word-stats"}}],
    }))
    try:
        run(ROOT, "./gradlew", "assembleRecipe", f"-Precipe={recipe}")
        entry, = read(ROOT / "build/recipes" / name / "distribution.json")["components"]
        pin = read(family / "python/deploy.yaml")["sdkSource"]
        require(entry["source"]["local"] and entry["sdkSource"]["revision"] == pin["rev"]
                and entry["image"]["reference"] == reference, str(entry))
        run(ROOT, "docker", "run", "--rm", "--entrypoint", "python", reference,
            "-c", "from nanofaas.runtime.app import app")
        if not git:
            require(stale.read_text() == "invalid SDK", "Modified external SDK input")
        print(f"PASS {name} built with pinned Python SDK")
    finally:
        if output(ROOT, "docker", "image", "ls", "-q", reference):
            run(ROOT, "docker", "image", "rm", reference)


def test_sources(work):
    family = work / "standalone"
    family.mkdir()
    data = run(ROOT, "git", "archive", "HEAD:functions/word-stats", "function.yaml", "java-lite", "tests",
               stdout=subprocess.PIPE).stdout
    run(family, "tar", "-xf", "-", input=data)
    standalone = {"path": "standalone", "version": read(family / "function.yaml")["version"]}
    component = {"name": "word-stats", "sdk": "java-lite", "build": {"mode": "jvm"}}
    original = check(work, "catalog-local", component)
    exported = check(work, "standalone-local", dict(component, source=standalone))
    require(original["sdkSource"] == exported["sdkSource"], "Export changed SDK selection")
    require(exported["source"]["local"], "Expected local source")
    # Dry-run only. This recipe has neither a registry nor a container, even if the guard fails.
    check(work, "local-override", dict(component, source=standalone), "--dry-run", "publishRecipe",
          reject="refuses local sources or overrides")

    fork = work / "sdk-fork"
    run(work, "git", "clone", "-q", "--no-local", ROOT / ".nanofaas/sdk", fork)
    pin = {"git": fork.as_uri(), "version": read(fork / "catalog.yaml")["version"],
           "rev": output(fork, "git", "rev-parse", "HEAD")}
    # A generated project outside Git can expose its own verified composite explicitly.
    run(work, "uv", "tool", "run", "--isolated", "--from", f"git+{fork.as_uri()}@{pin['rev']}",
        "fn-init", "word-stats", "--sdk", "java-lite", "--sdk-root", fork, "--out", "generated", "-y")
    generated = work / "generated/word-stats"
    run(generated / "java-lite", "./prepare.sh")
    checkout = generated / "java-lite/.nanofaas/sdk"
    selected = dict(component, sdkSource=dict(pin, id="java-lite"))
    external_project = dict(selected, source={"path": "generated/word-stats", "version": "0.1.0"})
    local = check(work, "generated-sdk", external_project, "assembleRecipe", f"-PnanofaasSdksDir={checkout}")
    require(local["sdkSource"]["local"] and local["sdkSource"]["revision"] == pin["rev"],
            "Generated function used a different checkout")
    check(work, "different-origin", selected, reject="SDK origin")
    outside = work / "catalog-fork"
    project = outside / "functions/word-stats"
    project.parent.mkdir(parents=True)
    project.mkdir()
    run(project, "tar", "-xf", "-", input=data)
    manifest = project / "java-lite/deploy.yaml"
    manifest.write_text(json.dumps(dict(read(manifest), sdkSource=pin)))
    catalog = read(ROOT / "catalog.yaml")
    catalog["entries"] = {"word-stats": {"path": "functions/word-stats"}}
    (outside / "catalog.yaml").write_text(json.dumps(catalog))
    source = {"git": outside.as_uri(), "rev": commit(outside), "version": catalog["version"]}
    external = check(work, "catalog-fork", dict(selected, source=source))
    require(external["source"]["revision"] == source["rev"]
            and external["sdkSource"]["origin"] == pin["git"], "Wrong source in distribution")
    require(external["source"]["local"] and external["sdkSource"]["local"], "Unmarked local Git input")
    check(work, "local-git", dict(selected, source=source), "--dry-run", "publishRecipe",
          reject="refuses local sources or overrides")
    check(work, "official-conflict", dict(component, source=source), reject="Expected official SDK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        test_sources(Path(work).resolve())
    for git in (False, True):
        with tempfile.TemporaryDirectory() as work:
            test_external_python(Path(work).resolve(), git)
