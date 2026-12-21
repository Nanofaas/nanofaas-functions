# NanoFaaS function catalog

Build functions and the warm-echo service independently of either control plane.
See [MIGRATION.md](MIGRATION.md) for all 42 initial implementations, original
paths, source revisions and retained differences.

## Start here

Use Git, JDK 25, Python 3.12+ and uv. Docker and jq are required for container
contracts. Install the selected implementation's native tools (Node from [.node-version](.node-version) and its bundled npm,
Go as specified by the SDK, or stable Rust and Cargo) before preparing its build.

```sh
git submodule update --init .nanofaas/sdk
./gradlew check
(cd functions/word-stats/java-lite && ./gradlew test build)
python3 scripts/prepare.py word-stats/python one-shot-workload/rust
./functions/contract-tests/run.sh word-stats/python
```

For JavaScript, select the Node version in `.node-version` before running
`scripts/prepare.py` or Gradle. CI uses the same file. The lockfiles pin
the SHA-512 of the compressed SDK archive. Different Node builds can
compress identical package files differently. When updating Node, rebuild
the SDK archive and verify all five JavaScript consumers together.

The root check validates metadata, fixtures, SDK pins and CI selection.
The contract runner prepares the selected projects, runs their tests and
exercises the images. With no arguments it checks the 21 reference pairs and
six QR implementations. It does not need a server checkout.

Each family has a `function.yaml`, implementation directories with a
`deploy.yaml`, and shared tests and payloads where applicable. Java Lite is
the `java-lite` implementation. The five Rust one-shot handlers share the
`one-shot-workload/rust` build. The service lives in `services/java/warm-echo`.
Catalog and deployment metadata use JSON syntax within YAML files so the
bootstrap scripts can read them with the standard library. The catalog has its
own version and accepts SDK versions in `[0.25.0,0.26.0)`. Keep each deploy
pin, native dependency, lockfile and SDK gitlink consistent.

## Assemble recipes

The local build and CI use `nanofaasPluginVersion` from `gradle.properties`
to resolve the published plugin from the Gradle Plugin Portal. For a local
plugin build, pass `-PnanofaasPluginDir=/absolute/path` or set
`NANOFAAS_PLUGIN_DIR`. The project property takes precedence.

```sh
./gradlew listRecipeFunctions
./gradlew assembleRecipe -Precipe=recipes/words.yaml
./gradlew assembleRecipe -Precipe=recipes/warm-echo.yaml
./gradlew assembleRecipe -Precipe=recipes/one-shot.yaml
```

These recipes build local images for Java Lite and Python, just the service,
or five handler variants respectively. Assembly does not push images. Local
inputs are for development only. Declare the SDK origin and revision in
external projects too. For non-Java SDKs the plugin calls
`gradle/prepare-recipe-inputs.py` with the selected SDK checkout. External
sources get isolated Docker contexts in `build/recipe-inputs`. Generated
dependencies are rebuilt and linked external inputs are rejected. Use
`./gradlew clean` to remove those contexts.

```sh
python3 scripts/test-recipes.py
python3 scripts/test-sources.py
uv run --no-project --with pyyaml python -m scripts.ci
```

The recipe tests verify selection, image contents and HTTP behavior. Source
tests cover a standalone export, a generated project, a Git catalog and a
same-name SDK fork. The last command runs all consumer and recipe checks
unless `PR_BASE` names a commit to compare with the current checkout.
CI uses the PR base on pull requests and the previous tip on pushes to
`main`. Renames select both owners. On Linux AMD64, PR and main runs keep
all selected consumer tests and recipes, using JVM builds. For shared
inputs, unknown paths and unavailable or empty diffs they test all consumers
and run HTTP image contracts for word-stats in all seven runtimes, every
Bash implementation and any directly changed family. Set `REGULAR_CI=true`
to reproduce this selection locally. Manual dispatch and `v*` tags run
all 27 HTTP image contracts and Spring AOT processing. AOT processing
checks generated code without compiling a GraalVM native image.

## Updating the pinned SDK

Start from a clean checkout with the SDK submodule initialized and the
toolchains listed above. Select Node from `.node-version`. For example,
to adopt SDK 0.24.1, run the following from the catalog root.

```sh
python3 -m scripts.update_sdk 0.24.1
git diff --submodule=short
./gradlew check
```

The maintenance command checks the catalog range and fetches both SDK
tags from the submodule origin. They must identify the same commit and
match its catalog version. It prepares the deployment pins and Java
dependencies in a temporary tree and uses uv, Cargo, Go and npm for
their own lockfiles. Review the changes and commit the SDK gitlink,
manifests and locks together. Regular builds never run the updater.

## Testing before the SDK release

The SDK gitlink and plugin commit must be reachable before hosted CI can run.
Until then, use a temporary mirror of the trusted SDK candidate. From the
catalog root, set `SDK_ROOT` to the checkout containing that commit. In a
disposable shell with no other Git config overrides, run these steps before
the checks above. The two tags exist only in the temporary mirror.

```sh
rev=$(git rev-parse HEAD:.nanofaas/sdk)
mirror=$(mktemp -d)
git clone --no-local --no-tags "$SDK_ROOT" "$mirror"
version=$(git -C "$mirror" show "$rev:catalog.yaml" | jq -r .version)
git -C "$mirror" tag "v$version" "$rev"
git -C "$mirror" tag "sdks/go/v$version" "$rev"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.file://$mirror.insteadOf"
export GIT_CONFIG_VALUE_0=https://github.com/Nanofaas/nanofaas-sdks
export CARGO_NET_GIT_FETCH_WITH_CLI=true GOPRIVATE=github.com/Nanofaas/nanofaas-sdks
git -c protocol.file.allow=always submodule update --init .nanofaas/sdk
```
