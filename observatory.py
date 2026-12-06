#!/usr/bin/env python3
"""MIDAS Solana Data Reliability Observatory. Read-only, no trading or wallet access."""
import argparse, datetime as dt, json, os, re, secrets, tempfile
from decimal import Decimal
from pathlib import Path
from collections import Counter
import quality
UTC=dt.timezone.utc
ALPHABET="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
RPC="https://api.mainnet-beta.solana.com"
MARKET="https://pro-api.coingecko.com/api/v3/onchain/networks/solana/trending_pools"
MAX_POOLS=20
DEMO_TIME=dt.datetime(2026,12,6,12,0,tzinfo=UTC)
def utcnow():return dt.datetime.now(UTC)
def stamp():return utcnow().isoformat()
def pubkey(s):
    if not isinstance(s,str) or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}",s):return False
    n=0
    for c in s:n=n*58+ALPHABET.index(c)
    z=len(s)-len(s.lstrip("1"))
    return z+(n.bit_length()+7)//8==32
def attributes(row):
    return row.get("attributes",{}) if isinstance(row,dict) and isinstance(row.get("attributes"),dict) else {}
def rpc_result(addresses,fetch=quality.request):
    if not addresses or len(addresses)>MAX_POOLS or len(set(addresses))!=len(addresses) or not all(pubkey(x) for x in addresses):
        raise ValueError("Require one to twenty unique valid Solana pubkeys")
    reply=fetch(RPC,{"Content-Type":"application/json"},{"jsonrpc":"2.0","id":1,"method":"getMultipleAccounts","params":[addresses,{"encoding":"base64","dataSlice":{"offset":0,"length":0},"commitment":"finalized"}]})
    res=reply.get("result")
    if not isinstance(res,dict) or reply.get("id")!=1:raise ValueError("RPC rejected request")
    slot=res.get("context",{}).get("slot")
    values=res.get("value")
    if type(slot)!=int or slot<0 or not isinstance(values,list) or len(values)!=len(addresses):
        raise ValueError("RPC response shape mismatch")
    accounts={}
    for address,item in zip(addresses,values):
        if item is None:accounts[address]={"state":"absent_at_reported_slot"}
        elif isinstance(item,dict) and pubkey(item.get("owner")) and type(item.get("executable"))==bool:
            accounts[address]={"state":"observed","owner":item["owner"],"executable":item["executable"]}
        else:accounts[address]={"state":"unverified_response"}
    return {"mode":"live_solana_rpc","collected_at":stamp(),"slot":slot,"commitment":"finalized","accounts":accounts}
def fetch_market(fetch=quality.request):
    key=os.environ.get("COINGECKO_ANALYST_API_KEY")
    if not key:raise RuntimeError("CoinGecko Analyst access is required for live mode")
    raw=fetch(MARKET,{"x-cg-pro-api-key":key,"Accept":"application/json"})
    if not isinstance(raw,dict) or not isinstance(raw.get("data"),list):raise ValueError("Invalid CoinGecko response")
    return {"source_mode":"live_coingecko","collected_at":stamp(),"data":raw["data"][:MAX_POOLS]}
def good_addresses(snapshot):
    return list(dict.fromkeys(a for r in snapshot["data"] if pubkey(a:=attributes(r).get("address"))))[:MAX_POOLS]
def demo():
    # Entirely invented market records and RPC outcomes. Never queried on-chain.
    addresses=["1"*32,"1"*31+"2","1"*31+"3","1"*31+"4"]
    vals=[("Demo pool A","1.25","2000"),("Demo pool B",None,"900"),
          ("Demo pool C","2.5","-1"),("Demo pool D","0.1","1000"),
          ("Demo duplicate A","1.25","2000")]
    rows=[]
    for a,(name,price,reserve) in zip(addresses+[addresses[0]],vals):
        rows.append({"attributes":{"name":name,"address":a,"base_token_price_usd":price,"reserve_in_usd":reserve}})
    snap={"source_mode":"synthetic_fixture","collected_at":DEMO_TIME.isoformat(),"data":rows}
    rpc={"mode":"synthetic_fixture","collected_at":DEMO_TIME.isoformat(),"slot":None,"commitment":"synthetic","accounts":{addresses[0]:{"state":"observed","owner":"1"*32,"executable":False},addresses[1]:{"state":"absent_at_reported_slot"},addresses[2]:{"state":"observed","owner":"1"*32,"executable":False}}}
    return snap,rpc
