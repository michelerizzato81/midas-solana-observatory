#!/usr/bin/env python3
"""Compare bounded evidence snapshots; no provider requests or price ranking."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import timedelta
import argparse
import json
from pathlib import Path
import evidence_matrix as m
import observatory as o
import quality
from review_evidence_matrix import unique_object, nonfinite
from decimal import Decimal

MAX_BYTES=8_000_000
ACTIONS={
    "market_review_required":"inspect_market_record",
    "rpc_disagreement_or_variation":"inspect_rpc_slot_and_metadata",
    "reported_absence":"recheck_reported_absence",
    "executable_account_review":"inspect_account_program",
    "limited_or_missing_rpc_evidence":"obtain_usable_rpc_evidence",
    "metadata_corroborated_for_review":"retain_for_review",
}
CORROBORATED="metadata_corroborated_for_review"

def frame(bundle):
    if not isinstance(bundle,dict) or set(bundle)!={"snapshot","sources","as_of"}:
        raise ValueError("Invalid snapshot bundle")
    now=quality.parse_time(bundle["as_of"])
    report=m.analyze(bundle["snapshot"],bundle["sources"],now)
    by_address=defaultdict(list)
    invalid=0
    for raw,row in zip(bundle["snapshot"]["data"],report["rows"]):
        address=o.attributes(raw).get("address")
        if o.pubkey(address):by_address[address].append(row)
        else:invalid+=1
    return now,report,dict(by_address),invalid

def compare(before,after):
    t0,r0,a0,invalid0=frame(before)
    t1,r1,a1,invalid1=frame(after)
    if t1<=t0 or r0["mode"]!=r1["mode"]:
        raise ValueError("Chronological same-mode snapshots required")
    # These are sample-level associations, not account lifecycle events.
    common=set(a0)&set(a1)
    comparable=sorted(x for x in common if len(a0[x])==len(a1[x])==1)
    ambiguous=common-set(comparable)
    transitions=Counter()
    rpc_transitions=Counter()
    flags_added=Counter(); flags_removed=Counter()
    entries=[]; action_counts=Counter()
    gains=losses=0
    # Stable anonymous IDs in the union, with no addresses/raw values exported.
    aliases={a:"sample-%02d"%(i+1) for i,a in enumerate(sorted(set(a0)|set(a1)))}
    for address in comparable:
        left,right=a0[address][0],a1[address][0]
        old,new=left["disposition"],right["disposition"]
        transitions[(old,new)]+=1
        rpc_transitions[(left["rpc"]["classification"],right["rpc"]["classification"])]+=1
        added=sorted(set(right["market_flags"])-set(left["market_flags"]))
        removed=sorted(set(left["market_flags"])-set(right["market_flags"]))
        flags_added.update(added);flags_removed.update(removed)
        gain=old!=CORROBORATED and new==CORROBORATED
        loss=old==CORROBORATED and new!=CORROBORATED
        gains+=gain;losses+=loss
        # Both dimensions stay visible, even when market quality takes precedence.
        tasks=[]
        if right["market_flags"]:tasks.append("inspect_market_record")
        classification=right["rpc"]["classification"]
        if classification in ("same_slot_conflict","cross_slot_variation"):
            tasks.append("inspect_rpc_slot_and_metadata")
        elif right["rpc"]["presence"]=="absent":
            tasks.append("recheck_reported_absence")
        elif right["rpc"]["executable_observed"]:
            tasks.append("inspect_account_program")
        elif classification!="same_slot_agreement":
            tasks.append("obtain_usable_rpc_evidence")
        if not tasks:tasks.append(ACTIONS[new])
        action_counts.update(tasks)
        entries.append({"sample":aliases[address],"before_disposition":old,
                        "after_disposition":new,"before_rpc":left["rpc"]["classification"],
                        "after_rpc":classification,"market_flags_added":added,
                        "market_flags_removed":removed,"review_tasks":tasks,
                        "review_eligibility_lost":loss,"review_eligibility_gained":gain})
    def aggregate(r,invalid):
        return {"rows":r["market_rows"],"unique_valid_addresses":r["unique_valid_addresses"],
                "invalid_address_rows":invalid,"collection_fresh":r["market_collection_fresh"],
                "accepted_sources":sum(x["status"]=="accepted" for x in r["source_status"]),
                "excluded_sources":sum(x["status"]=="excluded" for x in r["source_status"]),
                "disposition_counts":r["disposition_counts"]}
    def pairs(c):
        return [{"before":a,"after":b,"count":n} for (a,b),n in sorted(c.items())]
    return {"schema":"midas.observatory.comparative-review.v1","mode":r0["mode"],
            "before":aggregate(r0,invalid0),"after":aggregate(r1,invalid1),
            "cohort":{"common_unique_addresses":len(common),"comparable_unique_rows":len(comparable),
                      "ambiguous_duplicate_addresses":len(ambiguous),
                      "entered_sample":len(set(a1)-set(a0)),"left_sample":len(set(a0)-set(a1))},
            "review_eligibility_gained":gains,"review_eligibility_lost":losses,
            "disposition_transitions":pairs(transitions),"rpc_transitions":pairs(rpc_transitions),
            "market_flags_added":dict(sorted(flags_added.items())),
            "market_flags_removed":dict(sorted(flags_removed.items())),
            "review_tasks_on_matched_rows":dict(sorted(action_counts.items())),
            "matched_rows":entries,
            "scope":["Sample changes do not imply creation, closure, listing or delisting of pools.",
                     "Matched unique addresses only; duplicate or invalid-address rows are not paired.",
                     "Tasks are non-exclusive review categories, not probabilities, market ratings or trading recommendations.",
                     "A changed evidence classification is not proof of economic or on-chain state change.",
                     "Source-group labels do not establish infrastructure independence. Imported evidence remains unverified. No raw prices or addresses are output."]}

def demo_bundles():
    t0=o.DEMO_TIME
    t1=t0+timedelta(seconds=60)
    addresses=["1"*32]+["1"*31+c for c in "23456789"]
    def row(a,price="1.25"):
        return {"attributes":{"address":a,"base_token_price_usd":price,"reserve_in_usd":"1000"}}
    A={"owner":"1"*32,"executable":False}
    B={"owner":"1"*31+"2","executable":False}
    bad={"owner":"bad","executable":False}
    left={"source_mode":"synthetic_fixture","collected_at":t0.isoformat(),
          "data":[row(a) for a in addresses[:7]]+[row(addresses[6])]}
    right={"source_mode":"synthetic_fixture","collected_at":t1.isoformat(),
           "data":[row(addresses[i],"NaN" if i==1 else "1.25") for i in [3,0,1,2,4,6,7]]}
    al=o.good_addresses(left); ar=o.good_addresses(right)
    def values(addrs,overrides):
        return [overrides.get(a,A) for a in addrs]
    l=[m.source(al,"rpc-a","group-a",100,values(al,{}),t0),
       m.source(al,"rpc-b","group-b",100,values(al,{addresses[3]:B}),t0)]
    r=[m.source(ar,"rpc-a","group-a",101,values(ar,{addresses[2]:bad,addresses[4]:None}),t1),
       m.source(ar,"rpc-b","group-b",101,values(ar,{addresses[0]:B,addresses[2]:bad,addresses[4]:None}),t1)]
    return ({"snapshot":left,"sources":l,"as_of":t0.isoformat()},
            {"snapshot":right,"sources":r,"as_of":t1.isoformat()})

def demo():return compare(*demo_bundles())

def read_import(path):
    with Path(path).open("rb") as f:raw=f.read(MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("Invalid file size")
    b=json.loads(raw,object_pairs_hook=unique_object,parse_float=Decimal,parse_constant=nonfinite)
    if not isinstance(b,dict) or set(b)!={"before","after"}:raise ValueError("Expected before and after")
    for x in b.values():
        if not isinstance(x,dict) or not isinstance(x.get("snapshot"),dict) or x["snapshot"].get("source_mode")!="live_coingecko":
            raise ValueError("External snapshots must be imported_unverified")
        if not isinstance(x.get("sources"),list) or any(not isinstance(s,dict) or s.get("mode")!="imported_unverified" for s in x["sources"]):
            raise ValueError("External source mode mismatch")
    return compare(b["before"],b["after"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo",action="store_true");source.add_argument("--input",type=Path)
    a=p.parse_args()
    print(json.dumps(demo() if a.demo else read_import(a.input),indent=2,sort_keys=True,allow_nan=False))
