#!/usr/bin/env python3
"""Supplemental offline evidence matrix. No provider access, price oracle or trading.

Each source/group identity and receipt time is a caller declaration. A pair
of matching source groups is corroboration of metadata only, not verified
provider independence, account history, DEX identity or market-price accuracy.
"""
import datetime as dt
from collections import Counter, defaultdict
from copy import deepcopy
import observatory as o
import quality

VERSION = "1.0"
MAX_SOURCES = 5
MAX_AGE = 300
NETWORK = "solana-mainnet"
MODES = {"synthetic_fixture": "synthetic", "live_coingecko": "imported_unverified"}
STATES = ("same_slot_conflict", "cross_slot_variation", "same_slot_agreement",
          "cross_slot_agreement", "single_group_evidence", "unavailable")

def valid_name(s):
    return isinstance(s,str) and 0 < len(s) <= 64 and s.isascii() and all(c.isalnum() or c in "-_." for c in s)

def validate_now(now):
    if not isinstance(now,dt.datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Timezone-aware reference clock required")

def age_at(value, now):
    return (now-quality.parse_time(value)).total_seconds()

def envelope(raw, addresses):
    """Parse only the requested account presence, owner and executable metadata."""
    if not isinstance(raw,dict) or raw.get("jsonrpc")!="2.0" or type(raw.get("id")) is not int or raw["id"]!=1 or "error" in raw:
        raise ValueError("Invalid RPC envelope")
    result=raw.get("result")
    if not isinstance(result,dict) or not isinstance(result.get("context"),dict):
        raise ValueError("Invalid result context")
    slot=result["context"].get("slot")
    values=result.get("value")
    if type(slot) is not int or not 0<=slot<=2**64-1 or not isinstance(values,list) or len(values)!=len(addresses):
        raise ValueError("Invalid RPC result shape")
    records={}
    for address,item in zip(addresses,values):
        if item is None:
            records[address]=("absent",)
        elif isinstance(item,dict) and o.pubkey(item.get("owner")) and type(item.get("executable")) is bool:
            records[address]=("observed",item["owner"],item["executable"])
        else:
            records[address]=None
    return slot,records

def assess_sources(sources, addresses, mode, now):
    if not isinstance(sources,list) or len(sources)>MAX_SOURCES:
        raise ValueError("Require at most five declared sources")
    ids=set();accepted=[];status=[]
    for src in sources:
        if not isinstance(src,dict) or not valid_name(src.get("source_id")) or not valid_name(src.get("group")):
            raise ValueError("Invalid source identity")
        sid=src["source_id"];group=src["group"]
        if sid in ids:raise ValueError("Duplicate source identity")
        ids.add(sid)
        entry={"source_id":sid,"group":group}
        try:
            if src.get("mode")!=mode:
                raise ValueError("mode_mismatch")
            if src.get("network")!=NETWORK or src.get("commitment")!="finalized":
                raise ValueError("network_or_commitment_mismatch")
            if src.get("addresses")!=addresses:
                raise ValueError("request_scope_mismatch")
            try:age=age_at(src["collected_at"],now)
            except (ValueError,TypeError,AttributeError,KeyError):raise ValueError("invalid_receipt_time") from None
            if not 0<=age<=MAX_AGE:raise ValueError("stale_or_future_receipt")
            if src.get("response") is None:raise ValueError("source_unavailable")
            try:slot,records=envelope(src["response"],addresses)
            except (ValueError,TypeError,KeyError,AttributeError):raise ValueError("invalid_rpc_envelope") from None
            entry.update(status="accepted",slot=slot,receipt_age_seconds=age,
                         usable_rows=sum(v is not None for v in records.values()))
            accepted.append((sid,group,slot,records))
        except ValueError as exc:
            entry.update(status="excluded",reason=str(exc))
        status.append(entry)
    return accepted, sorted(status,key=lambda x:x["source_id"])

def classify(votes):
    """votes: (source id, declared group, slot, normalized tuple)."""
    if not votes:return {"classification":"unavailable","presence":"unknown","group_count":0,"slot_span":None,"usable_sources":0,"executable_observed":False}
    slots=defaultdict(set)
    per_slot_groups=defaultdict(set)
    unique=set()
    for sid,group,slot,record in votes:
        slots[slot].add(record)
        per_slot_groups[slot].add(group)
        unique.add(record)
    groups={v[1] for v in votes}
    if any(len(x)>1 for x in slots.values()):
        label="same_slot_conflict"
    elif len(unique)>1:
        label="cross_slot_variation"
    elif any(len(x)>=2 for x in per_slot_groups.values()):
        label="same_slot_agreement"
    elif len(groups)>=2:
        label="cross_slot_agreement"
    else:
        label="single_group_evidence"
    presence=next(iter(unique))[0] if len(unique)==1 else "disputed"
    return {"classification":label,"presence":presence,
            "group_count":len(groups),"slot_span":max(slots)-min(slots),
            "usable_sources":len(votes),
            "executable_observed":any(v[3][0]=="observed" and v[3][2] for v in votes)}

def analyze(snapshot,sources,now):
    validate_now(now)
    if not isinstance(snapshot,dict) or snapshot.get("source_mode") not in MODES:
        raise ValueError("Unknown snapshot source")
    mode=MODES[snapshot["source_mode"]]
    data=snapshot.get("data")
    if not isinstance(data,list) or len(data)>o.MAX_POOLS:
        raise ValueError("Expected bounded snapshot of zero to twenty rows")
    addresses=o.good_addresses(snapshot)
    # Strictly separate market collection freshness from any source quote time.
    try:fresh=0<=age_at(snapshot["collected_at"],now)<=MAX_AGE
    except (ValueError,TypeError,AttributeError,KeyError):fresh=False
    accepted,status=assess_sources(sources,addresses,mode,now)
    address_counts=Counter(o.attributes(row).get("address") for row in data
                           if o.pubkey(o.attributes(row).get("address")))
    accounts={}
    for address in addresses:
        votes=[(sid,group,slot,records[address]) for sid,group,slot,records in accepted
               if records[address] is not None]
        accounts[address]=classify(votes)
    rows=[]
    for i,raw in enumerate(data):
        a=o.attributes(raw);addr=a.get("address");flags=[]
        valid=o.pubkey(addr)
        if not isinstance(raw,dict) or not isinstance(raw.get("attributes"),dict):flags.append("invalid_record")
        if not valid:flags.append("invalid_address")
        elif address_counts[addr]>1:flags.append("duplicate_address")
        if not quality.numeric(a.get("base_token_price_usd"),positive=True):flags.append("invalid_price")
        if not quality.numeric(a.get("reserve_in_usd")):flags.append("invalid_reserve")
        if not fresh:flags.append("market_collection_unusable")
        evidence=accounts[addr] if valid else classify([])
        # Strongest review category: clean unique row + same-slot metadata
        # agreement of at least two declared groups on a non-executable account.
        if flags:disposition="market_review_required"
        elif evidence["classification"] in ("same_slot_conflict","cross_slot_variation"):
            disposition="rpc_disagreement_or_variation"
        elif evidence["presence"]=="absent":
            disposition="reported_absence"
        elif evidence.get("executable_observed",False):
            disposition="executable_account_review"
        elif evidence["classification"]=="same_slot_agreement" and evidence["presence"]=="observed":
            disposition="metadata_corroborated_for_review"
        else:disposition="limited_or_missing_rpc_evidence"
        rows.append({"row":i+1,"market_flags":sorted(flags),"rpc":deepcopy(evidence),
                     "disposition":disposition})
    return {"schema":"midas.observatory.evidence-matrix.v1","mode":mode,
            "market_collection_fresh":fresh,"market_rows":len(data),
            "unique_valid_addresses":len(addresses),"source_status":status,
            "account_class_counts":dict(sorted(Counter(a["classification"] for a in accounts.values()).items())),
            "disposition_counts":dict(sorted(Counter(r["disposition"] for r in rows).items())),
            "rows":rows,
            "limitations":["No raw market values or public addresses in report; collection freshness is not quote freshness.",
                           "Declared groups are not proof of independent infrastructure. Receipt timestamps are caller assertions.",
                           "Different-slot variation can be legitimate; only same-slot metadata conflict is classified as such.",
                           "Agreement on absence is not evidence of permanent absence; account metadata does not prove DEX identity.",
                           "No market-price validation, scoring probability, consensus verification or trading recommendation.",
                           "External evidence is imported_unverified, not independently authenticated; no network calls."]}

def source(addresses,source_id,group,slot,values,now,mode="synthetic"):
    """Fixture builder, not a transport."""
    return {"source_id":source_id,"group":group,"mode":mode,
            "network":NETWORK,"commitment":"finalized","addresses":list(addresses),
            "collected_at":now.isoformat(),
            "response":{"jsonrpc":"2.0","id":1,"result":{"context":{"slot":slot},"value":deepcopy(values)}}}

def demo():
    now=o.DEMO_TIME
    addresses=["1"*32]+["1"*31+c for c in "23456789"]
    market=[]
    for a in addresses+[addresses[7]]:
        market.append({"attributes":{"address":a,"base_token_price_usd":"1.25","reserve_in_usd":"1000"}})
    market[8]["attributes"]["base_token_price_usd"]="NaN"
    snapshot={"source_mode":"synthetic_fixture","collected_at":now.isoformat(),"data":market}
    request=o.good_addresses(snapshot)
    A={"owner":"1"*32,"executable":False}
    B={"owner":"1"*31+"2","executable":False}
    X={"owner":"1"*32,"executable":True}
    bad={"owner":"malformed","executable":False}
    sources=[
        source(request,"rpc-a","group-a",100,[A,A,A,None,A,X,bad,A,A],now),
        source(request,"rpc-b","group-b",100,[A,B,A,None,bad,X,bad,A,A],now),
        source(request,"rpc-c","group-c",101,[A,A,None,None,A,X,bad,A,A],now),
    ]
    return analyze(snapshot,sources,now)

if __name__=="__main__":
    import argparse,json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo",action="store_true",required=True)
    parser.parse_args()
    print(json.dumps(demo(),indent=2))
