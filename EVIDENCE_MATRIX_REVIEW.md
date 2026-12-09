# MIDAS Observatory — Evidence Matrix

## What the matrix adds

For each unique valid account address, compare the account presence, owner and executable flag returned by up to five declared RPC sources. Source group, network, requested addresses and receipt time are caller declarations. Responses must match the declared scope, finalized commitment and reference-clock freshness bound (0–300 seconds). No endpoint is queried by this module. Malformed envelopes are excluded; malformed individual records are unavailable rather than reported absent.

Precedence: same-slot contradiction; different-slot variation; same-slot agreement across at least two declared groups; agreement across slots across declared groups; a single declared group; unavailable. Agreement across slots is weaker than same-slot agreement. A genuine state change between slots can produce variation. Same-slot agreement on absence is reported absence, not permanent nonexistence. A source group label does not prove infrastructure independence, and no majority can override an observed conflict.

For each market row, validate address length, duplicate occurrences, positive finite price, nonnegative finite reserve and collection freshness. Only a clean unique row with same-slot agreement on observed non-executable metadata is marked metadata_corroborated_for_review. Even that status is not a certification of market data, pool identity or account state history.

## Reproduction

```sh
python3 -m unittest discover -v
python3 quality.py --self-test
python3 review_evidence_matrix.py --demo
python3 audit_evidence_matrix.py
```

The audited finite domain contains three sources, two slots, five possible record states (unavailable, absent, observed with owner A, observed with owner B, and executable), and five partitions into declared groups. This produces 5,000 combinations. The independent pairwise reference evaluates six permutations per combination, and two end-to-end records per combination (clean market and invalid market price). The checked report records 215,000 assertions. The domain is finite and synthetic, not a proof over all RPC inputs. The 68 unit tests include seven separate original quality self-tests.

## Offline import contract

Use `python3 review_evidence_matrix.py --input PRIVATE_BUNDLE.json` locally. Keep imports and their outputs private unless redistribution rights permit publication. The input is limited to 4 MB and must have exactly the keys snapshot, sources and as_of. Example shape (values below are illustrative and not an observed response):

```json
{
  "as_of": "2026-12-09T00:00:00+00:00",
  "snapshot": {
    "source_mode": "live_coingecko",
    "collected_at": "2026-12-09T00:00:00+00:00",
    "data": []
  },
  "sources": []
}
```

The legacy source_mode field describes the shape of the imported market record; the new report always labels external evidence imported_unverified. For nonempty source records supply source_id, group, mode (imported_unverified), network (solana-mainnet), commitment (finalized), the ordered deduplicated valid addresses in the snapshot, collected_at (timezone-aware receipt timestamp) and response (the exact-scope getMultipleAccounts JSON-RPC envelope, or null if unavailable). A trusted importer must establish these declarations; the file itself cannot prove them. Maximum twenty market rows and five declared sources. No credentials in the bundle. Public demo generation accepts only the built-in synthetic fixture; no imported report is published.

This is an offline supplemental tool, not a replacement for the existing authorized CoinGecko integration. No change to collection limits, API scopes, expiry, provider permissions or live execution. No new market-price verification, real provider independence claim, trading action, wallet or investment recommendation.
