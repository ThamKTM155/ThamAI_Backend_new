import hashlib
from pathlib import Path

POLICY_PATH = (
    Path(__file__).resolve().parent.parent
    / "policies"
    / "THAMAI_GOV_001_AI_RESPONSIBILITY_POLICY_V1.md"
)

EXPECTED_SHA256 = (
    "27B2241AE6E97B425AB9E1191F600B5AA33B44051AD76EC342DF5114B1BF79AF"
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

        actual_hash = hashlib.sha256(
            POLICY_PATH.read_bytes()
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
