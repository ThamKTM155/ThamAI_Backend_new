import hashlib
from pathlib import Path

POLICY_PATH = (
    Path(__file__).resolve().parent.parent
    / "policies"
    / "THAMAI_GOV_001_AI_RESPONSIBILITY_POLICY_V1.md"
)

EXPECTED_SHA256 = (
    "90BB2473F7371932E9D7D9F701E934873C2B68C9D9AFB82BF67E39254DD584C9"
)


def load_governance_policy():
    if not POLICY_PATH.is_file():
        return {
            "status": "BLOCK",
            "reason": "THAMAI-GOV-001 policy file is missing"
        }

    try:
        content = POLICY_PATH.read_text(encoding="utf-8")

        if not content.strip():
            return {
                "status": "BLOCK",
                "reason": "THAMAI-GOV-001 policy is empty"
            }

        normalized_content = content.replace("\r\n", "\n").replace("\r", "\n")

        actual_hash = hashlib.sha256(
            normalized_content.encode("utf-8")
        ).hexdigest().upper()

        if actual_hash != EXPECTED_SHA256:
            return {
                "status": "BLOCK",
                "reason": "THAMAI-GOV-001 SHA256 mismatch"
            }

        return {
            "status": "READY",
            "policy": content,
            "sha256": actual_hash
        }

    except (OSError, UnicodeError) as exc:
        return {
            "status": "BLOCK",
            "reason": "Cannot read THAMAI-GOV-001 policy: "
                      + str(exc)
        }
