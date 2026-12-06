#!/usr/bin/env python3
"""Read-only data quality checks. No trading, wallet, transactions or price predictions."""
import argparse, datetime as dt, json, os, re, urllib.request, unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path

def parse_time(s):
    t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None: raise ValueError("timezone required")
    return t.astimezone(dt.timezone.utc)
def numeric(v,positive=False):
    if v is None or isinstance(v,bool):return False
    try:
        n=Decimal(str(v))
        return n.is_finite() and (n>0 if positive else n>=0)
    except (InvalidOperation,ValueError):return False
def analyze(snapshot,now,max_age=300):
    flags=[];seen=set();rows=snapshot.get("data")
    def add(code,where):flags.append({"code":code,"record":where})
    if not isinstance(rows,list):raise ValueError("Expected data list")
    age=(now-parse_time(snapshot["collected_at"])).total_seconds()
    if age<0:add("collection_timestamp_future","snapshot")
    elif age>max_age:add("collection_stale","snapshot")
    if not rows:add("empty_snapshot","snapshot")
    for i,r in enumerate(rows):
        if not isinstance(r,dict):add("invalid_record",i);continue
        a=r.get("attributes")
        if not isinstance(a,dict):add("missing_attributes",i);continue
        addr=a.get("address")
        if not isinstance(addr,str) or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}",addr):add("invalid_pool_address_shape",i)
        elif addr in seen:add("duplicate_pool",i)
        else:seen.add(addr)
        if not numeric(a.get("base_token_price_usd"),positive=True):add("invalid_or_missing_price",i)
        if not numeric(a.get("reserve_in_usd")):add("invalid_or_missing_reserve",i)
    return {"source_mode":snapshot["source_mode"],"records":len(rows),"collection_age_seconds":age,"flags":flags,"limitation":"Collection time is not the market quote's update time. Shape checks do not prove on-chain address validity, price accuracy, completeness or consensus health."}
def request(url,headers=None,payload=None):
    req=urllib.request.Request(url,headers=headers or {},data=json.dumps(payload).encode() if payload is not None else None)
    with urllib.request.urlopen(req,timeout=12) as r:
        raw=r.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("response too large")
    return json.loads(raw)
def collect_coingecko():
    key=os.environ.get("COINGECKO_ANALYST_API_KEY")
    if not key:raise RuntimeError("Authorized Analyst API key required; no fallback or bypass")
    # Keep the key server-side. Never print it, include it in URLs or persist it in snapshots.
    data=request("https://pro-api.coingecko.com/api/v3/onchain/networks/solana/trending_pools",{"x-cg-pro-api-key":key,"Accept":"application/json"})
    return {"source_mode":"live_coingecko","collected_at":dt.datetime.now(dt.timezone.utc).isoformat(),"data":data["data"]}
def rpc_slot():
    data=request("https://api.mainnet-beta.solana.com",{"Content-Type":"application/json"},{"jsonrpc":"2.0","id":1,"method":"getSlot","params":[{"commitment":"finalized"}]})
    slot=data.get("result")
    if not isinstance(slot,int) or isinstance(slot,bool) or slot<0:raise ValueError("Unexpected RPC response")
    return {"source_mode":"live_solana_rpc","collected_at":dt.datetime.now(dt.timezone.utc).isoformat(),"finalized_slot_reported":slot,"limitation":"Single public RPC observation; not independent consensus validation."}
NOW=dt.datetime(2026,12,6,12,tzinfo=dt.timezone.utc)
def fixture():
    return {"source_mode":"synthetic_fixture","collected_at":NOW.isoformat(),"data":[{"attributes":{"address":"1"*32,"base_token_price_usd":"1.25","reserve_in_usd":"2000"}},{"attributes":{"address":"2"*32,"base_token_price_usd":"NaN","reserve_in_usd":None}},{"attributes":{"address":"1"*32,"base_token_price_usd":"0","reserve_in_usd":"-5"}}]}
class Tests(unittest.TestCase):
    def test_fixture(self):
        r=analyze(fixture(),NOW)
        self.assertEqual(sorted(x["code"] for x in r["flags"]),sorted(["invalid_or_missing_price","invalid_or_missing_reserve","duplicate_pool","invalid_or_missing_price","invalid_or_missing_reserve"]))
    def test_good(self):
        s=fixture();s["data"]=s["data"][:1];self.assertEqual(analyze(s,NOW)["flags"],[])
    def test_stale(self):
        self.assertIn("collection_stale",[x["code"] for x in analyze(fixture(),NOW+dt.timedelta(seconds=301))["flags"]])
    def test_future(self):
        self.assertIn("collection_timestamp_future",[x["code"] for x in analyze(fixture(),NOW-dt.timedelta(seconds=1))["flags"]])
    def test_empty(self):
        s=fixture();s["data"]=[];self.assertEqual(analyze(s,NOW)["flags"][0]["code"],"empty_snapshot")
    def test_missing(self):
        s=fixture();s["data"]=[{}];self.assertEqual(analyze(s,NOW)["flags"][0]["code"],"missing_attributes")
    def test_numeric(self):
        for v in [True,None,"Infinity","NaN","-1"]:self.assertFalse(numeric(v))
        self.assertFalse(numeric("0",True));self.assertTrue(numeric("0"))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--live",action="store_true");p.add_argument("--rpc",action="store_true");a=p.parse_args()
    if a.self_test:
        t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        if not t.wasSuccessful():raise SystemExit(1)
        print(json.dumps({"tests":t.testsRun,"status":"PASS","sample_report":analyze(fixture(),NOW)},indent=2))
    elif a.live:print(json.dumps(analyze(collect_coingecko(),dt.datetime.now(dt.timezone.utc)),indent=2))
    elif a.rpc:print(json.dumps(rpc_slot(),indent=2))
    else:p.error("choose --self-test, --live or --rpc")
