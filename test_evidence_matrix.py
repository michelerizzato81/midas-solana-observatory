"""Offline regression and evidence-boundary tests."""
import unittest
import datetime as dt
from copy import deepcopy
import evidence_matrix as m
import observatory as o
import review_observatory as original

class MatrixTests(unittest.TestCase):
    def setUp(self):
        self.now=o.DEMO_TIME
        self.addresses=["1"*32,"1"*31+"2"]
        self.a={"owner":"1"*32,"executable":False}
        self.b={"owner":"1"*31+"2","executable":False}
        self.s={"source_mode":"synthetic_fixture","collected_at":self.now.isoformat(),
                "data":[{"attributes":{"address":a,"base_token_price_usd":"1","reserve_in_usd":"1000"}} for a in self.addresses]}
    def src(self,sid="a",group="group-a",slot=100,values=None,**kw):
        src=m.source(self.addresses,sid,group,slot,[self.a,self.a] if values is None else values,self.now)
        src.update(kw)
        return src
    def audit(self,*sources,snapshot=None):
        return m.analyze(self.s if snapshot is None else snapshot,list(sources),self.now)
    def row(self,*sources):
        return self.audit(*sources)["rows"][0]
    def test_same_slot_corroboration(self):
        r=self.row(self.src(),self.src("b","group-b"))
        self.assertEqual(r["rpc"]["classification"],"same_slot_agreement")
        self.assertEqual(r["rpc"]["group_count"],2)
        self.assertEqual(r["disposition"],"metadata_corroborated_for_review")
    def test_same_group_not_independent(self):
        r=self.row(self.src(),self.src("b","group-a"))
        self.assertEqual(r["rpc"]["classification"],"single_group_evidence")
        self.assertEqual(r["rpc"]["group_count"],1)
    def test_cross_slot_agreement_not_same_slot(self):
        r=self.row(self.src(),self.src("b","group-b",101))
        self.assertEqual(r["rpc"]["classification"],"cross_slot_agreement")
        self.assertEqual(r["disposition"],"limited_or_missing_rpc_evidence")
    def test_same_slot_owner_conflict(self):
        r=self.row(self.src(),self.src("b","group-b",values=[self.b,self.a]))
        self.assertEqual(r["rpc"]["classification"],"same_slot_conflict")
        self.assertEqual(r["rpc"]["presence"],"disputed")
    def test_same_slot_absence_conflict(self):
        r=self.row(self.src(),self.src("b","group-b",values=[None,self.a]))
        self.assertEqual(r["rpc"]["classification"],"same_slot_conflict")
    def test_cross_slot_variation(self):
        r=self.row(self.src(),self.src("b","group-b",101,values=[None,self.a]))
        self.assertEqual(r["rpc"]["classification"],"cross_slot_variation")
    def test_conflict_not_hidden_by_majority(self):
        r=self.row(self.src(),self.src("b","group-b"),self.src("c","group-c",values=[self.b,self.a]))
        self.assertEqual(r["rpc"]["classification"],"same_slot_conflict")
    def test_conflict_precedes_temporal_variation(self):
        r=self.row(self.src(),self.src("b","group-b",values=[self.b,self.a]),self.src("c","group-c",101,values=[None,self.a]))
        self.assertEqual(r["rpc"]["classification"],"same_slot_conflict")
    def test_same_group_conflict_visible(self):
        self.assertEqual(self.row(self.src(),self.src("b","group-a",values=[None,self.a]))["rpc"]["classification"],"same_slot_conflict")
    def test_agreed_absence_not_confirmed_presence(self):
        r=self.row(self.src(values=[None,self.a]),self.src("b","group-b",values=[None,self.a]))
        self.assertEqual(r["rpc"]["classification"],"same_slot_agreement")
        self.assertEqual(r["disposition"],"reported_absence")
    def test_executable_requires_review(self):
        x={**self.a,"executable":True}
        r=self.row(self.src(values=[x,self.a]),self.src("b","group-b",values=[x,self.a]))
        self.assertEqual(r["disposition"],"executable_account_review")
    def test_missing_is_not_absent(self):
        r=self.row(self.src(values=[{"owner":"bad"},self.a]))
        self.assertEqual(r["rpc"]["presence"],"unknown")
        self.assertEqual(r["rpc"]["classification"],"unavailable")
    def test_unavailable_source_excluded(self):
        r=self.audit(self.src(response=None))
        self.assertEqual(r["source_status"][0]["reason"],"source_unavailable")
        self.assertEqual(r["account_class_counts"],{"unavailable":2})
    def test_scope_and_order_mismatch(self):
        r=self.audit(self.src(addresses=self.addresses[::-1]))
        self.assertEqual(r["source_status"][0]["reason"],"request_scope_mismatch")
    def test_mixed_mode_rejected(self):
        r=self.audit(self.src(mode="imported_unverified"))
        self.assertEqual(r["source_status"][0]["reason"],"mode_mismatch")
    def test_import_never_claims_authenticated(self):
        s=deepcopy(self.s);s["source_mode"]="live_coingecko"
        r=self.audit(self.src(mode="imported_unverified"),snapshot=s)
        self.assertEqual(r["mode"],"imported_unverified")
    def test_wrong_network_and_commitment(self):
        for kw in ({"network":"other"},{"commitment":"processed"}):
            self.assertEqual(self.audit(self.src(**kw))["source_status"][0]["reason"],"network_or_commitment_mismatch")
    def test_stale_or_future_source(self):
        for delta in (-301,1):
            t=self.now+dt.timedelta(seconds=delta)
            self.assertEqual(self.audit(self.src(collected_at=t.isoformat()))["source_status"][0]["reason"],"stale_or_future_receipt")
    def test_bad_envelopes(self):
        for kind in ("bool_id","missing_version","error","bool_slot","wrong_length"):
            src=self.src();r=src["response"]
            if kind=="bool_id":r["id"]=True
            elif kind=="missing_version":del r["jsonrpc"]
            elif kind=="error":r["error"]={}
            elif kind=="bool_slot":r["result"]["context"]["slot"]=True
            else:r["result"]["value"]=[]
            self.assertEqual(self.audit(src)["source_status"][0]["reason"],"invalid_rpc_envelope")
    def test_duplicate_source_ids(self):
        with self.assertRaises(ValueError):self.audit(self.src(),self.src(group="group-b"))
    def test_limits(self):
        with self.assertRaises(ValueError):self.audit(*[self.src(str(i)) for i in range(6)])
        s=deepcopy(self.s);s["data"]*=11
        with self.assertRaises(ValueError):self.audit(snapshot=s)
    def test_duplicate_flags_both_occurrences(self):
        s=deepcopy(self.s);s["data"].append(deepcopy(s["data"][0]))
        r=self.audit(self.src(),self.src("b","group-b"),snapshot=s)
        for i in (0,2):
            self.assertIn("duplicate_address",r["rows"][i]["market_flags"])
            self.assertEqual(r["rows"][i]["disposition"],"market_review_required")
    def test_malformed_market_values_independent_of_rpc(self):
        s=deepcopy(self.s);s["data"][0]["attributes"]["base_token_price_usd"]="NaN"
        s["data"][0]["attributes"]["reserve_in_usd"]="-1"
        r=self.audit(self.src(),self.src("b","group-b"),snapshot=s)["rows"][0]
        self.assertEqual(r["rpc"]["classification"],"same_slot_agreement")
        self.assertEqual(r["market_flags"],["invalid_price","invalid_reserve"])
        self.assertEqual(r["disposition"],"market_review_required")
    def test_stale_market_blocks_strong_disposition(self):
        s=deepcopy(self.s);s["collected_at"]=(self.now-dt.timedelta(seconds=301)).isoformat()
        r=self.audit(self.src(),self.src("b","group-b"),snapshot=s)
        self.assertFalse(r["market_collection_fresh"])
        self.assertEqual(r["disposition_counts"],{"market_review_required":2})
    def test_invalid_key_length(self):
        s=deepcopy(self.s);s["data"]=[{"attributes":{"address":"2"*32,"base_token_price_usd":"1","reserve_in_usd":"10"}}]
        r=self.audit(snapshot=s)
        self.assertEqual(r["unique_valid_addresses"],0)
        self.assertIn("invalid_address",r["rows"][0]["market_flags"])
    def test_original_false_pass_reproduced_with_injected_transports(self):
        s=deepcopy(self.s);s["source_mode"]="live_coingecko"
        s["data"][0]["attributes"]["base_token_price_usd"]="NaN"
        class Fake:
            mode="live"
            def observatory_snapshot(self):return deepcopy(s)
        a=self.src(mode="imported_unverified")
        r=original.review(Fake(),transport=lambda url,payload:deepcopy(a["response"]),clock=self.now.timestamp)
        self.assertTrue(r["passed"])
        self.assertEqual(r["flagged_rows"],1)
        n=self.audit(a,self.src("b","group-b",mode="imported_unverified"),snapshot=s)
        self.assertEqual(n["rows"][0]["disposition"],"market_review_required")
    def test_empty_snapshot(self):
        s=deepcopy(self.s);s["data"]=[]
        r=self.audit(snapshot=s)
        self.assertEqual(r["market_rows"],0)
        self.assertEqual(r["disposition_counts"],{})
    def test_report_contains_no_market_values_or_addresses(self):
        import json
        r=self.audit(self.src(),self.src("b","group-b"))
        j=json.dumps(r)
        self.assertNotIn(self.addresses[0],j)
        self.assertNotIn('"1000"',j)
        self.assertNotIn("base_token_price_usd",j)
    def test_permutation_invariance(self):
        a,b,c=self.src(),self.src("b","group-b",101),self.src("c","group-c",values=[self.b,self.a])
        self.assertEqual(self.audit(a,b,c),self.audit(c,b,a))
    def test_demo_covers_material_cases(self):
        r=m.demo()
        self.assertEqual(r["market_rows"],10)
        self.assertEqual(r["unique_valid_addresses"],9)
        self.assertEqual(r["account_class_counts"]["same_slot_conflict"],1)
        self.assertEqual(r["disposition_counts"]["market_review_required"],3)

if __name__=="__main__":unittest.main()
