# X Layer TapeOut Accelerate — feasibility research (2026-12-02)

Question: can we enter the X Layer TapeOut Accelerate hackathon ($100K USDT, 11 winners,
deadline 7 Dec 2026 23:59 UTC = 8 Dec 00:59 WAT) with a thin, genuine TapeOut integration
of our two-factor prediction agent, without cannibalising ETHGlobal (submit 6 Dec 18:00 WAT)?

## Verdict up front

**Conditional GO.** The integration is real and small: our agent's two-factor fire/no-fire
gate maps directly onto TapeOut NAND comparator circuits, and a working open-source
reference (ViperX) proves the exact pattern on X Layer mainnet. Estimated 14–20 hours of
focused work end-to-end for the upgraded concept (configurable gates + on-chain track
record + demo bench; netlist generation and the wrapper contract are already done in
prep — see spike-prep.md). The catch is the calendar: strictly inside the 6 Dec 18:00 → 8 Dec 00:59 WAT
window (~31 hours, ~22 waking) it is too tight against first-contact risk on an unfamiliar
protocol. It becomes a clean GO if we spend ~2 hours before 6 Dec (during ETHGlobal
downtime) creating our processor and taping out one test circuit, leaving 6–7 Dec for
integration, demo and submission only. Nigeria is eligible under the X Layer Terms as
written. Prizes are paid in stages on milestones, not as a lump sum, and winners face
identity checks.

## 1. What TapeOut is

TapeOut (launched 15 Aug 2026 by developer Blonskr) moves digital circuit design,
verification and "manufacturing" on-chain. The chain is the wafer; tokens are transistors.

- **Primitives:** NAND (logic) and LATCH (1-bit state). One transistor token (ERC-1155)
  = one NAND gate. Material cost is protocol-set: 1 transistor per NAND, 4 per LATCH.
- **Circuits:** you wire NAND/LATCH components in a browser Canvas (free, simulated
  locally), then click "Tape Out": the component tokens are burned and a Circuit NFT
  (ERC-721) is minted recording the netlist. Circuits are composable black boxes —
  anyone's taped-out circuit can be embedded in a new design.
- **Processors:** a processor is a factory/registry on TapeOut with its own transistor
  supply, mint price and revenue split, set at creation. You mint transistors under a
  processor, design circuits, and tape them out under it. Circuits get IDs like 3.2.250.
  Anyone can evaluate a circuit: `processor.eval` is a free read call (no gas, no wallet).
- **PoD (Proof of Design):** the mining mechanism. Developers submit circuits solving
  defined tasks (taskbank); verified circuits register as "mining machines" earning $BEM
  (21M cap, launched on BNB Chain 21 Aug 2026). Mining currently runs on BNB Chain
  processors (Behemoth, TapeOut); on X Layer there is no official $BEM — transistors are
  priced in OKB.
- **DeWEB:** websites whose files live inside a circuit's container (TAP-10 standard),
  served via tape:// addresses or a bound normal domain. Whoever holds the circuit can
  replace the files. A circuit container also owns a "motherboard" contract that executes
  RISC-V instructions with memory pages on-chain.
- **TapeKit:** the browser kernel / tooling for serving DeWEB sites (open-sourced Sep 2026).
- **TapeCode:** TapeOut's AI dev tool — generates apps from natural language, auto-reviews
  code, creates circuit containers, one-click deploys contracts and on-chain websites.
  Passed a Salus security review (Oct 2026). Runs on paid compute credits (top-ups get a
  +50% bonus through end of 2026).
- **TapeAPI:** on-chain service identity, API calls and signed result verification for
  AI services / MCP tools / inter-container calls (v2.x, Oct 2026).
- **TapeSend:** end-to-end encrypted messaging using circuit containers as identity.
- **FabX:** named in the hackathon judging criteria as an ecosystem capability; no
  detailed public docs found in this pass.

Chains: BNB Chain (origin), X Layer (chain ID 196), Base. Each chain has its own factory.
X Layer has a public testnet (chain 195), but hackathon submissions are expected to cite
mainnet processor addresses and circuit IDs (every public example is mainnet).

### What a minimal integration looks like (proven pattern)

