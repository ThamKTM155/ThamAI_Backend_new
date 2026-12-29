import unittest

from utils.internal_auth import (
    InternalAuthConfigurationError,
    TOKEN_ENV_VAR,
    get_configured_internal_token,
    verify_internal_authorization,
)


VALID_TOKEN = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"


class TestInternalAuthServer(unittest.TestCase):
    def test_accepts_exact_valid_bearer_header(self):
        self.assertTrue(
            verify_internal_authorization(
                f"Bearer {VALID_TOKEN}", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_wrong_token(self):
        wrong = "Z" + VALID_TOKEN[1:]
        self.assertFalse(
            verify_internal_authorization(
                f"Bearer {wrong}", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_missing_header(self):
        self.assertFalse(
            verify_internal_authorization(None, expected_token=VALID_TOKEN)
        )

    def test_rejects_empty_header(self):
        self.assertFalse(
            verify_internal_authorization("", expected_token=VALID_TOKEN)
        )

    def test_rejects_basic_scheme(self):
        self.assertFalse(
            verify_internal_authorization(
                f"Basic {VALID_TOKEN}", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_lowercase_scheme(self):
        self.assertFalse(
            verify_internal_authorization(
                f"bearer {VALID_TOKEN}", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_extra_prefix_whitespace(self):
        self.assertFalse(
            verify_internal_authorization(
                f"Bearer  {VALID_TOKEN}", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_trailing_whitespace(self):
        self.assertFalse(
            verify_internal_authorization(
                f"Bearer {VALID_TOKEN} ", expected_token=VALID_TOKEN
            )
        )

    def test_rejects_non_ascii_supplied_token_without_raising(self):
        supplied = VALID_TOKEN[:-1] + "é"
        self.assertFalse(
            verify_internal_authorization(
                f"Bearer {supplied}", expected_token=VALID_TOKEN
            )
        )

    def test_missing_server_token_fails_closed(self):
        with self.assertRaises(InternalAuthConfigurationError):
            verify_internal_authorization("Bearer anything", environ={})

    def test_empty_server_token_fails_closed(self):
        with self.assertRaises(InternalAuthConfigurationError):
            verify_internal_authorization(
                "Bearer anything", environ={TOKEN_ENV_VAR: ""}
            )

    def test_short_server_token_fails_closed(self):
        with self.assertRaises(InternalAuthConfigurationError):
            get_configured_internal_token(environ={TOKEN_ENV_VAR: "short"})

    def test_non_ascii_server_token_fails_closed(self):
        with self.assertRaises(InternalAuthConfigurationError):
            get_configured_internal_token(
                environ={TOKEN_ENV_VAR: VALID_TOKEN[:-1] + "é"}
            )

    def test_server_token_is_not_trimmed(self):
        with self.assertRaises(InternalAuthConfigurationError):
            get_configured_internal_token(
                environ={TOKEN_ENV_VAR: " " + VALID_TOKEN}
            )

    def test_reads_expected_token_from_environment(self):
        self.assertEqual(
            get_configured_internal_token(environ={TOKEN_ENV_VAR: VALID_TOKEN}),
            VALID_TOKEN,
        )


if __name__ == "__main__":
    unittest.main()
