"""Comparative evidence report regression tests. No network."""
import copy
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest
import compare_evidence as c
import observatory as o
import evidence_matrix as m

class Tests(unittest.TestCase):
    def setUp(self):self.left,self.right=c.demo_bundles()
    def test_demo_counts(self):
        r=c.demo()
        self.assertEqual(r["cohort"],{"common_unique_addresses":6,"comparable_unique_rows":5,
                       "ambiguous_duplicate_addresses":1,"entered_sample":1,"left_sample":1})
        self.assertEqual(r["review_eligibility_lost"],4)
        self.assertEqual(r["review_eligibility_gained"],1)
        self.assertEqual(sum(v["count"] for v in r["rpc_transitions"]),5)
        self.assertEqual(sum(v["count"] for v in r["disposition_transitions"]),5)
        self.assertEqual(r["market_flags_added"],{"invalid_price":1})
    def test_review_actions(self):
        self.assertEqual(c.demo()["review_tasks_on_matched_rows"],{
           "inspect_market_record":1,"inspect_rpc_slot_and_metadata":1,
           "obtain_usable_rpc_evidence":1,"recheck_reported_absence":1,"retain_for_review":1})
    def test_chronological(self):
        with self.assertRaises(ValueError):c.compare(self.right,self.left)
        with self.assertRaises(ValueError):c.compare(self.left,self.left)
    def test_duplicate_exclusion(self):
        r=c.demo()
        self.assertNotIn("sample-07",[x["sample"] for x in r["matched_rows"]])
    def test_invalid_not_matched(self):
        self.left["snapshot"]["data"].append({"attributes":{"address":"not-a-pubkey"}})
        self.right["snapshot"]["data"].append({"attributes":{"address":"not-a-pubkey"}})
        r=c.compare(self.left,self.right)
        self.assertEqual(r["before"]["invalid_address_rows"],1)
        self.assertEqual(r["after"]["invalid_address_rows"],1)
        self.assertEqual(r["cohort"]["comparable_unique_rows"],5)
    def test_reorder_with_corresponding_rpc_values(self):
        expected=c.compare(self.left,self.right)
        b=copy.deepcopy(self.right)
        old=o.good_addresses(b["snapshot"])
        b["snapshot"]["data"].reverse()
        new=o.good_addresses(b["snapshot"])
        for src in b["sources"]:
            vals=src["response"]["result"]["value"]
            mapping=dict(zip(old,vals))
            src["addresses"]=new
            src["response"]["result"]["value"]=[mapping[a] for a in new]
        b["sources"].reverse()
        self.assertEqual(c.compare(self.left,b),expected)
    def test_market_and_rpc_issues_both_visible(self):
        b=copy.deepcopy(self.right)
        addr="1"*32
        row=next(x for x in b["snapshot"]["data"] if x["attributes"]["address"]==addr)
        row["attributes"]["base_token_price_usd"]="NaN"
        r=c.compare(self.left,b)
        target=next(x for x in r["matched_rows"] if x["sample"]=="sample-01")
        self.assertEqual(set(target["review_tasks"]),{"inspect_market_record","inspect_rpc_slot_and_metadata"})
        self.assertEqual(target["after_rpc"],"same_slot_conflict")
    def test_no_addresses_or_price_values(self):
        j=json.dumps(c.demo())
        self.assertNotIn("1"*32,j)
        self.assertNotIn("1.25",j)
        self.assertNotIn("base_token_price_usd",j)
    def test_empty_samples(self):
        for b in (self.left,self.right):
            b["snapshot"]["data"]=[];b["sources"]=[]
        r=c.compare(self.left,self.right)
        self.assertEqual(r["cohort"]["comparable_unique_rows"],0)
        self.assertEqual(r["matched_rows"],[])
    def test_disjoint_samples(self):
        b=copy.deepcopy(self.right)
        b["snapshot"]["data"]=[{"attributes":{"address":"1"*31+"9","base_token_price_usd":"1","reserve_in_usd":"1"}}]
        b["sources"]=[]
        r=c.compare(self.left,b)
        self.assertEqual(r["cohort"]["comparable_unique_rows"],0)
        self.assertEqual(r["cohort"]["entered_sample"],1)
        self.assertEqual(r["cohort"]["left_sample"],7)
    def test_no_sources(self):
        self.right["sources"]=[]
        r=c.compare(self.left,self.right)
        self.assertEqual(r["after"]["accepted_sources"],0)
        self.assertTrue(all(x["after_rpc"]=="unavailable" for x in r["matched_rows"]))
    def test_import_only_and_mixed_mode_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"pair.json"
            p.write_text(json.dumps({"before":self.left,"after":self.right}))
            with self.assertRaises(ValueError):c.read_import(p)
            self.left["snapshot"]["source_mode"]="live_coingecko"
            for s in self.left["sources"]:s["mode"]="imported_unverified"
            with self.assertRaises(ValueError):c.compare(self.left,self.right)
            self.right["snapshot"]["source_mode"]="live_coingecko"
            for s in self.right["sources"]:s["mode"]="imported_unverified"
            p.write_text(json.dumps({"before":self.left,"after":self.right}))
            self.assertEqual(c.read_import(p)["mode"],"imported_unverified")
    def test_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"pair.json";p.write_text('{"before":{},"before":{}}')
            with self.assertRaises(ValueError):c.read_import(p)
    def test_removed_flag(self):
        a=copy.deepcopy(self.left)
        a["snapshot"]["data"][3]["attributes"]["reserve_in_usd"]="-1"
        r=c.compare(a,self.right)
        self.assertEqual(r["market_flags_removed"],{"invalid_reserve":1})

if __name__=="__main__":unittest.main()
