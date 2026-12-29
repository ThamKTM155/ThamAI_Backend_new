"""Safe client for ThamAI Backend -> MemoryAI Segment Envelope API.

This module only retrieves and validates MemoryAI envelopes. It does not
forward segment content to any external AI provider and does not log payloads,
credentials, response bodies, or exception details.
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Mapping

import requests


MEMORY_SEGMENTS_URL = "http://127.0.0.1:5005/memory/segments"
TOKEN_ENV_VAR = "THAMAI_INTERNAL_API_TOKEN"
MIN_TOKEN_LENGTH = 32
DEFAULT_TIMEOUT_SECONDS = 15
SCHEMA_VERSION = "tham.segment.v1"

ALLOWED_KINDS = {
    "user_input",
    "graph_result",
    "memory_context",
    "identity_result",
    "repository_result",
    "build_content_result",
    "build_registry_result",
    "legacy_composite",
}
ALLOWED_DATA_CLASSES = {"D0", "D1", "D2", "D3", "D4", "UNKNOWN"}
REQUIRED_SEGMENT_FIELDS = {
    "segment_id",
    "kind",
    "content",
    "declared_data_class",
    "provenance",
}


class MemorySegmentsClientError(RuntimeError):
    """Safe, non-sensitive error raised for client/configuration failures."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _load_token(environ: Mapping[str, str] | None = None) -> str:
    source = os.environ if environ is None else environ
    token = source.get(TOKEN_ENV_VAR)

    if not isinstance(token, str) or not token:
        raise MemorySegmentsClientError("INTERNAL_AUTH_NOT_CONFIGURED")
    if len(token) < MIN_TOKEN_LENGTH:
        raise MemorySegmentsClientError("INTERNAL_AUTH_CONFIGURATION_INVALID")
    if not token.isascii() or any(ord(char) < 33 or ord(char) > 126 for char in token):
        raise MemorySegmentsClientError("INTERNAL_AUTH_CONFIGURATION_INVALID")
    return token


def _validate_request(question: str, request_id: str, timeout: float) -> None:
    if not isinstance(question, str) or not question.strip():
        raise MemorySegmentsClientError("INVALID_QUESTION")
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128:
        raise MemorySegmentsClientError("INVALID_REQUEST_ID")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise MemorySegmentsClientError("INVALID_TIMEOUT")


def _validate_envelope(payload: Any, expected_request_id: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise MemorySegmentsClientError("MEMORYAI_INVALID_RESPONSE")

    if payload.get("schema_version") != SCHEMA_VERSION:
        raise MemorySegmentsClientError("MEMORYAI_SCHEMA_MISMATCH")

    if payload.get("request_id") != expected_request_id:
        raise MemorySegmentsClientError("MEMORYAI_REQUEST_ID_MISMATCH")

    segments = payload.get("segments")
    if not isinstance(segments, list) or not segments:
        raise MemorySegmentsClientError("MEMORYAI_SEGMENTS_INVALID")

    seen_ids: set[str] = set()
    for segment in segments:
        if not isinstance(segment, dict) or not REQUIRED_SEGMENT_FIELDS.issubset(segment):
            raise MemorySegmentsClientError("MEMORYAI_SEGMENT_INVALID")

        segment_id = segment.get("segment_id")
        kind = segment.get("kind")
        content = segment.get("content")
        data_class = segment.get("declared_data_class")
        provenance = segment.get("provenance")

        if not isinstance(segment_id, str) or not segment_id.strip() or segment_id in seen_ids:
            raise MemorySegmentsClientError("MEMORYAI_SEGMENT_ID_INVALID")
        seen_ids.add(segment_id)

        if not isinstance(kind, str) or kind not in ALLOWED_KINDS:
            raise MemorySegmentsClientError("MEMORYAI_SEGMENT_KIND_INVALID")
        if not isinstance(content, str):
            raise MemorySegmentsClientError("MEMORYAI_SEGMENT_CONTENT_INVALID")
        if not isinstance(data_class, str) or data_class not in ALLOWED_DATA_CLASSES:
            raise MemorySegmentsClientError("MEMORYAI_DATA_CLASS_INVALID")
        if not isinstance(provenance, dict):
            raise MemorySegmentsClientError("MEMORYAI_PROVENANCE_INVALID")

    # Preserve the validated source envelope unchanged; callers must still
    # enforce data-class / egress policy before using any segment externally.
    return payload


def fetch_memory_segments(
    question: str,
    *,
    request_id: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Fetch a validated Segment Envelope from the local MemoryAI API.

    Raises MemorySegmentsClientError with a stable, non-sensitive ``code``.
    No exception body, token, question, or segment content is written to logs.
    """
    effective_request_id = request_id or uuid.uuid4().hex
    _validate_request(question, effective_request_id, timeout)
    token = _load_token(environ=environ)

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    body = {
        "question": question,
        "request_id": effective_request_id,
    }

    try:
        response = requests.post(
            MEMORY_SEGMENTS_URL,
            headers=headers,
            json=body,
            timeout=timeout,
        )
    except requests.RequestException:
        raise MemorySegmentsClientError("MEMORYAI_UNAVAILABLE") from None

    if response.status_code == 401:
        raise MemorySegmentsClientError("MEMORYAI_AUTH_REJECTED")
    if response.status_code == 503:
        raise MemorySegmentsClientError("MEMORYAI_AUTH_NOT_CONFIGURED")
    if response.status_code != 200:
        raise MemorySegmentsClientError("MEMORYAI_HTTP_ERROR")

    try:
        payload = response.json()
    except ValueError:
        raise MemorySegmentsClientError("MEMORYAI_INVALID_JSON") from None

    return _validate_envelope(payload, effective_request_id)
