import unittest, copy, json, os, re
from unittest.mock import patch
import observatory as o
class Tests(unittest.TestCase):
    def setUp(self):self.s,self.rpc=o.demo()
    def report(self):return o.report(self.s,self.rpc,o.DEMO_TIME)
    def test_base58(self):
        for x in ["1"*32,"1"*31+"2","So11111111111111111111111111111111111111112"]:self.assertTrue(o.pubkey(x))
        for x in [None,"0"*32,"1"*33,"z"*44,"2"*32]:self.assertFalse(o.pubkey(x))
    def test_sample(self):
        r=self.report()
        self.assertEqual((r["row_count"],r["unique_valid_addresses"],r["flagged_rows"]),(5,4,4))
        self.assertEqual(r["flag_counts"],{"duplicate_pool":1,"invalid_or_missing_price":1,"invalid_or_missing_reserve":1,"rpc_account_absent":1,"rpc_evidence_missing":1})
    def test_missing_rpc_is_not_absent(self):
        self.rpc["accounts"]={}
        r=self.report();self.assertEqual(r["rpc_counts"],{"not_checked":5})
        self.assertNotIn("rpc_account_absent",r["flag_counts"])
    def test_bad_key_length(self):
        self.s["data"][0]["attributes"]["address"]="2"*32
        self.assertIn("invalid_pubkey_length",self.report()["rows"][0]["flags"])
    def test_mode_separation(self):
        self.rpc["mode"]="live_solana_rpc"
        with self.assertRaises(ValueError):self.report()
        self.s["source_mode"]="live_coingecko";self.rpc["mode"]="synthetic_fixture"
        with self.assertRaises(ValueError):self.report()
    def test_live_requires_key(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError):o.fetch_market()
    def test_market_request(self):
        def fake(url,headers):
            self.assertEqual(url,o.MARKET);self.assertEqual(headers["x-cg-pro-api-key"],"synthetic-test-value")
            return {"data":self.s["data"]*8}
        with patch.dict(os.environ,{"COINGECKO_ANALYST_API_KEY":"synthetic-test-value"}):
            r=o.fetch_market(fake)
        self.assertEqual(len(r["data"]),20)
        self.assertNotIn("synthetic-test-value",json.dumps(r))
    def test_rpc_order(self):
        a,b=o.good_addresses(self.s)[:2]
        def fake(url,headers,body):
            self.assertEqual(url,o.RPC);self.assertEqual(body["method"],"getMultipleAccounts")
            self.assertEqual(body["params"][0],[a,b])
            self.assertEqual(body["params"][1]["commitment"],"finalized")
            return {"id":1,"result":{"context":{"slot":12},"value":[None,{"owner":a,"executable":False}]}}
        r=o.rpc_result([a,b],fake)
        self.assertEqual(r["accounts"][a]["state"],"absent_at_reported_slot")
        self.assertEqual(r["accounts"][b]["state"],"observed")
    def test_rpc_malformed_reply(self):
        a=o.good_addresses(self.s)[0]
        with self.assertRaises(ValueError):o.rpc_result([a],lambda *args:{"id":1,"result":{"context":{"slot":12},"value":[]}})
    def test_rpc_invalid_inputs(self):
        a=o.good_addresses(self.s)[0]
        with self.assertRaises(ValueError):o.rpc_result([a,a])
        with self.assertRaises(ValueError):o.rpc_result(["invalid"])
    def test_rpc_executable(self):
        self.rpc["accounts"]["1"*32]["executable"]=True
        self.assertIn("rpc_executable_account_review",self.report()["rows"][0]["flags"])
    def test_script_injection_escaped(self):
        self.s["data"][0]["attributes"]["name"]="</script><img src=x onerror=alert(1)>"
        page=o.dashboard(self.report())
        self.assertNotIn("</script><img",page)
        raw=re.search(r'<script id="report" type="application/json">(.*?)</script>',page,re.S).group(1)
        self.assertEqual(json.loads(raw)["rows"][0]["name"],self.s["data"][0]["attributes"]["name"])
    def test_live_without_rpc(self):
        self.s["source_mode"]="live_coingecko";self.rpc={"mode":"unavailable","accounts":{}}
        r=self.report();self.assertEqual(r["rpc_counts"],{"not_checked":5});self.assertIsNone(r["rpc_slot"])
    def test_stale_not_quote_age(self):
        r=o.report(self.s,self.rpc,o.DEMO_TIME.replace(hour=13))
        self.assertEqual(r["flag_counts"]["collection_stale"],1)
        self.assertIn("Collection freshness is not quote freshness.",r["limitations"])