ViperX (docs.viperx.site/security/tapeout-guardian) runs four TapeOut NAND comparator
circuits on X Layer mainnet as a trade-risk gate: leverage ≤ 20x (38 gates), slippage
≤ 2% (41), drawdown ≤ 25% (37), cooldown ≥ 10s (42). Each is a 16-bit comparator against
a constant baked into the netlist. A Solidity guardian contract calls `processor.eval`
before any trade; failure reverts with diagnostic bits. Their netlist generator
(`gen_comparator.py`) and contracts are open source. The Yuan Station entry shows the
full submission shape: processor deployed via the TapeOut factory on X Layer (unit price
0.0001 OKB + protocol fee), one taped-out circuit (3.2.250), a live DeWEB demo bench,
processor address + deployment wallet + description published.

### Real cost of taping out (X Layer, own processor)

From a documented 5 Oct 2026 tape-out of a 3,829-gate circuit on the author's own
processor #245: transistor purchases 0.38356 OKB (recoverable — the money goes to your
own processor and can be withdrawn), tape-out fee 0.0013 OKB, net cost ≈ 0.0023 OKB
including gas (well under $1). Using someone else's processor costs their unit price per
transistor and is not recoverable (e.g. XBOT charges 0.009 OKB/transistor — a 100-gate
circuit would cost ~0.9 OKB). **Route: create our own processor.** Upfront working
capital for a small circuit is a few dollars of OKB, mostly recoverable; net spend is
gas + a small protocol fee. We would need a small amount of OKB on X Layer (gas token);
the BAW wallet holds BNB on BSC, so one bridge/swap step is required.

Tooling: circuits are designed in the TapeOut Canvas (tapeout.net / TapeOutGo) or
generated programmatically as NAND netlists (Verilog → Yosys → NAND netlist is the
documented path; ViperX used a Python generator). Tape-out is one wallet transaction;
on BNB Chain a circuit is capped around ~5,700 gates by the per-tx gas limit — our
circuits (~40–100 gates) are far below any cap. Docs are community-grade (tapeout.work,
tape4fun.com, nand.aihashrate.stream) — usable, but expect friction.

## 2. Thin-integration concepts for our agent

Our agent (per hybrid-design.md / build-map.md): Factor A = fresh primary-source evidence
implies a probability; Factor B = live market price measurably wrong vs that evidence
(with liquidity). A call fires only when A AND B pass, plus a novelty check. Every call
carries stated probability, evidence packet, kill condition; calibration scoreboard and
evidence receipts are published.

### Concept 1 — "Two-Factor Gate Circuits" (recommended; upgraded 2026-12-02)

Tape out the fire/no-fire decision itself as on-chain NAND circuits on our own X Layer
processor. **Upgrade approved 2026-12-02:** the comparators are **two-input** — the
threshold is an input, not baked into the netlist — so the gates are a reusable public
toolkit (any agent can call them with its own thresholds), not just our agent's private
check. Netlists generated and exhaustively validated in prep (see spike-prep.md):

- Circuit 1 `evidence_ge`: evidence-implied probability (bps, 16-bit) ≥ threshold_bps
  (our default 6,500 = 65%) — two-input comparator, 112 gates.
- Circuit 2 `gap_ge`: mispricing gap (evidence prob − market price, bps) ≥ threshold_bps
  (our default 1,500 = 15 points) — same comparator netlist, 112 gates.
- Circuit 3 `liquidity_ge`: market liquidity/depth (saturated to 16 bits) ≥ threshold —
  same comparator netlist, 112 gates.
- Circuit 4 `fire`: 3-input AND of the three verdicts, 4 gates; output bit = CALL FIRES.

Total 340 gates across the four circuits (one shared comparator netlist, three tape-outs).

