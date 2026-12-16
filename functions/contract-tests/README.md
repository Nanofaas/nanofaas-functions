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
Performance inputs are kept in payloads/. For word-stats, all seven images
also run the 30 cases in `tests/runtime-contract.json` over HTTP. Shared
cases run once. Each request uses a fresh execution ID. The Java Lite image
uses the JVM. Verify a native build separately when releasing native binaries.

## Word statistics (B5)

The input is a string or an object containing a nonempty string `text`.
Invalid text and text without words produce distinct error objects with
HTTP 200. Words consist of consecutive Unicode letters and numbers.
Lowercase each scalar independently without normalization. Count scalars
for lengths, round the average half up to two decimals and order words by
descending count then ascending scalar sequence. A finite numeric `topN`
is floored and clamped to the vocabulary size, with a minimum of zero.
Other values, including booleans, default to ten. The Bash image uses
GNU awk with C.UTF-8 for lowercase conversion.

Run `python3 functions/word-stats/tests/runtime_contract.py --check` to
validate the committed fixture against its generator. The selected Java
word-stats contract also runs Spring application and test AOT processing
in a separate Gradle invocation to keep the JVM image free of AOT output.

Use the root Gradle check for inventory and pin tests. SDK runtime conformance
is tested separately in the SDK repository.
