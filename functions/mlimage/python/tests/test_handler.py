"""Reject malformed images before downloading the model."""

import pytest
from handler import handle


@pytest.mark.parametrize("payload", [None, "bad-base64", "bm90IGFuIGltYWdl"])
def test_invalid_image(payload):
    assert handle(payload)["statusCode"] == 400
