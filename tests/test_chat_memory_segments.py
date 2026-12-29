import unittest
from unittest.mock import MagicMock, patch

import app as thamai_app
from utils.memory_segments_client import MemorySegmentsClientError

REQUEST_ID = "SEG005-POLICY-TEST-001"
SAFE_BLOCK_REPLY = (
    "Câu hỏi chưa được phân loại là dữ liệu công khai. "
    "Vì vậy, ThamAI giữ câu hỏi trong hệ thống nội bộ và không gửi sang AI bên ngoài."
)


def envelope(*segments, request_id=REQUEST_ID):
    return {
        "schema_version": "tham.segment.v1",
        "request_id": request_id,
        "segments": list(segments),
    }


def segment(kind, content, data_class="UNKNOWN", segment_id=None):
    return {
        "segment_id": segment_id or f"id-{kind}",
        "kind": kind,
        "content": content,
        "declared_data_class": data_class,
        "provenance": {
            "system": "MemoryAI",
            "component": "test_gateway",
            "source_endpoint": "/memory/segments",
            "source_ref": None,
            "parent_segment_ids": [],
        },
    }


def openrouter_response(text="OpenRouter fallback response"):
    response = MagicMock()
    response.json.return_value = {
        "choices": [{"message": {"content": text}}]
    }
    return response