The agent computes the three input values off-chain from live evidence (unchanged), then
anyone — the agent, the dashboard, a sceptic — can call `processor.eval` for free and
verify the gate verdict. The Solidity wrapper (`CallGate.sol`, written and tested in
prep) is now **core, not optional**: it records each fired call on-chain (market id
hash, direction, evidence-receipt hash, the three gate inputs and thresholds, timestamp)
only after re-checking all four circuits via `eval` itself, and records the outcome when
the market resolves — so the calibration scoreboard is a tamper-evident public record
("the gate that fired this call is frozen in silicon-style logic on X Layer; here is the
eval anyone can re-run, and here is the on-chain record of how the call ended"). A live
**demo bench** page (spec in demo-bench-spec.md) lets judges type the three numbers and
watch the circuits answer in real time. This is genuinely TapeOut (the decision logic
lives in taped-out circuits, not Solidity constants — exactly the ViperX pitch), reuses
100% of the ETHGlobal agent core, and the novelty/calibration layers stay off-chain where
they belong (FAQ explicitly allows computation outside circuits).

Effort (revised 2026-12-02): netlist generation + wrapper contract DONE in prep.
Remaining: processor creation + funding 1h; mint + tape out 4 circuits 1–2h; deploy
CallGate + wire recording 1h; demo bench 2–3h; agent wiring + dashboard readout 2–3h;
submission (description + ≤3-min demo video + form) 2–3h. **Remaining ≈ 10–15h;
end-to-end ≈ 14–20h** (was 12–17h before the upgrade; the demo bench is the main add).
What can go wrong: netlist format mismatches (tape-out is irreversible — a wrong netlist
burns transistors and must be redone; mitigated by exhaustive off-chain validation +
fork rehearsal); TapeOutGo UI quirks on X Layer; OKB bridging delays; docs gaps forcing
trial and error. All are hour-scale risks, not day-scale, but they stack badly inside a
31-hour window.

### Concept 2 — "Receipts on DeWEB"

Publish the evidence-receipts dashboard as a DeWEB site inside a circuit container (via
TapeCode/TapeKit), with a normal domain bound so anyone can open it. TapeOut use =
hosting + container identity; the agent and gate logic stay off-chain.

Effort ≈ 6–10h, but higher uncertainty: TapeCode runs on paid credits (pricing not
published in sources read), and ViperX — a competent team — built its DeWEB package but
had **not published** it, which hints at publishing friction. Judges score "Ecosystem
Integration" — hosting-only scores shallower than decision logic in circuits.
**Weaker than Concept 1; only as an add-on if time remains.**

### Concept 3 — Hybrid (Concept 1 + one DeWEB page)

Gate circuits plus a single DeWEB page that reads live `eval` results. Strongest entry,
+3–5h over Concept 1. Only if the pre-6-Dec spike goes smoothly.

## 3. Eligibility — Nigeria

Event terms (OKX page): participants 18+; "Restricted Persons under the X Layer Terms
of Service are ineligible"; organizer may verify eligibility and require winners to
complete identity checks; prizes paid **in stages** as winners develop their projects,
on milestone schedules agreed per team; winners must provide a self-custodial wallet;
participants bear taxes and participation costs; shortlisted teams attend an offline
Demo Day.

X Layer Terms of Service (web3.okx.com/help/x-layer-terms-of-service, updated
28 Apr 2026), clause 1(m)–(n):

- **Restricted Location:** Cuba, Iran, North Korea, Crimea/Donetsk/Sevastopol/Luhansk,
  any country under Singapore/EU/UK/US embargo or sanctions, or designated high-risk /
  non-cooperative on AML principles by an intergovernmental group such as FATF.
- **Restricted Person:** citizen/resident/ordinarily located in a Restricted Location,
  sanctioned persons, or entities controlled by them.

**Nigeria is not named and is not under US/EU/UK/Singapore embargo.** Nigeria has been
on the FATF grey list (increased monitoring), which is not the "high risk or
non-cooperative" black-list designation the clause points at. Under the Terms as
written, a Nigerian resident is **eligible to enter**. Residual risks are at the payment
stage, not entry: winner identity checks (our passport expired Oct 2026; the NIN card
worked for Fiverr IDV — OKX's accepted documents are unknown), the organizer's right to
request verification and refuse payment "where legally required", staged milestone
payments (prize is not a lump sum and requires continued development with X Layer/
TapeOut), and offline Demo Day travel costs if shortlisted. One third-party review site
lists Nigeria among "OKX restricted countries" for some exchange services; that conflicts
with a Nov 2026 source saying Nigeria is not fully restricted, and neither overrides the
X Layer ToS text, which is the governing definition for this event.

## 4. Submission requirements (from the OKX event page)

- Submit through the designated submission form (linked from the Build X page) before
  **7 Dec 2026 23:59 UTC** (deadline marked provisional; the event page governs).
- Project description must explain: the product/service, target users and how to reach
  them, the proposed revenue model, and why users would pay and keep using it.
  (Circuit/tool projects may instead explain use cases and commercial applications.)
- **Circuit projects: processor contract address + circuit ID.**
- **Websites/apps/tools: an access link** + explanation of which TapeOut ecosystem
  projects/features are used.
- Existing projects: describe the substantial new development completed during the
  event (event window opened 16 Oct 2026, so 3–7 Dec work counts).
- Demo video: recommended ≤ 3 minutes, covering the problem, a demo of core features,
  target users/business model, and how TapeOut is used. Listed under judging criteria —
  treat as required in practice.
- Judging: user value & commercial potential; innovation; ecosystem integration
  (DeWEB, FabX, TapeCode, TapeKit, TapeSend named); product readiness/UX; demo video.
- Prizes: 1st 20,000 USDT (×1); 2nd 10,000 USDT (×5); 3rd 6,000 USDT (×5). Paid in
  stages on agreed milestones after eligibility verification.

## 5. Feasibility verdict

**Conditional GO — with a pre-6-Dec spike; NO-GO if everything must happen after
6 Dec 18:00 WAT.**

Reasoning: the build itself is small (12–17h) and reuses the ETHGlobal agent wholesale —
the TapeOut layer is four comparator circuits and a readout. The risk is not size, it is
first-contact friction (unfamiliar factory UI, irreversible tape-outs, OKB funding,
community-grade docs) landing inside a ~22-waking-hour window right after an ETHGlobal
submission push, with a demo video and a commercial-potential write-up still to produce.
ETHGlobal must not be cannibalised: its build order already fills 3–6 Dec.

Mini plan if GO (updated 2026-12-02 for the upgraded concept; netlists + CallGate
already prepped and validated — see spike-prep.md):

- **3–5 Dec (spike, ~2h total, in ETHGlobal downtime):** create our X Layer processor via
  the TapeOut factory; fund BEM + OKB; mint the transistor supply; tape out the
  two-input `evidence_ge` test circuit and verify `eval` from a script. This burns down
  every unknown while ETHGlobal is still the priority. If the spike fails or eats more
  than ~3h, abort the X Layer entry.
- **6 Dec evening (after ETHGlobal submit, ~2h):** tape out the remaining three circuits
  (`gap_ge`, `liquidity_ge`, `fire`); deploy CallGate against the four circuit IDs.
- **7 Dec morning (~4–5h):** wire the agent to call eval + record fired calls via
  CallGate; build the demo bench page; dashboard shows circuit verdicts next to each
  receipt. (Demo bench is the first cut if time squeezes — it is one static file.)
- **7 Dec afternoon (~3h):** record the ≤3-min demo; write the submission description
  (product, users, revenue model, TapeOut usage, processor address + circuit IDs);
  submit via the form well before 23:59 UTC.

If the spike cannot be scheduled before 6 Dec, the honest call is NO-GO: keep the
calendar for ETHGlobal (6 Dec) and Long Tail (15 Dec), where the same agent core earns
more per hour.

## Sources

- OKX event page: https://web3.okx.com/xlayer/build-x-series (requirements, judging,
  FAQ, full event terms)
- X Layer Terms of Service: https://web3.okx.com/help/x-layer-terms-of-service
  (clause 1(m) Restricted Location, 1(n) Restricted Person)
- ViperX TapeOut guardian docs: https://docs.viperx.site/security/tapeout-guardian
  (mainnet comparator circuits, open-source generator)
- Build a small circuit (costed tape-out example):
  https://nand.aihashrate.stream/en/build/
- TapeOut ecosystem overviews: https://tapeout.work/ ,
  https://www.bit.fan/en/news/list/tapeout-ecosystem-bnb-chain-onchain-hardware-bem-dae7863b-en-keyName-60331347 ,
  https://www.aicoin.com/en/article/553585
- TapeOut weekly report (TapeCode, TapeAPI, hackathon launch):
  https://teletype.in/@wessd6/tapeoutweekrep
- Event listings corroborating dates/terms: https://grants.watch/programs/x-layer-tapeout-accelerate ,
  https://opengrants.io/guides/crypto-grants/
