import json
from pathlib import Path

import pytest
from nanofaas.sdk.response import HandlerResponse

from handler import handle


CASES = json.loads(
    (Path(__file__).parents[2] / "tests" / "correctness.json").read_text()
)["cases"]


@pytest.mark.parametrize("contract_case", CASES, ids=lambda case: case["name"])
def test_shared_contract(contract_case):
    actual = handle(contract_case["input"])
    if "expectedStatusCode" in contract_case:
        assert isinstance(actual, HandlerResponse)
        assert actual.status_code == contract_case["expectedStatusCode"]
        assert actual.output == contract_case["expected"]
    else:
        assert actual == contract_case["expected"]
