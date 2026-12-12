import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_neural_readiness_calls_real_path(self):
        with patch.dict(os.environ, {'PDP_PREDICTOR': 'neural'}), patch('backend.api.endpoints.predict_neural', return_value=SimpleNamespace(predictor='neural')) as prediction:
            response = self.client.get('/api/v1/ready')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['predictor'], 'neural')
        prediction.assert_called_once()

    def test_heuristic_not_ready(self):
        with patch.dict(os.environ, {'PDP_PREDICTOR': 'heuristic'}), patch('backend.api.endpoints.predict_neural') as prediction:
            self.assertEqual(self.client.get('/api/v1/ready').status_code, 503)
        prediction.assert_not_called()

    def test_model_failure_not_ready(self):
        with patch.dict(os.environ, {'PDP_PREDICTOR': 'neural'}), patch('backend.api.endpoints.predict_neural', side_effect=RuntimeError('not available')):
            self.assertEqual(self.client.get('/api/v1/ready').status_code, 503)

if __name__ == '__main__':
    unittest.main()
