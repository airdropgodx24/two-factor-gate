# CallGate — on-chain track record design (prep only, NOT deployed)

Status 2026-12-02: source written and compile-checked locally (Foundry 1.10.0,
solc 0.8.24, 9/9 tests pass against a mock processor). Nothing deployed, no
transactions sent. Deployment needs the user's explicit go-ahead and the real
processor address + circuit IDs from the tape-outs.

## Purpose

The receipts dashboard and calibration scoreboard are claims until they are
anchored somewhere the agent cannot quietly edit. CallGate makes every fired
call a public, tamper-evident record whose gate verdict was checked **by the
contract itself** against the taped-out TapeOut circuits, not taken from the
agent's word. Anyone can re-run `processor.eval` on the recorded inputs and
reproduce every verdict.

## Files

- `callgate/src/CallGate.sol` — the contract (dependency-free; owner check is manual).
- `callgate/test/CallGate.t.sol` — Foundry tests with a mock processor
  (circuits 1–3 = two-input comparators, circuit 4 = 3-input AND).
- `callgate/foundry.toml` — solc 0.8.24; forge-std remapped from the ViperX clone.

Run: `cd ~/workspace/xlayer-tapeout/callgate && forge test -vv`

## Interface to TapeOut

Only `eval(uint256 id, bytes calldata inputs) external view returns (bytes memory)`
on the processor (selector verified against deployed bytecode in ViperX's
`ITapeOut.sol`, and used by our fork sims). Input packing follows TAP-02 §5:
bit i of the input word is pin i, byte i/8, bit i%8 (little-endian).

- Comparator input (32 pins): pins 0..15 = value (LSB first), pins 16..31 =
  threshold (LSB first) → 4 bytes LE of `value | (threshold << 16)`.
- Fire input (3 pins): bit0 evidence verdict, bit1 gap verdict, bit2 liquidity
  verdict → 1 byte.
- Output: first byte, bit 0.

Inputs wider than 16 bits (raw liquidity) are **saturated** to 65535 by the
caller, never truncated — same convention as ViperX's `TapeOutSignal`.

## Recording flow

`recordCall(marketId, direction, evidenceHash, evidenceBps, gapBps, liquidity,
evidenceThr, gapThr, liquidityThr)` — owner-only:

1. Calls `eval` on the three comparator circuits with the supplied
   value/threshold pairs.
2. Calls `eval` on the fire circuit with the three verdict bits.
3. Reverts `GateNotPassed` unless the fire output is 1.
4. Stores the call (market id hash, direction 0=NO/1=YES, evidence-receipt
   hash, the three gate inputs, the three thresholds, `block.timestamp`) and
   emits `CallRecorded`.

`recordOutcome(id, resolvedYes)` — owner-only, once per call: stores the
market's resolution, derives correctness from the recorded direction, updates
the aggregate counters, emits `OutcomeRecorded`.

`checkGates(...)` is public and read-only: it runs the same four evals without
recording, so the dashboard and demo bench can verify any candidate verdict
before (or without) recording it.

## Public reads (the scoreboard)

- `callCount()`, `getCall(id)` — full record of every call.
- `stats()` → (total fired, resolved, correct) — the calibration headline.
- `wasCorrect(id)` — per-call verdict once resolved.

## Trust model, stated plainly

- The contract proves: *for the recorded inputs, the taped-out circuits said
  FIRE, at the recorded time.* It cannot prove the inputs were honest (the
  evidence itself lives off-chain, anchored by `evidenceHash` to the published
  receipt) and it cannot prove the outcome (the owner records resolutions;
  each is checkable against the venue's public resolution).
- What it removes: silent editing of history, cherry-picked records, and
  verdicts that never passed the gates. The record is append-only; outcomes
  can be recorded once and never changed.
- Circuit IDs are owner-updatable (`setCircuits`) so a re-taped circuit does
  not orphan the ledger; historical calls keep their recorded inputs, and the
  submission names the circuit IDs they were checked against.

## Deployment sketch (when approved)

Constructor: `(processor, evidenceCircuitId, gapCircuitId, liquidityCircuitId,
fireCircuitId)` — processor = our TapeOut processor from `createCPU`, circuit
IDs = the four tape-outs (1..4 in tape-out order). Deployer = BAW wallet
(owner). One ordinary contract-creation tx; note the BAW CLI cannot sign
contract-creation (AgentGate lesson) — deployment route to be settled at
execution time (e.g. Binance Wallet dApp deploy page, user's hands).
Size (forge build --sizes): 7,237 bytes runtime / 7,784 initcode; deploy gas
≈ 3M (≈ 0.00006 OKB at 0.02 gwei), to be confirmed at execution.
