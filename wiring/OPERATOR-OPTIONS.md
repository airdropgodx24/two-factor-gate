# CallGate recording — operator options (prep note, nothing deployed)

Status 2026-12-02: CallGate is live at
`0x608dc135886d3600373a79a3dc512d1b62ff66cf` (X Layer 196), owner =
`0x309d107e9117059a58fc6d597968f6c64bb656f4` (the user's wallet).
`recordCall` and `recordOutcome` are **owner-only**. The agent cannot record
a call by itself today. Three ways to close the loop:

## (a) User signs each record via a signing page — RECOMMENDED NOW

- How: `wiring/record_call.py` builds + simulates the exact `recordCall`
  payload for a fired call; the user opens the record signing page
  (built alongside, same pattern as sign pages 1–2), pastes/loads the
  payload, sees every decoded argument, and taps to sign from the owner
  wallet. Outcomes recorded the same way (`recordOutcome` card on the page).
- Cost: one wallet tap per fired call + one per outcome. Gas per record
  ≈ 1.02M gas (≈ 0.00002 OKB at 0.02 gwei) — negligible.
- Risk: none new. No new keys, no new contracts, owner stays the user's
  wallet. The only friction is human latency: a call is recorded when the
  user next taps, not the second it fires. Fired calls are rare (2 in the
  paper ledger so far), so this is cheap today.
- Note: BAW cannot sign chain-196 calls at all (risk engine blocks every
  X Layer tx, code 351803), so the owner wallet signing directly is also
  the *only* route that works with the current contracts.

## (b) v2 CallGate with an operator role for a gas-funded agent wallet — SCALE PATH

- How: deploy CallGate v2 adding an `operator` address allowed to call
  `recordCall`/`recordOutcome` (owner keeps `setCircuits` and operator
  rotation). The agent holds a fresh EOA key, funded with a small OKB
  float, and records automatically when a call fires.
- Cost: one user-signed deploy (~1.7M gas ≈ 0.000035 OKB) + keeping the
  operator wallet funded. Historical calls stay on v1 (or migrate reads
  to v2; v1 remains verifiable forever).
- Risk: a hot key on the VM. If compromised, an attacker can record
  junk calls — but the gates still enforce on-chain, so junk must carry
  passing inputs; the real damage is false *outcomes* (operator records
  resolutions). Mitigations: operator key holds only gas float (no other
  funds), outcomes remain publicly checkable against venue resolutions,
  owner can rotate/revoke the operator at any time. This is the right
  move when call volume makes manual taps the bottleneck — not before.

## (c) Transfer ownership to an agent wallet — NOT RECOMMENDED

- How: v2 (or a setter) moves `owner` to an agent-controlled wallet.
- Cost: same deploy as (b).
- Risk: strictly worse than (b). The agent wallet would also control
  `setCircuits` — it could point the gates at different circuits and
  rewrite what future records mean. The user's wallet loses the kill
  switch. No benefit over (b). Skip.

## Recommendation

Ship **(a)** now: script + signing page are built and simulation-proven
(Rhine sample: owner simulation OK → call id 0; non-owner → NotOwner;
failing gates → GateNotPassed). Revisit **(b)** when fired-call volume
makes per-call taps painful, or when the demo needs a fully automatic
record. Never **(c)**.
