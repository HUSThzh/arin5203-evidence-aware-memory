import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from memorylab.data import save_json
from memorylab.experiment import run
from memorylab.llm import ChatClient, HKUST_BASE_URL, HKUST_MODEL, NoRedirect, read_key_file


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.loader = patch("memorylab.llm.load_env")
        self.loader.start()
        self.addCleanup(self.loader.stop)
        self.primary = "fake-primary-value-for-tests"
        self.secondary = "fake-secondary-value-for-tests"
        self.key_file = self.root / "local-credentials"
        self.key_file.write_text(f"Primary key\n{self.primary}\n\nSecondary key\n{self.secondary}\n")

    def client(self, **kwargs):
        return ChatClient(cache_dir=self.root / "cache", key_file=self.key_file, **kwargs)

    def response(self, model=HKUST_MODEL):
        return io.BytesIO(json.dumps({"model": model, "id": "mock-request", "usage": {"prompt_tokens": 10},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(
                {"abstain": True, "answer": "", "citations": []})}}]}).encode())

    def test_portal_file_selects_primary_or_secondary(self):
        self.assertEqual(read_key_file(self.key_file), self.primary)
        self.assertEqual(read_key_file(self.key_file, "secondary"), self.secondary)

    def test_raw_and_inline_key_formats(self):
        self.key_file.write_text(self.primary + "\n")
        self.assertEqual(read_key_file(self.key_file), self.primary)
        with self.assertRaises(RuntimeError):
            read_key_file(self.key_file, "secondary")
        self.key_file.write_text(f"Primary key: {self.primary}\nSecondary key = {self.secondary}")
        self.assertEqual(read_key_file(self.key_file, "secondary"), self.secondary)

    def test_invalid_file_does_not_echo_secrets(self):
        self.key_file.write_text(f"Primary key\n{self.primary}\n{self.secondary}")
        with self.assertRaises(RuntimeError) as error:
            read_key_file(self.key_file)
        self.assertNotIn(self.primary, str(error.exception))
        self.assertNotIn(self.secondary, str(error.exception))

    def test_missing_key_is_a_clear_local_error(self):
        self.key_file.unlink()
        with self.assertRaisesRegex(RuntimeError, "Cannot read HKUST key file"):
            self.client().call("Return JSON", "question", "answer", set())

    def test_relative_key_path_uses_project_root(self):
        with patch("memorylab.llm.PROJECT_ROOT", self.root / "repo"):
            client = ChatClient(cache_dir=self.root / "cache", key_file="../local-credentials")
            self.assertEqual(client._key(), self.primary)

    def test_default_school_provider_ignores_direct_provider_key(self):
        os.environ["DEEPSEEK_API_KEY"] = "another-fake-direct-key"
        client = self.client()
        self.assertEqual(client.provider, "hkust")
        self.assertEqual(client.model, HKUST_MODEL)
        self.assertEqual(client._key(), self.primary)
        os.environ["HKUST_API_KEY_SLOT"] = "secondary"
        self.assertEqual(client._key(), self.secondary)

    def test_school_headers_payload_cache_and_metadata_have_no_key(self):
        client = self.client()
        with patch.object(client.opener, "open", return_value=self.response()) as request:
            record = client.call("Return JSON", "question", "answer", set())
        req = request.call_args.args[0]
        self.assertEqual(req.full_url, HKUST_BASE_URL + "/chat/completions")
        headers = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers["api-key"], self.primary)
        self.assertNotIn("authorization", headers)
        self.assertNotIn("thinking", json.loads(req.data))
        serialized = json.dumps([record, client.public_config()])
        serialized += "".join(p.read_text() for p in client.cache_dir.glob("*.json"))
        for secret in [self.primary, self.secondary, str(self.key_file)]:
            self.assertNotIn(secret, serialized)
        self.key_file.unlink()
        with patch.object(client.opener, "open") as request:
            self.assertTrue(client.call("Return JSON", "question", "answer", set())["cache_hit"])
            request.assert_not_called()

    def test_explicit_direct_provider_keeps_bearer_and_thinking_parameters(self):
        os.environ["DEEPSEEK_API_KEY"] = self.primary
        client = self.client(provider="deepseek")
        with patch.object(client.opener, "open", return_value=self.response("deepseek-flash")) as request:
            client.call("Return JSON", "question", "answer", set())
        req = request.call_args.args[0]
        headers = {k.lower(): v for k, v in req.header_items()}
        self.assertEqual(headers["authorization"], "Bearer " + self.primary)
        self.assertNotIn("api-key", headers)
        self.assertEqual(json.loads(req.data)["thinking"], {"type": "disabled"})

    def test_error_body_and_headers_are_not_exposed(self):
        client = self.client()
        error = urllib.error.HTTPError(HKUST_BASE_URL, 401, self.primary,
                                      {"api-key": self.primary}, io.BytesIO(self.primary.encode()))
        with patch.object(client.opener, "open", side_effect=error), self.assertRaises(RuntimeError) as raised:
            client.call("Return JSON", "question", "answer", set())
        self.assertIn("401", str(raised.exception))
        self.assertNotIn(self.primary, str(raised.exception))
        self.assertEqual(list(client.cache_dir.glob("*.json")), [])

    def test_cache_is_separate_even_with_identical_model_endpoint_and_parameters(self):
        os.environ["DEEPSEEK_API_KEY"] = self.primary
        school = self.client(model="shared", base_url=HKUST_BASE_URL)
        direct = self.client(provider="deepseek", model="shared", base_url=HKUST_BASE_URL)
        with patch.object(direct, "parameters", return_value=school.parameters()):
            with patch.object(school.opener, "open", return_value=self.response()):
                school.call("Return JSON", "question", "answer", set())
            with patch.object(direct.opener, "open", return_value=self.response()) as request:
                record = direct.call("Return JSON", "question", "answer", set())
                self.assertFalse(record["cache_hit"])
                request.assert_called_once()
        self.assertEqual(len(list(school.cache_dir.glob("*.json"))), 2)

    def test_changed_provider_cannot_overwrite_historical_run(self):
        out = self.root / "old-run"
        save_json(out / "run.json", {"config": {"base_url": "https://api.deepseek.com"}})
        (out / "predictions.jsonl").write_text("historical record\n")
        with patch("memorylab.experiment.ChatClient", return_value=self.client()):
            with self.assertRaisesRegex(ValueError, "configuration differs"):
                run({"manifest_id": "test", "questions": []}, out)
        self.assertEqual((out / "predictions.jsonl").read_text(), "historical record\n")
        self.assertFalse((out / "manifest.json").exists())

    def test_api_key_not_forwarded_to_redirected_endpoint(self):
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.invalid"))
        for address in ["http://example.invalid", "https://name:password@example.invalid", "https://example.invalid/?api-key=test"]:
            with self.assertRaises(ValueError):
                self.client(base_url=address)


if __name__ == "__main__":
    unittest.main()
