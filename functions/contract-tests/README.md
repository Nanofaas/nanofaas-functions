# Cross-SDK function contracts

Run `./functions/contract-tests/run.sh` after initializing the SDK submodule.
Pass one or more pairs to narrow the selection, for example
`./functions/contract-tests/run.sh word-stats/python qr-code/bash`.
The gate runs the selected consumer tests and builds each image. It starts
temporary containers on loopback and checks the actual HTTP statuses and
response bodies. Bash also runs its raw handler through jq inside the image.
QR checks cover PNG structure and dimensions.

The 21 reference implementations span word-stats, json-transform and
roman-numeral in Java, Java Lite, Go, Python, JavaScript, Bash and Rust.
QR adds six implementations. Each family supplies tests/correctness.json.
Performance inputs are kept in payloads/. Extended word-stats scenarios
remain separate from the shared correctness suite (NanoFaaS #390).

Use the root Gradle check for inventory and pin tests. SDK runtime conformance
is tested separately in the SDK repository.
