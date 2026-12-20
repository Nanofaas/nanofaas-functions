# Function catalog migration

Every row comes from the [Java repository at `3980a582`](https://github.com/Nanofaas/nanofaas-control-plane-java/tree/3980a58243153c386fe050025bd9e6049dea5a9e). The filtered base `3f31977` preserves 132 commits.

The catalog owns the release version. A standalone family retains its initial 0.1.0 version. Legacy catalog-only manifests take the family name and default image. The Bash runtime uses exec with STDIO. Existing sample identifiers are retained as catalog metadata. The CLI build context is now local to each implementation except the five Rust variants which reference one shared project. The service keeps its original path. Identical payloads share a family file. Where different content uses the same name the implementation file takes precedence. See tests/inventory.json for deployment settings and payload hashes at their current paths.

| Source | Destination |
| --- | --- |
| `functions/bash/word-stats` | `functions/word-stats/bash` |
| `functions/go/word-stats` | `functions/word-stats/go` |
| `functions/java/word-stats` | `functions/word-stats/java` |
| `functions/java/word-stats-lite` | `functions/word-stats/java-lite` |
| `functions/javascript/word-stats` | `functions/word-stats/javascript` |
| `functions/python/word-stats` | `functions/word-stats/python` |
| `functions/rust/word-stats` | `functions/word-stats/rust` |
| `functions/bash/figlet` | `functions/figlet/bash` |
| `functions/bash/handler-envelope` | `functions/handler-envelope/bash` |
| `functions/bash/json-transform` | `functions/json-transform/bash` |
| `functions/bash/qr-code` | `functions/qr-code/bash` |
| `functions/bash/roman-numeral` | `functions/roman-numeral/bash` |
| `functions/go/handler-envelope` | `functions/handler-envelope/go` |
| `functions/go/json-transform` | `functions/json-transform/go` |
| `functions/go/qr-code` | `functions/qr-code/go` |
| `functions/go/roman-numeral` | `functions/roman-numeral/go` |
| `functions/java/binary-envelope` | `functions/binary-envelope/java` |
| `functions/java/figlet` | `functions/figlet/java` |
| `functions/java/handler-envelope` | `functions/handler-envelope/java` |
| `functions/java/json-transform` | `functions/json-transform/java` |
| `functions/java/json-transform-lite` | `functions/json-transform/java-lite` |
| `functions/java/qr-code` | `functions/qr-code/java` |
| `functions/java/roman-numeral` | `functions/roman-numeral/java` |
| `functions/java/roman-numeral-lite` | `functions/roman-numeral/java-lite` |
| `functions/javascript/handler-envelope` | `functions/handler-envelope/javascript` |
| `functions/javascript/json-transform` | `functions/json-transform/javascript` |
| `functions/javascript/qr-code` | `functions/qr-code/javascript` |
| `functions/javascript/roman-numeral` | `functions/roman-numeral/javascript` |
| `functions/python/handler-envelope` | `functions/handler-envelope/python` |
| `functions/python/json-transform` | `functions/json-transform/python` |
| `functions/python/mlimage` | `functions/mlimage/python` |
| `functions/python/qr-code` | `functions/qr-code/python` |
| `functions/python/roman-numeral` | `functions/roman-numeral/python` |
| `functions/rust/json-transform` | `functions/json-transform/rust` |
| `functions/rust/one-shot-arithmetic` | `functions/one-shot-arithmetic/rust` |
| `functions/rust/one-shot-matrix` | `functions/one-shot-matrix/rust` |
| `functions/rust/one-shot-memory` | `functions/one-shot-memory/rust` |
| `functions/rust/one-shot-mixed` | `functions/one-shot-mixed/rust` |
| `functions/rust/one-shot-sort` | `functions/one-shot-sort/rust` |
| `functions/rust/one-shot-workload` | `functions/one-shot-workload/rust` |
| `functions/rust/qr-code` | `functions/qr-code/rust` |
| `functions/rust/roman-numeral` | `functions/roman-numeral/rust` |
| `services/java/warm-echo` | `services/java/warm-echo` |
