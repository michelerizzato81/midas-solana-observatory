#!/usr/bin/env python3
"""Offline review of a synthetic or explicitly imported evidence bundle.

No network request. Imported observations and reference times are caller
assertions, not independently authenticated. Do not publish private imports.
"""
import argparse
import html
import json
from decimal import Decimal
from pathlib import Path
import evidence_matrix as matrix
import quality

MAX_IMPORT_BYTES=4_000_000

def unique_object(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("Duplicate JSON key")
        out[k]=v
    return out

def nonfinite(value):
    raise ValueError("Nonstandard JSON constant")

def read_import(path):
    with Path(path).open("rb") as f:
        raw=f.read(MAX_IMPORT_BYTES+1)
    if not raw or len(raw)>MAX_IMPORT_BYTES:
        raise ValueError("Invalid bundle size")
    bundle=json.loads(raw,object_pairs_hook=unique_object,parse_float=Decimal,parse_constant=nonfinite)
    if not isinstance(bundle,dict) or set(bundle)!={"snapshot","sources","as_of"}:
        raise ValueError("Expected snapshot, sources and as_of")
    snapshot=bundle["snapshot"]
    sources=bundle["sources"]
    if not isinstance(snapshot,dict) or snapshot.get("source_mode")!="live_coingecko":
        raise ValueError("External bundles must use imported evidence mode; use --demo for synthetic review")
    if not isinstance(sources,list) or any(not isinstance(s,dict) or s.get("mode")!="imported_unverified" for s in sources):
        raise ValueError("Imported RPC sources must be explicitly marked imported_unverified")
    return matrix.analyze(snapshot,sources,quality.parse_time(bundle["as_of"]))

LABELS={
    "same_slot_conflict":"Same-slot conflict",
    "cross_slot_variation":"Variation across slots",
    "same_slot_agreement":"Same-slot agreement",
    "cross_slot_agreement":"Agreement across slots",
    "single_group_evidence":"Single declared group",
    "unavailable":"Evidence unavailable",
    "metadata_corroborated_for_review":"Corroborated metadata for review",
    "rpc_disagreement_or_variation":"RPC disagreement or variation",
    "market_review_required":"Market data require review",
    "limited_or_missing_rpc_evidence":"Limited or missing RPC evidence",
    "reported_absence":"Reported absence",
    "executable_account_review":"Executable account requires review",
}

def render(report):
    if report.get("mode")!="synthetic":
        raise ValueError("Only internally generated synthetic evidence may be rendered")
    def esc(x):return html.escape(str(x),quote=True)
    def label(x):return esc(LABELS.get(x,x))
    rows=[]
    for row in report["rows"]:
        rpc=row["rpc"]; cls=rpc["classification"]
        flags=", ".join(f.replace("_"," ") for f in row["market_flags"]) or "None"
        cells=(row["row"],label(cls),esc(rpc["presence"]),rpc["group_count"],
               esc("—" if rpc["slot_span"] is None else rpc["slot_span"]),esc(flags),label(row["disposition"]))
        rows.append('<tr class="'+esc(cls)+'">'+''.join(f'<td>{x}</td>' for x in cells)+'</tr>')
    source_rows=[]
    for s in report["source_status"]:
        source_rows.append('<tr>'+''.join('<td>'+esc(s.get(k,"—"))+'</td>' for k in ("source_id","group","status","slot","usable_rows"))+'</tr>')
    counts=''.join('<li><strong>'+esc(v)+'</strong> '+label(k)+'</li>' for k,v in report["account_class_counts"].items())
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>MIDAS Observatory | Evidence Matrix</title><style>body{font-family:system-ui,sans-serif;max-width:1120px;margin:32px auto;padding:0 20px;line-height:1.55;background:#f8fafc;color:#172d40}h1{font-size:30px}h2{font-size:20px;margin-top:30px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:10px;text-align:left;border-bottom:1px solid #d6e0e8}thead th{background:#e2e8f0}.same_slot_conflict{background:#fbe5e3}.cross_slot_variation{background:#fff0d6}.unavailable{background:#eceff1}.note{border-left:3px solid #596e7c;padding-left:14px}code{overflow-wrap:anywhere}ul{padding-left:22px}</style><main><h1>Observatory — Evidence Matrix</h1><p><strong>Synthetic examples only.</strong> Three declared source groups observe the same bounded sample. Account metadata and market record validity are assessed separately. No price or DEX identity is independently verified.</p><h2>Unique-account evidence</h2><ul>"""+counts+"""</ul><h2>Declared sources</h2><div class="scroll"><table><thead><tr><th>Source</th><th>Declared group</th><th>Status</th><th>Slot</th><th>Usable records</th></tr></thead><tbody>"""+''.join(source_rows)+"""</tbody></table></div><h2>Record-by-record assessment</h2><div class="scroll"><table><thead><tr><th>Row</th><th>RPC classification</th><th>Presence</th><th>Groups</th><th>Slot span</th><th>Market flags</th><th>Disposition</th></tr></thead><tbody>"""+''.join(rows)+"""</tbody></table></div><h2>Reproduce the review</h2><p><code>python3 review_evidence_matrix.py --demo</code><br><code>python3 audit_evidence_matrix.py</code><br><code>python3 -m unittest discover -v</code><br><code>python3 quality.py --self-test</code></p><p class="note">Same-slot contradictions remain visible even if a majority agrees. Different-slot variations may be legitimate. Unknown evidence is not reported absence. Declared groups do not prove independent infrastructure, and collection freshness is not quote freshness. The original live collector is unchanged.</p></main></html>"""

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo",action="store_true")
    source.add_argument("--input",type=Path)
    parser.add_argument("--html",type=Path,help="New synthetic demo HTML only")
    a=parser.parse_args()
    if a.html and not a.demo:parser.error("HTML publication is limited to the built-in synthetic demo")
    report=matrix.demo() if a.demo else read_import(a.input)
    if a.html:
        with a.html.open("x",encoding="utf-8") as f:f.write(render(report))
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=="__main__":main()
