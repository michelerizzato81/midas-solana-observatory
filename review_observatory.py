#!/usr/bin/env python3
"""Reviewer: one bounded authenticated Observatory snapshot plus finalized Solana RPC.

Default review is offline (--demo). Live review requires an operator-controlled
local gateway and performs read-only account-presence checks, not price
validation, trading, or wallet operations. Only aggregate evidence is printed.
"""
import argparse, datetime as dt, json, os, pathlib, sys, time, urllib.request
from decimal import Decimal
import observatory as o

ROOT=pathlib.Path(__file__).resolve().parent

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):raise ValueError("Unexpected redirect")

def checked_rpc(addresses,transport=None):
    if not addresses or len(addresses)>o.MAX_POOLS or len(set(addresses))!=len(addresses) or not all(o.pubkey(a) for a in addresses):
        raise ValueError("Invalid reviewed address set")
    expected={"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts","params":[list(addresses),{"encoding":"base64","dataSlice":{"offset":0,"length":0},"commitment":"finalized"}]}
    attempted=False
    def fetch(url,headers,payload):
        nonlocal attempted
        if attempted or url!=o.RPC or headers!={"Content-Type":"application/json"} or payload!=expected or type(payload.get("id")) is not int:
            raise ValueError("RPC outside reviewed one-shot scope")
        attempted=True
        if transport is not None:
            reply=transport(url,payload)
        else:
            request=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"MIDAS-Observatory-Reviewer/1"},method="POST")
            with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(request,timeout=12) as res:
                if res.status!=200:raise ValueError("RPC unavailable")
                raw=res.read(1000001)
            if not raw or len(raw)>1000000:raise ValueError("Unexpected response size")
            reply=json.loads(raw,parse_float=Decimal)
        if not isinstance(reply,dict) or reply.get("jsonrpc","2.0")!="2.0" or type(reply.get("id")) is not int or reply["id"]!=1 or "error" in reply or not isinstance(reply.get("result"),dict):
            raise ValueError("Invalid RPC envelope")
        return reply
    return fetch

def summarize(snapshot,rpc,now):
    r=o.report(snapshot,rpc,now)
    addresses=o.good_addresses(snapshot)
    stale=any(k in r["flag_counts"] for k in ("collection_stale","collection_timestamp_future","empty_snapshot"))
    counts={k:sum(rpc.get("accounts",{}).get(a,{}).get("state","not_checked")==k for a in addresses) for k in ("observed","absent_at_reported_slot","unverified_response","not_checked")}
    return {"source_mode":r["source_mode"],"rpc_mode":r["rpc_mode"],"pool_rows":r["row_count"],"unique_valid_addresses":len(addresses),"unique_account_states":counts,"flagged_rows":r["flagged_rows"],"flag_counts":r["flag_counts"],"snapshot_fresh":not stale,"rpc_slot":r["rpc_slot"],"limitations":r["limitations"]}

def review(client,transport=None,clock=time.time):
    if client.mode!="live":raise ValueError("Explicit live gateway required")
    s=client.observatory_snapshot()
    if not isinstance(s,dict) or s.get("source_mode")!="live_coingecko" or not isinstance(s.get("data"),list) or not 1<=len(s["data"])<=o.MAX_POOLS:
        raise ValueError("Invalid live snapshot")
    addresses=o.good_addresses(s)
    r=o.rpc_result(addresses,fetch=checked_rpc(addresses,transport))
    now=dt.datetime.fromtimestamp(clock(),dt.timezone.utc)
    r["collected_at"]=now.isoformat()
    result=summarize(s,r,now)
    result.update(mode="live",provider_access="authorized_gateway",passed=result["snapshot_fresh"] and result["unique_account_states"]["observed"]==len(addresses),market_requests=1,rpc_requests=1,data_attribution="Data by CoinGecko API",subscription_tier_independently_verified=False)
    return result

def demo():
    s,r=o.demo()
    result=summarize(s,r,o.DEMO_TIME)
    assert (result["pool_rows"],result["unique_valid_addresses"],result["flagged_rows"])==(5,4,4)
    result.update(mode="synthetic",passed=True,market_requests=0,rpc_requests=0,data_attribution="Synthetic fixtures only")
    return result

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True);mode.add_argument("--demo",action="store_true");mode.add_argument("--live",action="store_true")
    p.add_argument("--gateway-socket",type=pathlib.Path)
    p.add_argument("--output",type=pathlib.Path)
    a=p.parse_args()
    if a.demo:
        if a.gateway_socket:p.error("Demo accepts no gateway")
        result=demo()
    else:
        if not a.gateway_socket:p.error("Supply approved private gateway socket")
        sys.path.insert(0,str(ROOT/"backend"))
        from client import Client
        c=Client(a.gateway_socket,mode="live")
        status=c.request({"status":True})["status"]
        if status["mode"]!="live" or "solana-observatory" not in status["counts"]:raise ValueError("Approved gateway unavailable")
        result=review(c)
    if a.output:
        fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps(result,indent=2))
    return 0 if result["passed"] else 2
if __name__=="__main__":
    try:raise SystemExit(main())
    except Exception as e:raise SystemExit("Stopped safely ("+type(e).__name__+")")
