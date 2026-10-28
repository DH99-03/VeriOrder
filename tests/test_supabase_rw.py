import json
import unittest

from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.supabase_rw import SupabaseRw


class Fake:
    def __init__(self, status=200, body=None):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers), data))
        return self.status, self.body


def rw(status=200, body=None):
    fake = Fake(status, body)
    return SupabaseRw("https://x.supabase.co", "sb_secret_T", transport=fake), fake


class WriteTest(unittest.TestCase):
    def test_insert_posts_json_and_asks_for_the_stored_row(self):
        client, fake = rw(body=[{"id": "1"}])
        self.assertEqual(client.insert("outbound_mails", {"body": "안녕"}), [{"id": "1"}])
        method, url, headers, data = fake.calls[0]
        self.assertEqual((method, url), ("POST", "https://x.supabase.co/rest/v1/outbound_mails"))
        self.assertEqual(headers["Prefer"], "return=representation")
        self.assertEqual(json.loads(data), {"body": "안녕"})

    def test_patch_filters_and_returns_nothing_when_no_row_matched(self):
        client, fake = rw(body=[])
        self.assertEqual(client.patch("outbound_mails", {"status": "sent"}, id="eq.1", status="eq.approved"), [])
        self.assertEqual(fake.calls[0][:2], ("PATCH", "https://x.supabase.co/rest/v1/outbound_mails?id=eq.1&status=eq.approved"))

    def test_patch_and_delete_without_a_filter_are_refused(self):
        client, fake = rw()
        with self.assertRaises(ValueError):
            client.patch("outbound_mails", {"status": "sent"})
        with self.assertRaises(ValueError):
            client.delete("outbound_mails")
        self.assertEqual(fake.calls, [])

    def test_refusal_becomes_a_supabase_error(self):
        client, _ = rw(403, {"code": "42501", "message": "forbidden: 권한"})
        with self.assertRaises(SupabaseError) as caught:
            client.insert("t", {})
        self.assertEqual(caught.exception.reason, "forbidden")


class StorageTest(unittest.TestCase):
    def client(self, status=200, body=b""):
        calls = []

        def transport(method, url, headers, data):
            calls.append((method, url, dict(headers), data))
            return status, body

        return SupabaseRw("https://x.supabase.co", "sb_secret_T", storage_transport=transport), calls

    def test_upload_sends_raw_bytes_to_the_bucket_path_and_overwrites(self):
        client, calls = self.client()
        client.storage_upload("mail-raw", "id 1/original.eml", b"raw", "message/rfc822")
        method, url, headers, data = calls[0]
        self.assertEqual((method, url, data), ("POST", "https://x.supabase.co/storage/v1/object/mail-raw/id%201/original.eml", b"raw"))
        self.assertEqual((headers["Content-Type"], headers["x-upsert"], headers["apikey"]), ("message/rfc822", "true", "sb_secret_T"))

    def test_download_returns_the_bytes(self):
        client, calls = self.client(body=b"raw")
        self.assertEqual(client.storage_download("mail-raw", "a/original.eml"), b"raw")
        self.assertNotIn("Content-Type", calls[0][2])

    def test_storage_refusal_becomes_a_supabase_error(self):
        client, _ = self.client(404, b'{"statusCode":"404","error":"not_found","message":"Object not found"}')
        with self.assertRaises(SupabaseError) as caught:
            client.storage_download("mail-raw", "x")
        self.assertEqual((caught.exception.http_status, caught.exception.code), (404, "404"))


if __name__ == "__main__":
    unittest.main()
