from fastapi.testclient import TestClient


def test_word_stats_example(monkeypatch):
    monkeypatch.setenv("HANDLER_MODULE", "handler")
    from nanofaas.runtime.app import app

    payload = {
        "input": {
            "text": "Hello world! Hello nanoFaaS.",
            "topN": 2
        }
    }
    with TestClient(app) as client:
        response = client.post(
            "/invoke", json=payload, headers={"X-Execution-Id": "test-word-stats"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["wordCount"] == 4
    assert data["uniqueWords"] == 3
