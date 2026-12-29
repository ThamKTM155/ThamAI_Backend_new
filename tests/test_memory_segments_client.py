import unittest
from unittest.mock import MagicMock, patch

import requests

from utils.memory_segments_client import (
    MEMORY_SEGMENTS_URL,
    TOKEN_ENV_VAR,
    MemorySegmentsClientError,
    fetch_memory_segments,
)


VALID_TOKEN = "T" * 43
REQUEST_ID = "SEG004-UNIT-TEST-001"


def valid_envelope(request_id=REQUEST_ID):
    return {
        "schema_version": "tham.segment.v1",
        "request_id": request_id,
        "segments": [
            {
                "segment_id": "seg_test_001",
                "kind": "user_input",
                "content": "test question",
                "declared_data_class": "UNKNOWN",
                "provenance": {
                    "system": "MemoryAI",
                    "component": "user_input_adapter",
                    "source_endpoint": "/memory/segments",
                },
            }
        ],
    }


class TestMemorySegmentsClient(unittest.TestCase):
    def setUp(self):
        self.environ = {TOKEN_ENV_VAR: VALID_TOKEN}
        self.response = MagicMock()
        self.response.status_code = 200
        self.response.json.return_value = valid_envelope()

    @patch("utils.memory_segments_client.requests.post")
    def test_sends_authenticated_request_and_returns_valid_envelope(self, mock_post):
        mock_post.return_value = self.response

        result = fetch_memory_segments(
            "test question",
            request_id=REQUEST_ID,
            environ=self.environ,
        )

        self.assertEqual(result, valid_envelope())
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], MEMORY_SEGMENTS_URL)
        self.assertEqual(kwargs["headers"]["Authorization"], f"Bearer {VALID_TOKEN}")
        self.assertEqual(kwargs["json"], {
            "question": "test question",
            "request_id": REQUEST_ID,
        })
        self.assertEqual(kwargs["timeout"], 15)

    @patch("utils.memory_segments_client.requests.post")
    def test_generates_request_id_when_not_supplied(self, mock_post):
        mock_post.return_value = self.response
        self.response.json.return_value = valid_envelope("generated-id")

        # Pin UUID generation to make the assertion deterministic.
        with patch("utils.memory_segments_client.uuid.uuid4") as mock_uuid:
            mock_uuid.return_value.hex = "generated-id"
            result = fetch_memory_segments("test question", environ=self.environ)

        self.assertEqual(result["request_id"], "generated-id")
        self.assertEqual(mock_post.call_args.kwargs["json"]["request_id"], "generated-id")

    @patch("utils.memory_segments_client.requests.post")
    def test_missing_token_fails_before_network_call(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("test question", environ={})
        self.assertEqual(caught.exception.code, "INTERNAL_AUTH_NOT_CONFIGURED")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_short_token_fails_before_network_call(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("test question", environ={TOKEN_ENV_VAR: "short"})
        self.assertEqual(caught.exception.code, "INTERNAL_AUTH_CONFIGURATION_INVALID")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_non_ascii_token_fails_before_network_call(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("test question", environ={TOKEN_ENV_VAR: "T" * 42 + "é"})
        self.assertEqual(caught.exception.code, "INTERNAL_AUTH_CONFIGURATION_INVALID")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_token_with_whitespace_fails_before_network_call(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("test question", environ={TOKEN_ENV_VAR: " " + VALID_TOKEN})
        self.assertEqual(caught.exception.code, "INTERNAL_AUTH_CONFIGURATION_INVALID")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_blank_question_is_rejected_before_network_call(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("   ", environ=self.environ)
        self.assertEqual(caught.exception.code, "INVALID_QUESTION")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_invalid_request_id_is_rejected(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=" ", environ=self.environ)
        self.assertEqual(caught.exception.code, "INVALID_REQUEST_ID")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_invalid_timeout_is_rejected(self, mock_post):
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, timeout=0, environ=self.environ)
        self.assertEqual(caught.exception.code, "INVALID_TIMEOUT")
        mock_post.assert_not_called()

    @patch("utils.memory_segments_client.requests.post")
    def test_network_error_is_mapped_to_safe_error(self, mock_post):
        mock_post.side_effect = requests.Timeout("sensitive network detail")
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("test question", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_UNAVAILABLE")
        self.assertNotIn("sensitive", str(caught.exception))

    @patch("utils.memory_segments_client.requests.post")
    def test_401_is_mapped_to_auth_rejected(self, mock_post):
        self.response.status_code = 401
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_AUTH_REJECTED")

    @patch("utils.memory_segments_client.requests.post")
    def test_503_is_mapped_to_auth_not_configured(self, mock_post):
        self.response.status_code = 503
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_AUTH_NOT_CONFIGURED")

    @patch("utils.memory_segments_client.requests.post")
    def test_other_http_error_is_mapped_to_safe_error(self, mock_post):
        self.response.status_code = 500
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_HTTP_ERROR")

    @patch("utils.memory_segments_client.requests.post")
    def test_invalid_json_is_rejected(self, mock_post):
        self.response.json.side_effect = ValueError("private response body")
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_INVALID_JSON")
        self.assertNotIn("private", str(caught.exception))

    @patch("utils.memory_segments_client.requests.post")
    def test_wrong_schema_is_rejected(self, mock_post):
        payload = valid_envelope()
        payload["schema_version"] = "wrong.schema"
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_SCHEMA_MISMATCH")

    @patch("utils.memory_segments_client.requests.post")
    def test_wrong_request_id_is_rejected(self, mock_post):
        self.response.json.return_value = valid_envelope("other-id")
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_REQUEST_ID_MISMATCH")

    @patch("utils.memory_segments_client.requests.post")
    def test_empty_segments_are_rejected(self, mock_post):
        payload = valid_envelope()
        payload["segments"] = []
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_SEGMENTS_INVALID")

    @patch("utils.memory_segments_client.requests.post")
    def test_unknown_segment_kind_is_rejected(self, mock_post):
        payload = valid_envelope()
        payload["segments"][0]["kind"] = "unrecognized_kind"
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_SEGMENT_KIND_INVALID")

    @patch("utils.memory_segments_client.requests.post")
    def test_unknown_data_class_literal_is_rejected_but_unknown_class_is_allowed(self, mock_post):
        payload = valid_envelope()
        payload["segments"][0]["declared_data_class"] = "NOT_A_CLASS"
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_DATA_CLASS_INVALID")

    @patch("utils.memory_segments_client.requests.post")
    def test_duplicate_segment_ids_are_rejected(self, mock_post):
        payload = valid_envelope()
        duplicate = dict(payload["segments"][0])
        payload["segments"].append(duplicate)
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_SEGMENT_ID_INVALID")

    @patch("utils.memory_segments_client.requests.post")
    def test_non_dict_envelope_is_rejected(self, mock_post):
        self.response.json.return_value = ["not", "an", "object"]
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_INVALID_RESPONSE")

    @patch("utils.memory_segments_client.requests.post")
    def test_non_string_content_is_rejected(self, mock_post):
        payload = valid_envelope()
        payload["segments"][0]["content"] = {"unexpected": "object"}
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_SEGMENT_CONTENT_INVALID")

    @patch("utils.memory_segments_client.requests.post")
    def test_non_dict_provenance_is_rejected(self, mock_post):
        payload = valid_envelope()
        payload["segments"][0]["provenance"] = "invalid"
        self.response.json.return_value = payload
        mock_post.return_value = self.response
        with self.assertRaises(MemorySegmentsClientError) as caught:
            fetch_memory_segments("q", request_id=REQUEST_ID, environ=self.environ)
        self.assertEqual(caught.exception.code, "MEMORYAI_PROVENANCE_INVALID")


if __name__ == "__main__":
    unittest.main()