class TestChatMemorySegmentsPolicy(unittest.TestCase):
    def setUp(self):
        thamai_app.app.config["TESTING"] = True
        self.client = thamai_app.app.test_client()
        self.question = "Trong dự án AutoYouTube V22 có thông tin nào?"
        patches = [
            patch.object(
                thamai_app,
                "load_governance_policy",
                return_value={"status": "READY", "policy": "TEST POLICY"},
            ),
            patch.object(thamai_app, "get_cache", return_value=None),
            patch.object(thamai_app, "check_local_response", return_value=None),
        ]
        self.identity_response = MagicMock()
        self.identity_response.json.return_value = {"answer": ""}
        patches.append(
            patch.object(thamai_app.requests, "get", return_value=self.identity_response)
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def post_chat(self, message=None):
        return self.client.post(
            "/chat", json={"message": self.question if message is None else message}
        )

    def test_unknown_repository_segment_is_returned_locally_without_openrouter(self):
        content = "AutoYouTube V22: Production Stable. Ghi nhận phục hồi OAuth."
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", content)),
        ) as mock_memory, patch.object(
            thamai_app.requests, "post"
        ) as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json(), {"reply": content})
        mock_memory.assert_called_once()
        mock_openrouter.assert_not_called()

    def test_unknown_user_input_is_blocked_from_openrouter(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("user_input", self.question)),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        mock_openrouter.assert_not_called()

    def test_d1_user_input_is_not_sent_to_openrouter(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("user_input", self.question, "D1")),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        mock_openrouter.assert_not_called()

    def test_d0_user_input_can_fallback_with_question_only(self):
        response = openrouter_response()
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("user_input", self.question, "D0")),
        ), patch.object(
            thamai_app.requests, "post", return_value=response
        ) as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], "OpenRouter fallback response")
        mock_openrouter.assert_called_once()
        payload = mock_openrouter.call_args.kwargs["json"]
        self.assertIn(self.question, payload["messages"][1]["content"])
        self.assertNotIn("Thông tin trong bộ nhớ", payload["messages"][1]["content"])

    def test_multiple_user_input_segments_fail_closed(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(
                segment("user_input", self.question, "D0", "input-1"),
                segment("user_input", self.question, "D0", "input-2"),
            ),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        mock_openrouter.assert_not_called()

    def test_missing_user_input_segment_fails_closed(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        mock_openrouter.assert_not_called()

    def test_memory_client_error_fails_closed(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            side_effect=MemorySegmentsClientError("MEMORYAI_UNAVAILABLE"),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        mock_openrouter.assert_not_called()

    def test_unexpected_client_error_fails_closed_without_leaking_exception(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            side_effect=RuntimeError("private test exception marker"),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], SAFE_BLOCK_REPLY)
        self.assertNotIn("private test exception marker", result.get_json()["reply"])
        mock_openrouter.assert_not_called()

    def test_d4_segment_is_never_returned_to_frontend(self):
        secret_marker = "PRIVATE_CREDENTIAL_MARKER"
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", secret_marker, "D4")),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertNotIn(secret_marker, result.get_json()["reply"])
        mock_openrouter.assert_not_called()

    def test_any_d4_segment_blocks_entire_memory_envelope(self):
        secret_marker = "PRIVATE_CREDENTIAL_MARKER"
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(
                segment("repository_result", "ordinary internal result", "D1", "repo-1"),
                segment("identity_result", secret_marker, "D4", "identity-1"),
            ),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertNotIn(secret_marker, result.get_json()["reply"])
        self.assertNotIn("ordinary internal result", result.get_json()["reply"])
        mock_openrouter.assert_not_called()

    def test_multiple_memory_segments_are_joined_and_returned_locally(self):
        first = "Bản ghi thứ nhất về AutoYouTube."
        second = "Bản ghi thứ hai về OAuth."
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(
                segment("repository_result", first, segment_id="repo-1"),
                segment("build_registry_result", second, segment_id="build-1"),
            ),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], first + "\n\n" + second)
        mock_openrouter.assert_not_called()

    def test_memory_context_segment_is_returned_locally(self):
        content = "Thông tin bộ nhớ nội bộ đã phân đoạn."
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("memory_context", content, "D1")),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], content)
        mock_openrouter.assert_not_called()

    def test_d0_memory_segment_is_returned_locally(self):
        content = "Nội dung công khai từ bộ nhớ."
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", content, "D0")),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], content)
        mock_openrouter.assert_not_called()

    def test_legacy_memory_endpoint_is_not_called(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", "local result")),
        ), patch.object(thamai_app.requests, "post") as mock_openrouter, patch.object(
            thamai_app.requests, "get", wraps=thamai_app.requests.get
        ) as mock_get:
            self.post_chat()

        requested_urls = [call.args[0] for call in mock_get.call_args_list]
        self.assertNotIn(thamai_app.MEMORY_URL, requested_urls)
        self.assertTrue(
            all(not url.rstrip("/").endswith("/memory") for url in requested_urls)
        )
        mock_openrouter.assert_not_called()

    def test_governance_block_prevents_memory_and_openrouter_calls(self):
        with patch.object(
            thamai_app,
            "load_governance_policy",
            return_value={"status": "BLOCK", "reason": "test"},
        ), patch.object(
            thamai_app, "fetch_memory_segments"
        ) as mock_memory, patch.object(
            thamai_app.requests, "post"
        ) as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 503)
        mock_memory.assert_not_called()
        mock_openrouter.assert_not_called()

    def test_blank_message_does_not_call_memory_or_openrouter(self):
        with patch.object(
            thamai_app, "fetch_memory_segments"
        ) as mock_memory, patch.object(
            thamai_app.requests, "post"
        ) as mock_openrouter:
            result = self.post_chat("")

        self.assertEqual(result.status_code, 400)
        mock_memory.assert_not_called()
        mock_openrouter.assert_not_called()

    def test_empty_formatted_memory_reply_allows_only_d0_question_fallback(self):
        response = openrouter_response()
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(
                segment("repository_result", "==========\nKẾT QUẢ", "UNKNOWN", "repo-empty"),
                segment("user_input", self.question, "D0", "input-1"),
            ),
        ), patch.object(
            thamai_app.requests, "post", return_value=response
        ) as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["reply"], "OpenRouter fallback response")
        payload = mock_openrouter.call_args.kwargs["json"]
        self.assertIn(self.question, payload["messages"][1]["content"])
        self.assertNotIn("KẾT QUẢ", payload["messages"][1]["content"])

    def test_memory_client_receives_exact_question(self):
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", "local result")),
        ) as mock_memory:
            self.post_chat()

        mock_memory.assert_called_once_with(self.question, timeout=15)

    def test_memory_result_keeps_legacy_reply_contract(self):
        content = "Kết quả nội bộ."
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("repository_result", content)),
        ):
            result = self.post_chat()

        self.assertEqual(set(result.get_json().keys()), {"reply"})
        self.assertEqual(result.get_json()["reply"], content)

    def test_unknown_segment_content_is_never_in_openrouter_payload(self):
        secret_marker = "PRIVATE_UNKNOWN_SEGMENT_MARKER"
        with patch.object(
            thamai_app,
            "fetch_memory_segments",
            return_value=envelope(segment("user_input", self.question, "D0", "input-1"),
                                  segment("repository_result", secret_marker, "UNKNOWN", "repo-1")),
        ), patch.object(
            thamai_app.requests, "post"
        ) as mock_openrouter:
            result = self.post_chat()

        self.assertEqual(result.get_json()["reply"], secret_marker)
        mock_openrouter.assert_not_called()


if __name__ == "__main__":
    unittest.main()