def report(snapshot,rpc,now):
    if snapshot.get("source_mode") not in ("live_coingecko","synthetic_fixture"):raise ValueError("Unknown source")
    mode=snapshot["source_mode"]
    if mode=="synthetic_fixture" and rpc.get("mode")!="synthetic_fixture":raise ValueError("Never mix synthetic market data with live RPC evidence")
    if mode=="live_coingecko" and rpc.get("mode") not in ("live_solana_rpc","unavailable"):raise ValueError("Live market data cannot use synthetic RPC evidence")
    raw=quality.analyze(snapshot,now)
    accounts=rpc.get("accounts",{})
    rows=[];seen=set()
    for i,r in enumerate(snapshot["data"]):
        a=attributes(r);addr=a.get("address")
        checks=[f["code"] for f in raw["flags"] if f["record"]==i]
        valid=pubkey(addr)
        if not valid and "invalid_pool_address_shape" not in checks:checks.append("invalid_pubkey_length")
        state=accounts.get(addr,{}).get("state","not_checked") if valid else "invalid_address"
        observed=accounts.get(addr,{}) if valid else {}
        if state=="absent_at_reported_slot":checks.append("rpc_account_absent")
        elif state in ("not_checked","unverified_response"):checks.append("rpc_evidence_missing")
        elif state=="observed" and observed.get("executable") is True:checks.append("rpc_executable_account_review")
        if valid:seen.add(addr)
        rows.append({"name":str(a.get("name") or f"Pool row {i+1}")[:140],
                     "address":addr if valid else None,
                     "price_usd":str(a.get("base_token_price_usd")) if quality.numeric(a.get("base_token_price_usd"),positive=True) else None,
                     "reserve_usd":str(a.get("reserve_in_usd")) if quality.numeric(a.get("reserve_in_usd")) else None,
                     "rpc_state":state,"owner":observed.get("owner"),"flags":sorted(set(checks))})
    counts=Counter(f for r in rows for f in r["flags"])
    counts.update(f["code"] for f in raw["flags"] if f["record"]=="snapshot")
    states=Counter(r["rpc_state"] for r in rows)
    return {"schema":"midas.solana.reliability.v2","source_mode":mode,"generated_at":now.isoformat(),
       "market_collected_at":snapshot["collected_at"],"market_source":MARKET if mode=="live_coingecko" else "Synthetic demonstration",
       "rpc_mode":rpc["mode"],"rpc_collected_at":rpc.get("collected_at"),"rpc_slot":rpc.get("slot"),
       "row_count":len(rows),"unique_valid_addresses":len(seen),"flagged_rows":sum(bool(r["flags"]) for r in rows),
       "flag_counts":dict(sorted(counts.items())),"rpc_counts":dict(states),"rows":rows,
       "limitations":["Collection freshness is not quote freshness.","RPC presence is evidence of an account at the reported slot, not proof it is a valid DEX pool.","No independent price or liquidity validation; no trading recommendation.","The first page and maximum 20 rows are a bounded sample, not the whole market.","Synthetic data and outcomes are demonstrations only."]}
def atomic(path,s):
    path=Path(path);fd,tmp=tempfile.mkstemp(prefix=".report-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(s)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def dashboard(r):
    template=Path(__file__).with_name("dashboard_template.html").read_text()
    safe=json.dumps(r,ensure_ascii=True,allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    assert template.count("__REPORT_JSON__")==1
    return template.replace("__REPORT_JSON__",safe)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--mode",choices=["demo","live"],default="demo");p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    if a.mode=="demo":s,r=demo();now=DEMO_TIME
    else:
        s=fetch_market();now=utcnow();addresses=good_addresses(s)
        r={"mode":"unavailable","accounts":{},"collected_at":None,"slot":None}
        if addresses:
            try:r=rpc_result(addresses)
            except Exception:print("RPC unavailable; evidence marked unverified, no fabricated values")
        now=utcnow()
    out=report(s,r,now)
    atomic(a.output/"report.json",json.dumps(out,indent=2,ensure_ascii=True,allow_nan=False)+"\n")
    atomic(a.output/"index.html",dashboard(out))
    print(json.dumps({k:out[k] for k in ("source_mode","row_count","flagged_rows","flag_counts","rpc_counts","rpc_slot")},indent=2))
if __name__=="__main__":main()
