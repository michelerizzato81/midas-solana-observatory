# MIDAS | Solana Data Reliability Observatory

Open-source release candidate built from 6 December 2026 during the Long Tail hackathon. **Submitted to the Long Tail Analytics, Data & Media track on 6 December 2026. Judging pending.** A read-only audit tool for researchers and developers who need to inspect data quality before interpreting sampled Solana DEX market data.



## Comparative Evidence Review (9 December 2026)

The new bounded offline report compares two evidence reviews in chronological reference-clock order. It aligns unique valid addresses independently of market row order; duplicates are excluded rather than arbitrarily paired. Sample entry/exit counts are not inferred account lifecycle events. The review queue separately exposes market flags and RPC metadata disagreement or missing evidence, even when both occur on one row.

- [Synthetic comparative review on the reviewer site](https://michelerizzato81.github.io/midas-reviewer/observatory-comparative-review.html) · [HTML source](docs/comparative-review.html)
- [Machine-readable synthetic report](COMPARATIVE_REVIEW_DEMO.json) · [Method and import contract](COMPARATIVE_REVIEW.md)

```sh
python3 compare_evidence.py --demo
python3 -m unittest discover -v
python3 quality.py --self-test
```

82 tests passed (75 discovery tests plus seven existing quality self-tests); 14 new comparative-report tests cover chronological ordering, source and row permutations, duplicates, malformed addresses, empty/disjoint samples, mixed modes, flags and anonymized output. The original 215,000-assertion Evidence Matrix audit remains exactly reproducible. The synthetic example has five comparable unique rows, one ambiguous duplicate address, one sample entry and one sample exit. Four rows lose and one gains the strongest review disposition. This is a change in evidence-review eligibility, not proof of on-chain or economic change. No new provider request or live result.

## Evidence Matrix — supplemental cross-source review (9 December 2026)

**[Updated 65-second demonstration on X](https://x.com/michelerizzato_/status/2130581822736380172)** — edited captures of the actual public browser demonstrations and reproducible synthetic audit results. Earlier live evidence is identified separately; not a continuous screen recording or a new live test. The local Full HD source video was decoded in full before upload.

This additive offline module separates market-record quality from RPC account metadata and reports evidence limitations without an invented confidence score. It distinguishes same-slot agreement, same-slot conflict, different-slot variation, agreement across slots, a single declared source group and unavailable evidence. A contradictory same-slot observation is not hidden by majority voting; repeated endpoints in the same declared group do not establish independent corroboration.

The original review's `passed` flag establishes bounded account observation and collection freshness, not market-record correctness. An injected-response regression reproduces a passing original review with an invalid market price; the new matrix explicitly marks that row as requiring market review. Duplicate addresses are flagged on every occurrence. Corroborated metadata is not proof of DEX identity, price accuracy, executable liquidity or independent infrastructure.

- [Synthetic Evidence Matrix demo on the reviewer site](https://michelerizzato81.github.io/midas-reviewer/observatory-evidence-matrix.html) · [HTML source (offline fallback)](docs/evidence-matrix.html)
- [Method and import contract](EVIDENCE_MATRIX_REVIEW.md)
- [Independent synthetic audit](EVIDENCE_MATRIX_AUDIT.json) · [synthetic example report](EVIDENCE_MATRIX_DEMO.json)

```sh
python3 -m unittest discover -v
python3 quality.py --self-test
python3 review_evidence_matrix.py --demo
python3 audit_evidence_matrix.py
```

Recorded on 9 December: 68 tests passed (22 existing discovery tests, seven existing quality self-tests and 39 supplemental tests). The finite-domain synthetic audit checked 5,000 combinations, 30,000 provider-order evaluations and 10,000 end-to-end report evaluations against a separate pairwise oracle, yielding 215,000 assertions with no discrepancy. These are aggregate assertion counts, not independent market observations. The new review makes no provider request and does not change the original live collector, gateway scope, API authorization or expiry. Imported evidence is always marked imported_unverified; public HTML is limited to the built-in synthetic demo. Earlier authorized live results remain separate evidence.


## Run
Python 3.10+; standard library only. From the project directory:
```sh
python3 quality.py --self-test
python3 -m unittest -v test_observatory
python3 observatory.py --mode demo --output output/demo
```
Open output/demo/index.html in a browser. This mode uses wholly synthetic market data and RPC outcomes.

## How CoinGecko API is used
Live mode requests the first bounded sample (maximum 20 rows) from the Solana trending-pools endpoint. An authorized Analyst API key must be supplied as COINGECKO_ANALYST_API_KEY in the process environment. Never include a key in source, a browser page, a screenshot, or a public report. See .env.example (placeholder only; it is not automatically loaded).
```sh
python3 observatory.py --mode live --output private_output/live
```
The CLI checks sampled collection age, duplicate identifiers, missing/invalid numeric fields and valid base58 public-key length. Collection time is not quote time. CoinGecko data is attributed in the generated report. Live collection was tested successfully on 6 December 2026: 20 CoinGecko pool rows were retrieved and all 20 distinct addresses were observed through the public Solana RPC. No raw live market data or credentials are included in this repository. Do not publish market-data snapshots without reviewing the applicable API licence and attribution requirements.

## How Solana is used
The read-only public getMultipleAccounts RPC method queries deduplicated sampled pool addresses using finalized commitment. Missing accounts at the reported slot are distinct from unavailable evidence. The returned account owner/executable metadata provides limited context; existence does not establish DEX pool identity, market price correctness, liquidity accuracy or consensus health. A separate adapter test using two known public protocol accounts passed; this was not a market-pool test. No wallet, trading, transaction or payment.

## Dashboard
Standalone HTML generated from a JSON report. Search, filter flagged rows, view count charts and export the report. Synthetic and live modes are labeled and cannot be mixed. No externally loaded JavaScript. No server or network request is needed to view the generated report.

## Tests and limitations
21 Python tests passed (7 base + 14 integration and validation tests). Chromium desktop/mobile rendering, search, filters and JSON export have been checked using the synthetic demonstration. No independent market price validation, exhaustive market coverage or production-readiness claim. No API credentials, private records, real funds or fabricated live observations.
Source documentation: https://docs.coingecko.com/ ; https://solana.com/docs/rpc/http/getmultipleaccounts ; https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data/

## Submission readiness
Live API and Solana account-observation checks have passed. The repository, reproducible public demo, two screenshots and public demo video are available. The entry was submitted on 6 December 2026. Receipt of the entry does not establish eligibility, selection or a prize. Verify redistribution terms before publishing any real market data.

## Public demo and recorded evidence

- [Interactive synthetic demo](https://michelerizzato81.github.io/midas-solana-observatory/)
- [54-second demo video on X](https://x.com/michelerizzato_/status/2129630962266886472)

Open docs/index.html for the self-contained public demonstration. The interactive rows and RPC outcomes are synthetic; the separate, dated evidence panel reports the aggregate authorized live integration test. Live mode is reproducible with an independently authorized Analyst API key; keep generated market reports private unless your licence expressly allows redistribution. The demo does not share the applicant's credentials or provide reusable CoinGecko data. Source code is MIT; no third-party data or branding rights are granted. AI-assisted development.

## Build window
All Observatory source and integration features in this release were developed on 6 December 2026. No claim is made that the project has been accepted for a prize.

## Screenshots

Desktop preview of the public demonstration (synthetic interactive data and separately recorded live test summary):

![Desktop demonstration](screenshots/desktop.png)

Narrow-screen preview:

![Narrow-screen demonstration](screenshots/narrow.png)


## Post-submission integration evidence — 7 December 2026

The existing engine was retested through the authenticated private MIDAS gateway: 20 CoinGecko pool rows, 20 observed accounts at finalized slot 478643759, a fresh snapshot and 0 flagged rows. See AUTHENTICATED_GATEWAY_TEST_20261207.json. This confirms the bounded engine integration, not independent market-price accuracy or the subscription tier. No raw market data or credentials are published. The existing submitted entry and public synthetic demo are unchanged.


## Reviewer quick start — authenticated bounded snapshot

Additive post-submission reviewer aid, 7 December 2026. The original engine, interactive synthetic demo, video and submitted entry remain unchanged.

From a clean checkout, Python 3.10+ and the standard library:

```sh
python3 -m unittest -v
python3 quality.py --self-test
python3 review_observatory.py --demo
```

All 29 tests passed: 14 original discovery tests, seven original quality tests and eight new reviewer tests. The synthetic review contains five rows, four distinct valid addresses and four flagged rows; it makes no provider or RPC requests.

For an actual snapshot, use one operator-controlled local gateway with an independently authorized CoinGecko key stored in an owner-only file (mode 0600). If using a shared key, reuse the existing approved gateway and cumulative ledger instead of starting parallel independent gateways.

Terminal 1:

```sh
python3 backend/run_gateway.py --authorized-key-file /path/to/private-key --state-dir /path/to/private-state --confirm-authorized
```

Terminal 2:

```sh
python3 review_observatory.py --live --gateway-socket /path/to/private-state/gateway.sock
```

The adapter uses the existing quality and account-observation engine, with a maximum of 20 pool rows, one gateway snapshot request and one exact-scope finalized getMultipleAccounts RPC call. It rejects unexpected methods, addresses, duplicate requests and malformed RPC envelopes. Reports contain aggregate counts only, not raw market data. The optional --output NEW_FILE.json writes the aggregate report to a new private file. Data by CoinGecko API.

**Recorded real result:** 20 pool rows, 20 distinct valid addresses and 20 observed accounts, no flagged rows in the bounded sample, finalized slot 478703545, fresh collection timestamp, one new authenticated CoinGecko request and one finalized RPC request. The bounded gateway stopped. See LIVE_REVIEW.json. Results vary with source availability and current market data. SYNTHETIC_REVIEW.json is a separate offline scenario.

Account existence is not independent proof of pool identity, price accuracy, executable liquidity or consensus health. Collection freshness is not quote freshness. No subscription tier is independently certified. No transaction, wallet operation or financial recommendation. Judging remains pending.
