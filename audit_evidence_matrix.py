#!/usr/bin/env python3
"""Exhaustive synthetic cross-source matrix audit against a pairwise oracle."""
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
import evidence_matrix as m
import observatory as o

# None means an unusable reply, not reported account absence.
VALUES=(None,("absent",),("observed","1"*32,False),
        ("observed","1"*31+"2",False),("observed","1"*32,True))
SLOTS=(100,101)
PARTITIONS=(("a","b","c"),("a","a","b"),("a","b","a"),("a","b","b"),("a","a","a"))

def oracle(votes):
    usable=[v for v in votes if v[3] is not None]
    if not usable:
        return {"classification":"unavailable","presence":"unknown","group_count":0,
                "slot_span":None,"usable_sources":0,"executable_observed":False}
    pairs=list(itertools.combinations(usable,2))
    conflict=any(a[2]==b[2] and a[3]!=b[3] for a,b in pairs)
    variation=any(a[2]!=b[2] and a[3]!=b[3] for a,b in pairs)
    aligned=any(a[1]!=b[1] and a[2]==b[2] and a[3]==b[3] for a,b in pairs)
    independent=any(a[1]!=b[1] for a,b in pairs)
    label=("same_slot_conflict" if conflict else "cross_slot_variation" if variation
           else "same_slot_agreement" if aligned else "cross_slot_agreement" if independent
           else "single_group_evidence")
    presence="disputed" if any(a[3]!=b[3] for a,b in pairs) else usable[0][3][0]
    return {"classification":label,"presence":presence,
            "group_count":len(set(v[1] for v in usable)),
            "slot_span":max(v[2] for v in usable)-min(v[2] for v in usable),
            "usable_sources":len(usable),
            "executable_observed":any(len(v[3])==3 and v[3][2] for v in usable)}

def audit():
    now=o.DEMO_TIME
    addresses=["1"*32]
    snapshot={"source_mode":"synthetic_fixture","collected_at":now.isoformat(),
              "data":[{"attributes":{"address":addresses[0],"base_token_price_usd":"1","reserve_in_usd":"10"}}]}
    checks=0
    cases=0
    permutations=0
    end_to_end=0
    labels=Counter()
    def eq(a,b,label):
        nonlocal checks
        if a!=b:raise AssertionError((label,a,b))
        checks+=1
    for groups in PARTITIONS:
        for inputs in itertools.product(itertools.product(SLOTS,VALUES),repeat=3):
            votes=[(str(i),groups[i],slot,value) for i,(slot,value) in enumerate(inputs)]
            expected=oracle(votes)
            labels[expected["classification"]]+=1
            cases+=1
            # Verify all 6 provider orderings. The oracle uses pairwise relations;
            # the implementation groups by slot and distinct observations.
            for permutation in itertools.permutations(votes):
                usable=[v for v in permutation if v[3] is not None]
                got=m.classify(usable)
                for k,v in expected.items():eq(got[k],v,(cases,k))
                permutations+=1
            # Also exercise parsing, bounded report and row-level disposition.
            sources=[]
            for sid,group,slot,value in votes:
                if value is None:item={"owner":"bad","executable":False}
                elif value[0]=="absent":item=None
                else:item={"owner":value[1],"executable":value[2]}
                sources.append(m.source(addresses,sid,group,slot,[item],now))
            result=m.analyze(snapshot,sources,now)
            row=result["rows"][0]
            eq(row["rpc"],expected,(cases,"raw envelopes"))
            eq(result["unique_valid_addresses"],1,(cases,"unique addresses"))
            eq(result["account_class_counts"],{expected["classification"]:1},(cases,"unique count"))
            eq(row["market_flags"],[],(cases,"clean market"))
            label=expected["classification"]
            if label in ("same_slot_conflict","cross_slot_variation"):
                disposition="rpc_disagreement_or_variation"
            elif expected["presence"]=="absent":
                disposition="reported_absence"
            elif expected["executable_observed"]:
                disposition="executable_account_review"
            elif label=="same_slot_agreement":
                disposition="metadata_corroborated_for_review"
            else:
                disposition="limited_or_missing_rpc_evidence"
            eq(row["disposition"],disposition,(cases,"disposition"))
            # A malformed market price must never be rescued by RPC agreement.
            bad={"source_mode":snapshot["source_mode"],"collected_at":snapshot["collected_at"],
                 "data":[{"attributes":{"address":addresses[0],"base_token_price_usd":"NaN","reserve_in_usd":"10"}}]}
            badrow=m.analyze(bad,sources,now)["rows"][0]
            eq(badrow["rpc"],expected,(cases,"orthogonal rpc classification"))
            eq(badrow["disposition"],"market_review_required",(cases,"bad market rejection"))
            end_to_end+=2
    root=Path(__file__).resolve().parent
    files=("evidence_matrix.py","observatory.py","quality.py","test_evidence_matrix.py","audit_evidence_matrix.py")
    return {"mode":"synthetic","schema":"midas.observatory.matrix-audit.v1",
            "source_sha256":{n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in files},
            "source_count":3,"group_partitions":len(PARTITIONS),
            "possible_slots":list(SLOTS),"possible_states_per_source":len(VALUES),
            "unique_combinations":cases,"permutation_evaluations":permutations,
            "end_to_end_report_evaluations":end_to_end,"checks_passed":checks,
            "classification_counts":dict(sorted(labels.items())),
            "oracle":"Pairwise reference over normalized tuples; independent from implementation's slot grouping.",
            "limitations":["Exhaustive only over specified synthetic 3-source finite domain, not all RPC inputs.",
                           "Unknown is not absent; different-slot disagreement may be legitimate state evolution.",
                           "Declared provider groups do not prove infrastructure independence; no network or market-price validation.",
                           "Counts are aggregate assertions and scenarios, not unique unit tests or live checks."]}

if __name__=="__main__":
    print(json.dumps(audit(),indent=2))
