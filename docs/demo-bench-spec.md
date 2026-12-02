# Demo bench — live gate verifier page (spec, not built yet)

One static page whose whole job is to let a judge (or anyone) watch the
taped-out circuits answer in real time: type three numbers, see three gate
verdicts and the final FIRE / NO-FIRE, computed by `processor.eval` on X Layer
mainnet — no wallet, no gas, nothing to trust but the chain.

## Page contents

- **Inputs (left column):** three numeric fields with the agent's live
  defaults pre-filled —
  - Evidence probability (bps, 0–10000; default 6500)
  - Mispricing gap (bps, 0–10000; default 1500)
  - Liquidity (raw units; default = current market depth sample)
  Each paired with an editable **threshold** field (defaults 6500 / 1500 /
  liquidity floor). Thresholds are inputs to the circuits, so changing one
  re-runs the same circuit — the "configurable gates" point, made visible.
- **Verdicts (right column):** one card per gate (PASS/FAIL + the circuit ID
  and processor address it was read from), then a large FIRE / NO-FIRE banner
  from the fire circuit.
- **Receipt line:** the exact packed input bytes and raw `eval` outputs,
  shown small under each card, plus a "verify it yourself" snippet
  (`cast call <processor> 'eval(uint256,bytes)(bytes)' <id> <hex> --rpc-url
  https://rpc.xlayer.tech`) so a sceptic can reproduce every verdict from a
  terminal.
- **Track-record strip (bottom):** live `stats()` from CallGate once deployed
  (calls fired / resolved / correct) with a link to the contract on the X
  Layer explorer. Until CallGate is deployed this strip is hidden.

## Behaviour

- On any input change (debounced ~300 ms): pack each comparator input as
  4 bytes LE of `value | (threshold << 16)` (value saturated to 65535, never
  truncated), call `eval` for the three comparators, then `eval` the fire
  circuit with the three verdict bits. Show a spinner per card while in
  flight; never show a stale verdict as current.
- Reads go through a plain JSON-RPC `eth_call` to `https://rpc.xlayer.tech`
  (chain 196) — `eval` is a view function, so no wallet connection, no
  signature, no gas. Processor address + four circuit IDs are constants at
  the top of the script, filled in after tape-out.
- Error states are explicit: RPC unreachable → "chain read failed, retrying";
  out-of-range input → inline note and clamp display (the circuit still gets
  the saturated value, and the receipt line shows what was actually sent).

## Tech notes

- Single static HTML file, vanilla JS + `fetch` JSON-RPC (no framework, no
  build step, no CDN dependency beyond the page itself). Hosted wherever the
  receipts dashboard already lives; link goes in the submission as the
  "access link" for the app/tool category alongside processor address +
  circuit IDs for the circuit category.
- ABI encoding is done by hand (selector for `eval(uint256,bytes)` +
  head/tail offsets) to avoid pulling in a web3 library; ~40 lines.
- Build estimate: 2–3 h including styling to match the receipts dashboard.

## Demo-video use (≤3 min)

0:00 problem (agent verdicts are claims) → 0:30 bench: type a real fired
call's numbers, all gates PASS, FIRE → 1:00 drag evidence below threshold,
watch it flip to NO-FIRE live → 1:30 terminal `cast call` reproduces the same
verdict → 2:00 CallGate record of that call on the explorer → 2:30 close
(product, users, revenue model, TapeOut usage).
