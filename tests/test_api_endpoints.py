from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "prompt-difficulty-predictor"


def test_predict_endpoint_easy():
    payload = {
        "prompt": "Escribe una funcion que sume dos numeros a y b",
        "model_target": "llama3-8b",
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["difficulty"] == "Easy"
    assert data["estimated_success_rate"] > 80.0
    assert "details" in data


def test_predict_endpoint_hard():
    payload = {
        "prompt": "Implementa un segment tree con lazy propagation en C++ y bitmask dp",
        "model_target": "llama3-8b",
    }
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["difficulty"] in ["Hard", "Cannot Solve"]


def test_predict_endpoint_empty():
    payload = {"prompt": "   "}
    response = client.post("/api/v1/predict", json=payload)
    assert response.status_code == 422 or response.status_code == 400


def test_frontend_assets():
    assert 'src="js/main.js"' in client.get("/").text
    assert "/api/v1/predict" in client.get("/js/main.js").text


def test_neural_prediction(monkeypatch):
    from backend.api import endpoints

    def predict(prompt):
        assert prompt == "Sum two integers"
        return {
            "predictor": "neural",
            "difficulty": "Medium",
            "confidence": 0.72,
            "estimated_success_rate": None,
            "model_target": "TACO",
            "details": {"description": "TACO", "word_count": 3, "line_count": 1},
        }

    monkeypatch.setenv("PDP_PREDICTOR", "neural")
    monkeypatch.setattr(endpoints, "predict_neural", predict)
    response = client.post("/api/v1/predict", json={"prompt": " Sum two integers "})
    assert response.status_code == 200
    data = response.json()
    assert data["predictor"] == "neural"
    assert data["confidence"] == 0.72
    assert data["estimated_success_rate"] is None


def test_neural_failure(monkeypatch):
    def unavailable(prompt):
        raise RuntimeError("inference failed")

    monkeypatch.setenv("PDP_PREDICTOR", "neural")
    monkeypatch.setattr("backend.api.endpoints.predict_neural", unavailable)
    response = client.post("/api/v1/predict", json={"prompt": "Sum two integers"})
    assert response.status_code == 503
    assert "difficulty" not in response.json()
