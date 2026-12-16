from fastapi.testclient import TestClient


def test_json_transform_example(monkeypatch):
    monkeypatch.setenv("HANDLER_MODULE", "handler")
    from nanofaas.runtime.app import app

    payload = {
        "input": {
            "data": [
                {"dept": "eng", "salary": 100},
                {"dept": "eng", "salary": 200},
                {"dept": "sales", "salary": 150}
            ],
            "groupBy": "dept",
            "operation": "avg",
            "valueField": "salary"
        }
    }
    with TestClient(app) as client:
        response = client.post(
            "/invoke", json=payload, headers={"X-Execution-Id": "test-json-transform"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["groupBy"] == "dept"
    assert data["groups"]["eng"] == 150
