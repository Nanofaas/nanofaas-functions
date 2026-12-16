# Function test data

The three reference families store correctness cases in `tests/correctness.json`
and performance inputs in `payloads/performance-*.json` under each family.
QR has correctness cases only. Callers wrap raw input for each transport.

| Family | small | medium | large | Profile meaning |
| --- | ---: | ---: | ---: | --- |
| word-stats | 100 | 5,000 | 50,000 | words per input, four cases |
| json-transform | 10 | 500 | 5,000 | records per input, five operations |
| roman-numeral | 8 | 64 | 3,999 | unique values across 1–3999 |
| qr-code | — | — | — | correctness-only PNG QR response envelope |

Roman `small` emphasizes boundaries and subtractive notation, `medium` is
stratified over the complete interval, and `large` exhausts the valid domain.

Regenerate and verify performance corpora from the repository root:

```bash
python3 functions/test-data/payload_corpora.py
python3 functions/test-data/payload_corpora.py --check
```

The generator is deterministic and uses only the Python standard library.
CI checks that the committed corpora match the generated data.
