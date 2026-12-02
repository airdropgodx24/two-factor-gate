# Two-Factor Gate

**A prediction agent's fire/no-fire decision, taped out as NAND circuits on X Layer, with an on-chain track record anyone can verify.**

Two-Factor Gate takes the decision rule of a live prediction-market evidence agent and moves it on-chain. Instead of trusting the agent's word that a call passed its checks, the checks themselves are digital circuits manufactured on X Layer mainnet with [TapeOut](https://tapeout.work/). Every fired call is recorded by the `CallGate` contract only after the contract itself re-runs the circuits and gets a FIRE verdict. Anyone can re-run the same evaluations from a terminal and reproduce every verdict. No wallet, no gas, no trust in us.

Built for the **X Layer TapeOut Accelerate** hackathon and **ETHGlobal Agentic Markets**.

## How it works

The agent only fires a call when two independent factors agree: fresh primary-source evidence, and a mispricing between that evidence and the market price, in a market liquid enough to matter. That rule is four circuits:

```
evidence (bps)  ──┐
evidence thr    ──┤ circuit 1: evidence >= threshold ──┐
gap (bps)       ──┤ circuit 2: gap >= threshold      ──┤ circuit 4: FIRE
gap thr         ──┤ circuit 3: liquidity >= floor    ──┘  (3-input AND)
liquidity       ──┘
liquidity floor ──┘
```

- **Circuits 1 to 3** are two-input comparators: 32 input pins (16 for the value, 16 for the threshold, both LSB-first), 1 output pin, 112 NAND gates each. Because the threshold is an input rather than baked into the netlist, one circuit serves every threshold. Retuning the agent never needs a re-tape-out.
- **Circuit 4** is the fire combiner: 3 input pins (the three gate verdicts), 1 output, 4 NAND gates. It outputs 1 only when all three gates pass.
- **`CallGate`** wraps the circuits into a track record. `recordCall` re-checks all four circuits on-chain and reverts unless the fire circuit says FIRE, then stores the call (market hash, direction, evidence-receipt hash, gate inputs, thresholds, timestamp). `recordOutcome` stores the market resolution once, and derives correctness from the recorded direction. `stats()` is the public calibration scoreboard: calls fired, resolved, correct.

Inputs wider than 16 bits (raw liquidity) are saturated to 65535 by the caller, never truncated. Input packing follows the TAP-02 convention: bit *i* of the input word is pin *i*, so a comparator input is 4 bytes little-endian of `value | (threshold << 16)`.

## Live on X Layer mainnet (chain 196)

| Piece | Address |
| --- | --- |
| TapeOut factory | `0x1f09DAeFA827f02CBb40967cc91b259763760761` |
| Processor "Two-Factor Gate" (TFG) | `0x9515C120004Bd435361F9e179247656EF3c19f8E` |
| Transistors (ERC-1155) | `0xc0b51AA3E808692173524854f014b6Ad33A45744` |
| CallGate | `0x608dc135886d3600373a79a3dc512d1b62ff66cf` |

| Circuit | Role | Inputs | Outputs | NAND gates |
| --- | --- | --- | --- | --- |
| 1 | Evidence comparator (`value >= threshold`) | 32 | 1 | 112 |
| 2 | Mispricing-gap comparator | 32 | 1 | 112 |
| 3 | Liquidity comparator | 32 | 1 | 112 |
| 4 | Fire combiner (3-input AND) | 3 | 1 | 4 |

The three comparator netlists are byte-identical (784 bytes each, sha256 `2396ac0f5952a51b...`); the fire netlist is 28 bytes. All 340 minted transistors were burned by the four tape-outs (112 + 112 + 112 + 4), exactly to zero.

## Verify it yourself

