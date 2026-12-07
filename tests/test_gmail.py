import unittest

from tracker_digest.gmail import (
    CLIENT_SECRET_SERVICE,
    REFRESH_TOKEN_SERVICE,
    SCOPES,
    KeychainError,
    authorize,
    create_draft,
    read_keychain_secret,
    write_keychain_secret,
)


class FakeDraftsResource:
    def __init__(self):
        self.calls = []

    def create(self, userId, body):
        self.calls.append({"userId": userId, "body": body})
        return _FakeRequest({"id": "draft-1"})


class _FakeRequest:
    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class FakeUsersResource:
    def __init__(self, drafts):
        self._drafts = drafts

    def drafts(self):
        return self._drafts


class FakeGmailClient:
    """Stands in for the object googleapiclient.discovery.build() returns."""

    def __init__(self):
        self.drafts_resource = FakeDraftsResource()

    def users(self):
        return FakeUsersResource(self.drafts_resource)


class TestCreateDraft(unittest.TestCase):
    def test_creates_exactly_one_draft_with_the_raw_message(self):
        client = FakeGmailClient()
        result = create_draft(client, "b64url-raw-message")

        self.assertEqual(len(client.drafts_resource.calls), 1)
        call = client.drafts_resource.calls[0]
        self.assertEqual(call["userId"], "me")
        self.assertEqual(call["body"], {"message": {"raw": "b64url-raw-message"}})
        self.assertEqual(result, {"id": "draft-1"})


class TestReadKeychainSecret(unittest.TestCase):
    def test_returns_the_secret_the_runner_prints(self):
        def fake_runner(args, **kwargs):
            self.assertIn("find-generic-password", args)
            self.assertIn("tracker-digest-gmail", args)
            return _FakeCompleted(stdout="the-secret\n", returncode=0)

        secret = read_keychain_secret("tracker-digest-gmail", runner=fake_runner)
        self.assertEqual(secret, "the-secret")

    def test_missing_item_raises_a_clear_error(self):
        def fake_runner(args, **kwargs):
            return _FakeCompleted(stdout="", returncode=44)

        with self.assertRaises(KeychainError):
            read_keychain_secret("tracker-digest-gmail-token", runner=fake_runner)


class _FakeCompleted:
    def __init__(self, stdout, returncode):
        self.stdout = stdout
        self.returncode = returncode


class TestWriteKeychainSecret(unittest.TestCase):
    def test_passes_secret_via_stdin_hex_not_cli_argv(self):
        calls = []

        def fake_runner(args, **kwargs):
            calls.append((args, kwargs))
            return _FakeCompleted(stdout="", returncode=0)

        secret = '{"installed": {"client_secret": "shh-refresh-token"}}'
        write_keychain_secret("tracker-digest-gmail-token", secret, runner=fake_runner)

        self.assertEqual(len(calls), 1)
        args, kwargs = calls[0]
        self.assertEqual(args, ["security", "-i"])
        self.assertNotIn(secret, " ".join(args))
        self.assertNotIn("shh-refresh-token", " ".join(args))

        stdin_cmd = kwargs["input"]
        self.assertIn("add-generic-password", stdin_cmd)
        self.assertIn('"tracker-digest-gmail-token"', stdin_cmd)
        self.assertIn("-X " + secret.encode("utf-8").hex(), stdin_cmd)
        self.assertIn("-U", stdin_cmd)

    def test_nonzero_exit_raises_keychain_error(self):
        def fake_runner(args, **kwargs):
            return _FakeCompleted(stdout="", returncode=1)

        with self.assertRaises(KeychainError):
            write_keychain_secret("tracker-digest-gmail-token", "value", runner=fake_runner)

    def test_missing_security_binary_raises_keychain_error(self):
        def fake_runner(args, **kwargs):
            raise FileNotFoundError("security")

        with self.assertRaises(KeychainError):
            write_keychain_secret("tracker-digest-gmail-token", "value", runner=fake_runner)


class TestAuthorize(unittest.TestCase):
    def test_runs_the_flow_then_stores_both_secrets_under_their_service_names(self):
        writes = []

        def fake_write_secret(service, secret, runner=None):
            writes.append((service, secret))

        def fake_flow_runner(client_secret_json, scopes):
            self.assertEqual(client_secret_json, '{"installed": {"client_id": "x"}}')
            self.assertEqual(scopes, SCOPES)
            return "fresh-refresh-token"

        authorize(
            '{"installed": {"client_id": "x"}}',
            flow_runner=fake_flow_runner,
            write_secret=fake_write_secret,
        )

        self.assertEqual(
            writes,
            [
                (CLIENT_SECRET_SERVICE, '{"installed": {"client_id": "x"}}'),
                (REFRESH_TOKEN_SERVICE, "fresh-refresh-token"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
