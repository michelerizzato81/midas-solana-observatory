"""Tests for the offline import and synthetic display."""
import json
import tempfile
import unittest
from pathlib import Path
import evidence_matrix as m
import observatory as o
import review_evidence_matrix as r

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"bundle.json"
        now=o.DEMO_TIME
        a="1"*32
        self.bundle={"as_of":now.isoformat(),
            "snapshot":{"source_mode":"live_coingecko","collected_at":now.isoformat(),
                        "data":[{"attributes":{"address":a,"base_token_price_usd":"1","reserve_in_usd":"10"}}]},
            "sources":[m.source([a],"declared-a","group-a",100,[{"owner":a,"executable":False}],now,mode="imported_unverified")]}
    def read(self):
        self.path.write_text(json.dumps(self.bundle))
        return r.read_import(self.path)
    def test_import_explicitly_unverified(self):
        self.assertEqual(self.read()["mode"],"imported_unverified")
    def test_import_rejects_mixed_mode(self):
        self.bundle["sources"][0]["mode"]="synthetic"
        with self.assertRaises(ValueError):self.read()
    def test_import_cannot_publish_synthetic_label(self):
        self.bundle["snapshot"]["source_mode"]="synthetic_fixture"
        with self.assertRaises(ValueError):self.read()
    def test_duplicate_json_key(self):
        self.path.write_text('{"snapshot":{},"snapshot":{}}')
        with self.assertRaises(ValueError):r.read_import(self.path)
    def test_nonstandard_json_constant(self):
        self.path.write_text('{"snapshot":NaN}')
        with self.assertRaises(ValueError):r.read_import(self.path)
    def test_size_bound(self):
        self.path.write_bytes(b" "* (r.MAX_IMPORT_BYTES+1))
        with self.assertRaises(ValueError):r.read_import(self.path)
    def test_render_refuses_imported_evidence(self):
        with self.assertRaises(ValueError):r.render(self.read())
    def test_render_matches_checked_demo(self):
        page=r.render(m.demo())
        self.assertEqual(page,(Path(r.__file__).parent/"docs/evidence-matrix.html").read_text())
        self.assertIn("Synthetic examples only",page)
        self.assertIn("Same-slot conflict",page)
        self.assertNotIn("<script",page)
        self.assertNotIn("1"*32,page)
    def test_escaped_labels(self):
        demo=m.demo()
        demo["source_status"][0]["source_id"]="<script>"
        self.assertIn("&lt;script&gt;",r.render(demo))
        self.assertNotIn("<script>",r.render(demo))

if __name__=="__main__":unittest.main()
