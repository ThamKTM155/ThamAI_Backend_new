import unittest
from unittest.mock import patch, MagicMock

import app as thamai_app


class TestGovernanceRoutes(unittest.TestCase):

    def setUp(self):
        self.auth_token = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        self._auth_env_patch = patch.dict(
            "os.environ",
            {"THAMAI_INTERNAL_API_TOKEN": self.auth_token}
        )
        self._auth_env_patch.start()
        self.addCleanup(self._auth_env_patch.stop)
        self.auth_headers = {"Authorization": f"Bearer {self.auth_token}"}

        thamai_app.app.config["TESTING"] = True
        self.client = thamai_app.app.test_client()

    def ready_policy(self):
        return {
            "status": "READY",
            "policy": "TEST GOVERNANCE POLICY - THAMAI-GOV-001",
            "sha256": "TEST_HASH"
        }

    def blocked_policy(self):
        return {
            "status": "BLOCK",
            "reason": "Test governance failure"
        }

    def mock_openrouter(self):
        response = MagicMock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Test AI response"
                    }
                }
            ]
        }
        return response

    def test_chat_blocks_when_governance_fails(self):
        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value=self.blocked_policy()
        ), patch.object(
            thamai_app.requests,
            "post"
        ) as mock_post:

            response = self.client.post(
                "/chat",
                json={"message": "Test governance"}
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error_code"],
            "GOVERNANCE_BLOCK"
        )
        mock_post.assert_not_called()

    def test_ai_blocks_when_governance_fails(self):
        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value=self.blocked_policy()
        ), patch.object(
            thamai_app.requests,
            "post"
        ) as mock_post:

            response = self.client.post(
                "/ai",
                json={"message": "Test governance"},
                headers=self.auth_headers
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error_code"],
            "GOVERNANCE_BLOCK"
        )
        mock_post.assert_not_called()

    def test_chat_passes_governance_to_system_prompt(self):
        mock_response = self.mock_openrouter()

        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value=self.ready_policy()
        ), patch.object(
            thamai_app,
            "get_cache",
            return_value=None
        ), patch.object(
            thamai_app,
            "check_local_response",
            return_value=None
        ), patch.object(
            thamai_app,
            "memory_first",
            return_value=None
        ), patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value={
                "schema_version": "tham.segment.v1",
                "request_id": "test-request",
                "segments": [
                    {
                        "segment_id": "test-user-input",
                        "kind": "user_input",
                        "content": "Test governance",
                        "declared_data_class": "D0",
                        "provenance": {}
                    }
                ]
            }
        ), patch.object(
            thamai_app.requests,
            "post",
            return_value=mock_response
        ) as mock_post, patch.object(
            thamai_app,
            "OPENROUTER_API_KEY",
            "TEST_API_KEY"
        ):

            response = self.client.post(
                "/chat",
                json={"message": "Test governance"}
            )

        self.assertEqual(response.status_code, 200)

        payload = mock_post.call_args.kwargs["json"]
        system_prompt = payload["messages"][0]["content"]

        self.assertIn(
            "TEST GOVERNANCE POLICY - THAMAI-GOV-001",
            system_prompt
        )

    def test_ai_passes_governance_to_system_prompt(self):
        mock_response = self.mock_openrouter()

        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value=self.ready_policy()
        ), patch.object(
            thamai_app.requests,
            "post",
            return_value=mock_response
        ) as mock_post, patch.object(
            thamai_app,
            "OPENROUTER_API_KEY",
            "TEST_API_KEY"
        ):

            response = self.client.post(
                "/ai",
                json={"message": "Test governance"},
                headers=self.auth_headers
            )

        self.assertEqual(response.status_code, 200)

        payload = mock_post.call_args.kwargs["json"]
        system_prompt = payload["messages"][0]["content"]

        self.assertIn(
            "TEST GOVERNANCE POLICY - THAMAI-GOV-001",
            system_prompt
        )


if __name__ == "__main__":
    unittest.main()
