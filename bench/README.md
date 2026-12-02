# Demo bench

**Live: https://two-factor-gate-bench.netlify.app**

A single static page that lets anyone watch the Two-Factor Gate circuits
judge calls on X Layer mainnet, live, from the browser. No wallet, no
gas: every read is a free `eth_call` against the public X Layer RPC
(`https://rpc.xlayer.tech`).

What is on the page:

- **Hero stats**: `CallGate.stats()` read live (calls recorded /
  resolved / correct).
- **Gate playground**: type evidence, gap and liquidity numbers (and
  thresholds) and watch each circuit answer via `processor.eval`, with a
  FIRE / NO-FIRE banner and a `CallGate.checkGates` cross-check. The
  hand-written ABI encoders are verified byte-identical against `cast`
  at build time.
- **CallGate scoreboard**: recorded calls via `getCall`, each with a
  live re-verify of its gate inputs.
- **Paper ledger**: the agent's logged calls with the gate inputs
  derived from them; the on-chain verdicts reproduce the ledger's
  fired/watchlist decisions.
- **Guides**: "How to read this page" and "How a trader uses this,
  step by step", collapsed by default.

## Build

```bash
cd bench
python3 build_bench.py   # writes index.html, checks encoders vs cast
```

Requires Python 3, Node (for the JS syntax/encoder checks) and Foundry's
`cast` (on PATH, or set `CAST_BIN`). `template.html` is the source;
`build_bench.py` injects `ledger.json` into it and writes `index.html`.
`index.html` is a build artifact and is not committed.

`ledger.json` is generated from the agent's paper ledger by
`gen_ledger_json.py` (the ledger itself lives with the agent, outside
this repo; the generated JSON is committed so the bench builds as-is).

Serve `index.html` from any static host. The live deployment is on
Netlify.

## Auto-refresh

`refresh_bench.py` keeps the live bench current: it regenerates
`ledger.json` from the agent's paper ledger, compares a hash of
`ledger.json` + `template.html` against the last deployed state, and
only rebuilds and redeploys when something changed. It runs every
3 hours, shortly after the agent's market scan, so new calls appear
on the bench without a manual rebuild. Run it by hand any time:

```bash
python3 refresh_bench.py          # deploy only if changed
python3 refresh_bench.py --force  # rebuild and redeploy regardless
```