`eval` is a view function, so verification is a free read. With [Foundry](https://getfoundry.sh/):

```bash
RPC=https://rpc.xlayer.tech
PROC=0x9515C120004Bd435361F9e179247656EF3c19f8E

# Circuit 1, value 6500 vs threshold 6500 -> 0x01 (pass)
# Input = 4 bytes LE of 6500 | (6500 << 16) = 0x64196419
cast call $PROC 'eval(uint256,bytes)(bytes)' 1 0x64196419 --rpc-url $RPC

# Circuit 1, value 6499 vs threshold 6500 -> 0x00 (fail)
cast call $PROC 'eval(uint256,bytes)(bytes)' 1 0x63196419 --rpc-url $RPC

# Circuit 1, value 0 vs threshold 0 -> 0x01 (pass)
cast call $PROC 'eval(uint256,bytes)(bytes)' 1 0x00000000 --rpc-url $RPC
```

Expected results, all confirmed live on 2026-12-02: `(6500, 6500) -> 1`, `(6499, 6500) -> 0`, `(0, 0) -> 1`, plus `(6501, 6500) -> 1` and `(10000, 6500) -> 1`. The fire circuit passes only `111` out of all 8 input combinations.

You can also ask `CallGate` to run all four gates at once:

```bash
CG=0x608dc135886d3600373a79a3dc512d1b62ff66cf

# checkGates(evidence, gap, liquidity, evidenceThr, gapThr, liquidityThr)
# -> (evidence, gap, liquidity, fire)
cast call $CG 'checkGates(uint16,uint16,uint16,uint16,uint16,uint16)(bool,bool,bool,bool)' \
  8000 3700 65535 7000 2500 1000 --rpc-url $RPC
# -> (true, true, true, true)
```

## Live demo: the gates judge real markets

On 2026-12-02 we ran `checkGates` (read-only `eth_call`) against the agent's real readings, using the agent's published thresholds (evidence 7000 bps, gap 2500 bps, liquidity floor 1000; liquidity saturated to 65535). The on-chain gates reproduced every fire/no-fire decision in the agent's paper ledger:

| Case | Evidence | Gap | Verdict |
| --- | --- | --- | --- |
| Rhine river gauge, the call the agent fired on 2026-12-01 | 8000 | 3700 | **FIRE** (all gates pass) |
| Korean budget market, agent watchlisted it but did not fire | 7000 | 300 | NO-FIRE, blocked by the **gap gate** |
| Rhine again, fresh readings on 2026-12-02 | 8500 | 1700 | NO-FIRE, blocked by the **gap gate** (the market had caught up to the agent, so the mispricing edge was gone) |

Thresholds are per-call inputs to `CallGate`, so the same circuits enforce whatever rule the operator publishes. The circuits judge the numbers; the numbers and their evidence receipts are published off-chain and anchored by hash in every recorded call.

You can run the same checks yourself on the live demo bench: https://two-factor-gate-bench.netlify.app (source in `bench/`).

## Trust model, stated plainly

- The contracts prove: *for the recorded inputs, the taped-out circuits said FIRE, at the recorded time.* Anyone can re-run `eval` on the recorded inputs and check.
- They cannot prove the inputs were honest. The evidence itself lives off-chain, anchored by `evidenceHash` to the published receipt, so a dishonest input is at least a permanent, attributable one.
- They cannot prove the outcome. The operator records resolutions; each is checkable against the venue's public resolution.
- What this removes: silent editing of history, cherry-picked records, and verdicts that never passed the gates. The record is append-only, and outcomes can be recorded once and never changed.

## Repo layout

```
circuits/    Netlist JSONs for the four circuits, the Python generator
             (gen_ge_2in.py) and the netlist validators. evidence_ge.json
             is the superseded constant-threshold design, kept for reference.
callgate/    CallGate.sol (dependency-free, solc 0.8.24) and its Foundry
             test suite (9 tests against a mock processor).
bench/       The live demo bench (see bench/README.md): a static page
             where anyone can type three numbers and watch the circuits
             answer live, plus the CallGate scoreboard and paper ledger.
wiring/      Agent-to-CallGate wiring: record_call.py builds and
             simulates recordCall payloads for fired calls (recording
             stays owner-signed), the operator-options note, and the
             Rhine sample payload/receipt/simulation proof.
docs/        Design documents: CallGate design, demo bench spec,
             competition research, tape-out prep notes.
tools/       The user-signed tape-out pages (single-file HTML, hand-written
             ABI encoder, hold no keys and never auto-send: every step
             shows its payload and waits for a wallet confirmation) and
             the fork-simulation scripts used to validate the circuits
             before any mainnet tape-out.
```

## Build and test

```bash
# CallGate tests (Foundry)
cd callgate
forge install foundry-rs/forge-std
forge test -vv

# Regenerate and validate the netlists (pure Python, no network)
cd ../circuits
python3 gen_ge_2in.py
python3 validate_netlist_2in.py
```

The comparator netlists were validated exhaustively before tape-out: all 4,294,967,296 (value, threshold) pairs checked against the reference implementation with zero mismatches, plus fork simulations of the exact tape-out and eval calls.

## Status and roadmap

Done and live:

- Processor created, 340 transistors minted, all four circuits taped out and verified on X Layer mainnet.
- `CallGate` deployed and wired to circuits 1 to 4; `checkGates` verified against real market readings.
- **Demo bench live** at https://two-factor-gate-bench.netlify.app (source in `bench/`): gate playground, CallGate scoreboard, paper ledger, trader walkthrough.
- **Agent wiring live** (source in `wiring/`): `record_call.py` builds and simulates `recordCall` payloads; recording stays operator-signed via a signing page (see `wiring/OPERATOR-OPTIONS.md`).
- **First call recorded on-chain** (2026-12-02): the Rhine NO call, evidence 8000 bps, gap 3700 bps, tx `0xf094de56d59b224854a60a6713c38718808653fa0b23d34205b55a305da2f6bd`. `stats()` now reads 1 recorded / 0 resolved / 0 correct.

In progress:

- **Calibration scoreboard**: `stats()` is rendered live on the bench; still to add are per-call evidence-receipt pages, scanned-vs-fired discipline counts, and a novelty check so the agent never fires on stale evidence.

## Credits

Built on [TapeOut](https://tapeout.work/) by Blonskr, on OKX X Layer. The TAP-02 input-packing and saturation conventions follow the open-source ViperX reference implementation, which proved this pattern on X Layer mainnet first. The prediction agent behind the gates runs on the Delphi evidence-mining competition; this repo is its on-chain decision layer.

License: MIT.
