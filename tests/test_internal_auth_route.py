import os
import unittest
from unittest.mock import patch

import app as thamai_app


TEST_TOKEN = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
TOKEN_ENV_VAR = "THAMAI_INTERNAL_API_TOKEN"


class TestInternalAuthRoute(unittest.TestCase):
    def setUp(self):
        thamai_app.app.config["TESTING"] = True
        self.client = thamai_app.app.test_client()
        self._env_patch = patch.dict(os.environ, {TOKEN_ENV_VAR: TEST_TOKEN})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)
        self.headers = {"Authorization": f"Bearer {TEST_TOKEN}"}

    def test_rejects_missing_authorization_before_governance(self):
        with patch.object(thamai_app, "load_governance_policy") as mock_governance, patch.object(
            thamai_app.requests, "post"
        ) as mock_post:
            response = self.client.post("/ai", json={"message": "test"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error_code"], "INTERNAL_AUTH_REQUIRED")
        mock_governance.assert_not_called()
        mock_post.assert_not_called()

    def test_rejects_wrong_authorization_before_governance(self):
        wrong_headers = {"Authorization": "Bearer " + ("Z" + TEST_TOKEN[1:])}
        with patch.object(thamai_app, "load_governance_policy") as mock_governance, patch.object(
            thamai_app.requests, "post"
        ) as mock_post:
            response = self.client.post(
                "/ai", json={"message": "test"}, headers=wrong_headers
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error_code"], "INTERNAL_AUTH_REQUIRED")
        mock_governance.assert_not_called()
        mock_post.assert_not_called()

    def test_missing_server_token_fails_closed_with_503(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            thamai_app, "load_governance_policy"
        ) as mock_governance, patch.object(thamai_app.requests, "post") as mock_post:
            response = self.client.post(
                "/ai", json={"message": "test"}, headers=self.headers
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error_code"], "INTERNAL_AUTH_NOT_CONFIGURED"
        )
        mock_governance.assert_not_called()
        mock_post.assert_not_called()

    def test_valid_authorization_reaches_governance_gate(self):
        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value={"status": "BLOCK", "reason": "test block"},
        ) as mock_governance, patch.object(thamai_app.requests, "post") as mock_post:
            response = self.client.post(
                "/ai", json={"message": "test"}, headers=self.headers
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error_code"], "GOVERNANCE_BLOCK")
        mock_governance.assert_called_once()
        mock_post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
