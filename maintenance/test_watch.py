import datetime as dt
import subprocess
import unittest
from unittest.mock import patch

import watch


class WatchTests(unittest.TestCase):
    now = dt.datetime(2026, 12, 19, tzinfo=dt.timezone.utc)
    release = dict(tag_name="v1.9.15-petlibro.1", published_at="2026-12-12T00:00:00Z",
                   prerelease=False, draft=False, immutable=True)

    def test_exact_week(self):
        for offset, result in [(-1, "waiting"), (0, "ready"), (1, "ready")]:
            now = self.now + dt.timedelta(seconds=offset)
            self.assertEqual(watch.camera_release(self.release, "a"*40, "b"*40, now, "a"*40), result)

    def test_mutable_release_needs_exact_reviewed_commit(self):
        release = self.release | dict(immutable=False)
        for reviewed in ["", "c"*40]:
            self.assertEqual(watch.camera_release(release, "a"*40, "b"*40, self.now, reviewed),
                             "verify release commit")
        self.assertEqual(watch.camera_release(release, "a"*40, "b"*40, self.now, "a"*40), "ready")

    def test_bulletin_requires_identifiers(self):
        with patch.object(subprocess, "check_output", return_value=b"no content"):
            with self.assertRaises(ValueError):
                watch.bulletin()

    def test_same_commit(self):
        self.assertEqual(watch.camera_release(self.release, "a"*40, "a"*40, self.now), "current")

    def test_annotated_tag(self):
        objects = [{"object": {"type": kind, "sha": letter*40}}
                   for kind, letter in [("tag", "a"), ("commit", "b")]]
        with patch.object(watch, "api", side_effect=objects) as lookup:
            self.assertEqual(watch.camera_commit(self.release["tag_name"]), "b"*40)
            self.assertIn("/git/ref/tags/", lookup.call_args_list[0].args[0])
            self.assertIn("/git/tags/", lookup.call_args_list[1].args[0])

    def test_unsafe_metadata(self):
        for field in [dict(prerelease=True), dict(draft=True), dict(tag_name="unexpected\noutput=x")]:
            with self.assertRaises(ValueError):
                watch.camera_release(self.release | field, "a"*40, "b"*40, self.now)
        with self.assertRaises(ValueError):
            watch.camera_release(self.release, "a"*40+"\n", "b"*40, self.now)

    def test_decoder_lines(self):
        self.assertEqual(watch.decoder_tags(["n10.1", "n9.9", "n7.0.10", "n7.0.9", "n11.0-rc1"]),
                         ("n7.0.10", "n10.1"))
        with self.assertRaises(ValueError):
            watch.decoder_tags(["n9.1"])

    def test_failed_checks_are_visible_and_independent(self):
        def offline(path):
            if path.endswith("/commits/HEAD"):
                return {"sha": "c"*40}
            raise subprocess.TimeoutExpired("gh", 45)
        with patch.object(watch, "api", offline), patch.object(watch, "bulletin", return_value="new"):
            alerts, notes, candidate = watch.report()
        self.assertEqual(len(alerts), 11)
        self.assertFalse(notes or candidate)
        self.assertIn("cccccccccc", alerts[-1])

    @patch.object(watch, "bulletin", lambda: watch.FFMPEG_CVES)
    @patch.dict(watch.os.environ, REVIEWED_SHA="e"*40)
    def test_security_and_stable_release(self):
        def fake(path):
            if "security-advisories" in path:
                return [dict(ghsa_id="GHSA-1234-5678-abcd", withdrawn_at=None)] if watch.CORE in path else []
            if "matching-refs" in path:
                return [{"ref": "refs/tags/" + t} for t in watch.DECODER_TAGS]
            if "commits/HEAD" in path:
                return {"sha": watch.REFERENCES[path.split("repos/")[1].split("/commits")[0]]}
            if "/git/ref/tags/" in path:
                return {"object": {"type": "commit", "sha": "e"*40}}
            if watch.CORE in path:
                return {"tag_name": watch.CORE_RELEASE}
            return self.release | dict(published_at="2020-01-01T00:00:00Z")
        with patch.object(watch, "api", fake), patch.object(watch, "pin", return_value="b"*40):
            alerts, notes, candidate = watch.report()
        self.assertIn("GHSA-", alerts[0])
        self.assertEqual((len(alerts), len(notes), candidate), (2, 5, "e"*40))


if __name__ == "__main__":
    unittest.main()
