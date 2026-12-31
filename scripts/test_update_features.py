import json
from pathlib import Path
import tempfile
import unittest
from update_features import update, upstream_hledger, upstream_ngrok

class Updates(unittest.TestCase):
    def test_candidates(self):
        self.assertEqual(upstream_ngrok("1:3.39.16-1"), {"version": "3.39.16"})
        release = {"tag_name": "2.0.4", "assets": [{"name": "hledger-linux-x64.tar.gz", "digest": "sha256:" + "a"*64}]}
        self.assertEqual(upstream_hledger(release)["sha256"], "a"*64)
        release["prerelease"] = True
        with self.assertRaises(ValueError):
            upstream_hledger(release)

    def test_feature_version_bumps_and_downgrades(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "src/ngrok"
            directory.mkdir(parents=True)
            pin = directory / "upstream.json"
            meta = directory / "devcontainer-feature.json"
            pin.write_text(json.dumps({"version": "3.39.16"}))
            meta.write_text(json.dumps({"version": "3.2.0", "options": {"version": {"proposals": ["auto", "3.39.16"]}}}))
            self.assertFalse(update(root, "ngrok", {"version": "3.39.16"}))
            self.assertTrue(update(root, "ngrok", {"version": "3.39.17"}))
            self.assertEqual(json.loads(meta.read_text())["version"], "3.2.1")
            self.assertTrue(update(root, "ngrok", {"version": "4.0.0"}))
            self.assertEqual(json.loads(meta.read_text())["version"], "4.0.0")
            with self.assertRaises(ValueError):
                update(root, "ngrok", {"version": "3.39.16"})

if __name__ == "__main__":
    unittest.main()
