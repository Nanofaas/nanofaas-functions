import base64
import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from nanofaas.sdk.response import HandlerResponse

from handler import handle


CASES = json.loads(
    (Path(__file__).parents[2] / "tests" / "correctness.json").read_text()
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_shared_contract(case):
    result = handle(case["input"])
    assert isinstance(result, HandlerResponse)
    assert result.status_code == case["expectedStatusCode"]
    if result.status_code != 200:
        assert result.output == case["expected"]
        return

    assert result.headers == {"Content-Type": "image/png"}
    assert result.encoding == "base64"
    png = base64.b64decode(result.output, validate=True)
    size = case["input"].get("size", 256)
    with Image.open(BytesIO(png)) as image:
        assert image.format == "PNG"
        assert image.size == (size, size)
        image.verify()
