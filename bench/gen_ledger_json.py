#!/usr/bin/env python3
"""Generate ledger.json for the demo bench from the paper ledger markdown.

Parses ~/workspace/ethglobal-agentic-markets/paper-ledger.md entries and
derives the CallGate gate inputs for each entry:
  evidenceBps = agent probability for the chosen side x 100
  gapBps      = |agent probability - market price| gap points x 100
  liquidity   = 0 (every entry records $0 liquidity on the Delphi trading page;
                paper calls fired on competition odds — stated openly)
Ledger-rule thresholds (from the ledger's own rules header):
  evidence >= 7000 bps (70%), gap >= 2500 bps (25 points), liquidity >= 0.
The derived FIRE/NO-FIRE is cross-checked against the ledger's recorded
FIRED/watchlist decision; any mismatch is printed loudly.
"""
import json
import re
import sys

LEDGER = "/home/hatch/workspace/ethglobal-agentic-markets/paper-ledger.md"
OUT = "/home/hatch/workspace/xlayer-tapeout/demo-bench/ledger.json"

THR = {"evidence": 7000, "gap": 2500, "liquidity": 0}


def field(block, name):
    m = re.search(rf"^- {re.escape(name)}[^:\n]*: (.+)$", block, re.M)
    return m.group(1).strip() if m else ""


def main():
    text = open(LEDGER).read()
    # entries start at "### " or "## 2026-"
    parts = re.split(r"\n(?=#{2,3} 2026-)", text)
    entries = []
    for part in parts:
        m = re.match(r"#{2,3} (.+)", part)
        if not m or "Market:" not in part:
            continue
        title = m.group(1).strip()
        market = field(part, "Market")
        evidence = field(part, "Evidence")
        factor_a = field(part, "Factor A")
        prob_line = field(part, "Agent probability")
        factor_b = field(part, "Factor B")
        call = field(part, "Call")
        kill = field(part, "Kill condition")
        status = field(part, "Status")

        fired = call.startswith("FIRED")
        # chosen side + agent probability for that side.
        # prob_line after field extraction looks like:
        #   "99%. Market price at logging: 77% Yes (...)"
        #   "20% (No 80%). Market price at logging: 57% Yes (...)"
        #   "~80%. Market price at logging: 54% Yes (...)"
        side = "YES"
        agent_pct = None
        mm = re.match(r"~?(\d+)%", prob_line)
        if mm:
            yes_pct = int(mm.group(1))
            no_m = re.search(r"\(No (\d+)%\)", prob_line)
            if no_m and int(no_m.group(1)) > yes_pct:
                side, agent_pct = "NO", int(no_m.group(1))
            else:
                side, agent_pct = "YES", yes_pct
        if "Paper position: No" in call:
            side = "NO"
        elif "paper position: Yes" in call:
            side = "YES"

        mp = re.search(r"Market price at logging: (\d+)% Yes", prob_line)
        market_yes_pct = int(mp.group(1)) if mp else None

        gm = re.search(r"[Gg]ap (?:only )?(\d+) points", factor_b)
        gap_points = int(gm.group(1)) if gm else None

        # delphi market url + uuid
        um = re.search(r"https://delphi\.fyi/market/([0-9a-f-]{36})", market)
        market_uuid = um.group(1) if um else None
        qm = re.search(r'"([^"]+)"', market)
        question = qm.group(1) if qm else title

        gate = {
            "evidenceBps": agent_pct * 100 if agent_pct is not None else None,
            "gapBps": gap_points * 100 if gap_points is not None else None,
            "liquidity": 0,
            "thresholds": THR,
        }
        gates_pass = (
            gate["evidenceBps"] is not None
            and gate["gapBps"] is not None
            and gate["evidenceBps"] >= THR["evidence"]
            and gate["gapBps"] >= THR["gap"]
            and gate["liquidity"] >= THR["liquidity"]
        )

        entries.append(
            {
                "title": title,
                "question": question,
                "marketUuid": market_uuid,
                "marketUrl": f"https://delphi.fyi/market/{market_uuid}" if market_uuid else None,
                "direction": side,
                "agentProbabilityPct": agent_pct,
                "marketYesPct": market_yes_pct,
                "gapPoints": gap_points,
                "factorA": factor_a,
                "factorB": factor_b,
                "call": call,
                "fired": fired,
                "killCondition": kill,
                "status": status,
                "evidence": evidence,
                "gateInputs": gate,
                "gatesPassDerived": gates_pass,
            }
        )

    mismatches = [e for e in entries if e["gatesPassDerived"] != e["fired"]]
    data = {
        "generatedFrom": "paper-ledger.md (Two-Factor Prediction Agent, started 2026-12-01)",
        "thresholds": THR,
        "thresholdNote": (
            "Ledger rules: evidence-implied probability 70%+ while market trades at 45% or "
            "below (or mirror image) => evidence >= 7000 bps, gap >= 2500 bps. Liquidity is "
            "recorded as 0 for every entry: the Delphi trading page showed $0 liquidity / 0 "
            "trades at logging, so paper calls fired on competition odds only. A real-money "
            "deployment must set a non-zero liquidity floor."
        ),
        "discipline": {
            "marketsOnBoardPerScan": 50,
            "marketsOnBoardSource": "competition.delphi.fyi board, 50 open markets listed (market scan log 2026-12-01 23:10 WAT)",
            "ledgerEntries": len(entries),
            "fired": sum(1 for e in entries if e["fired"]),
            "watchlist": sum(1 for e in entries if not e["fired"]),
        },
        "entries": entries,
    }
    with open(OUT, "w") as fh:
        json.dump(data, fh, indent=2)
    print(f"wrote {OUT}: {len(entries)} entries, "
          f"{data['discipline']['fired']} fired, {data['discipline']['watchlist']} watchlist")
    for e in entries:
        print(f"  {'FIRED' if e['fired'] else 'watch'} derived={'FIRE' if e['gatesPassDerived'] else 'NO-FIRE'} "
              f"{e['direction']} ev={e['gateInputs']['evidenceBps']} gap={e['gateInputs']['gapBps']} :: {e['title'][:60]}")
    if mismatches:
        print("MISMATCH between derived gates and ledger decision:", file=sys.stderr)
        for e in mismatches:
            print("  ", e["title"], file=sys.stderr)
        sys.exit(1)
    print("derived gate verdicts match the ledger's fired/watchlist decisions for all entries")


if __name__ == "__main__":
    main()
