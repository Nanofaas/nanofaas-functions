# Warm Echo service

This long-running Java service echoes the input of an HTTP invocation. The Java
SDK serves `/invoke`, health checks and metrics.

Run the following commands in this directory with JDK 25. Initialize the
catalog's SDK submodule first, or set `NANOFAAS_SDK` to an absolute path to
a clean checkout matching `sdkSource` in `deploy.yaml`.

```sh
./gradlew test build
docker build -t nanofaas/warm-echo .
docker run --rm -p 8080:8080 nanofaas/warm-echo
```

To test the service locally, send a JSON invocation from another terminal.

```sh
curl -fsS -H 'Content-Type: application/json' -H 'X-Dispatch-Attempt: 1' -d '{"input":{"message":"hi"}}' http://localhost:8080/invoke
```

With GraalVM 25 installed, `./gradlew nativeCompile` produces a native
executable under `build/native/nativeCompile`. The Dockerfile uses the JVM jar.
