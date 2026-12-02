#!/usr/bin/env python3
"""Build + simulate a CallGate.recordCall payload for one fired call.

No signing, no transactions: this script only
  1. derives marketId = keccak256("delphi:" + <delphi market uuid>) and
     evidenceHash = keccak256(<evidence receipt text>),
  2. ABI-encodes recordCall(bytes32,uint8,bytes32,uint16,uint16,uint16,
     uint16,uint16,uint16) by hand,
  3. simulates it with eth_call from the CallGate owner address,
  4. prints a ready-to-sign summary (and optionally writes a JSON payload
     file a signing page can consume).

Conventions (documented so the record stays reproducible):
  marketId     = keccak256("delphi:" + marketUuid)   [venue + Delphi market UUID]
  evidenceHash = keccak256(receiptText)              [the exact published receipt text]
  direction    = 0 (NO) / 1 (YES)
  gate inputs  = evidenceBps (agent probability for the chosen side, bps),
                 gapBps (|agent - market| gap, bps), liquidity (saturated to 65535)
  thresholds   = default evidence 7000, gap 2500, liquidity 0
                 (the paper ledger's two-factor rule; liquidity 0 only because
                 Delphi paper markets showed $0 liquidity — set a real floor
                 for any real-money use)

Usage:
  record_call.py --market-uuid <uuid> --direction NO \
      --evidence-bps 8000 --gap-bps 3700 --liquidity 0 \
      --receipt-file receipt.txt [--out payload.json] [--also-checks]

  --also-checks additionally simulates from a non-owner (expect NotOwner)
  and with a failing evidence input (expect GateNotPassed).
"""
import argparse
import json
import sys
import urllib.request

RPC = "https://rpc.xlayer.tech"
CALLGATE = "0x608dc135886d3600373a79a3dc512d1b62ff66cf"
OWNER = "0x309d107e9117059a58fc6d597968f6c64bb656f4"
NON_OWNER = "0x000000000000000000000000000000000000dEaD"
SEL_RECORD_CALL = "7c41dd71"  # recordCall(bytes32,uint8,bytes32,uint16,uint16,uint16,uint16,uint16,uint16)
ERR_NOT_OWNER = "30cd7471"
ERR_GATE_NOT_PASSED = "9cd4c6a9"
ERR_BAD_DIRECTION = "1cf681cb"

# ---------------------------------------------------------------- keccak-256
# Pure-python Keccak-256 (original Keccak padding 0x01, rate 1088).
# Verified against `cast keccak` in the sample run.
_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_RHO = [
    [0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56], [27, 20, 39, 8, 14],
]
_MASK = (1 << 64) - 1


def _rotl(x, n):
    return ((x << n) | (x >> (64 - n))) & _MASK if n else x


def _keccak_f(state):
    for rc in _RC:
        c = [state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x][y] ^= d[x]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rotl(state[x][y], _RHO[x][y])
        for x in range(5):
            for y in range(5):
                state[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) & _MASK
        state[0][0] ^= rc
    return state


def keccak256(data: bytes) -> bytes:
    rate = 136
    state = [[0] * 5 for _ in range(5)]
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    for off in range(0, len(padded), rate):
        block = padded[off:off + rate]
        for i in range(rate // 8):
            lane = int.from_bytes(block[i * 8:(i + 1) * 8], "little")
            state[i % 5][i // 5] ^= lane
        state = _keccak_f(state)
    out = bytearray()
    while len(out) < 32:
        for i in range(rate // 8):
            out += state[i % 5][i // 5].to_bytes(8, "little")
            if len(out) >= 32:
                break
        if len(out) < 32:
            state = _keccak_f(state)
    return bytes(out[:32])


# ---------------------------------------------------------------- ABI encode
def u256(n):
    return f"{int(n):064x}"


def sat16(v):
    v = int(v)
    return 0 if v < 0 else (65535 if v > 65535 else v)


def build_record_call(market_id: bytes, direction: int, evidence_hash: bytes,
                      ev, gap, liq, ev_thr, gap_thr, liq_thr) -> str:
    if direction not in (0, 1):
        raise ValueError("direction must be 0 (NO) or 1 (YES)")
    return (
        "0x" + SEL_RECORD_CALL
        + market_id.hex()
        + u256(direction)
        + evidence_hash.hex()
        + u256(sat16(ev)) + u256(sat16(gap)) + u256(sat16(liq))
        + u256(sat16(ev_thr)) + u256(sat16(gap_thr)) + u256(sat16(liq_thr))
    )


# ---------------------------------------------------------------- JSON-RPC
_rpc_id = 0


def rpc(method, params):
    global _rpc_id
    _rpc_id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _rpc_id, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        j = json.load(resp)
    return j


def simulate(frm, data):
    j = rpc("eth_call", [{"from": frm, "to": CALLGATE, "data": data, "value": "0x0"}, "latest"])
    if "error" in j:
        err = j["error"]
        return {"ok": False, "error": err.get("message", ""), "data": err.get("data", "")}
    return {"ok": True, "result": j["result"]}


def estimate_gas(frm, data):
    j = rpc("eth_estimateGas", [{"from": frm, "to": CALLGATE, "data": data, "value": "0x0"}, "latest"])
    if "error" in j:
        return None, j["error"].get("message", "")
    return int(j["result"], 16), ""


def revert_name(data_hex):
    d = (data_hex or "").lower().removeprefix("0x")
    if d.startswith(ERR_NOT_OWNER):
        return "NotOwner"
    if d.startswith(ERR_GATE_NOT_PASSED):
        return "GateNotPassed"
    if d.startswith(ERR_BAD_DIRECTION):
        return "BadDirection"
    return "unknown revert"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market-uuid", required=True, help="Delphi market UUID")
    ap.add_argument("--direction", required=True, choices=["YES", "NO"])
    ap.add_argument("--evidence-bps", type=int, required=True)
    ap.add_argument("--gap-bps", type=int, required=True)
    ap.add_argument("--liquidity", type=int, default=0)
    ap.add_argument("--evidence-thr", type=int, default=7000)
    ap.add_argument("--gap-thr", type=int, default=2500)
    ap.add_argument("--liquidity-thr", type=int, default=0)
    ap.add_argument("--receipt-file", help="file with the exact evidence receipt text")
    ap.add_argument("--receipt-text", help="evidence receipt text (alternative to --receipt-file)")
    ap.add_argument("--evidence-hash", help="precomputed 0x evidence hash (skips receipt hashing)")
    ap.add_argument("--out", help="write ready-to-sign JSON payload to this path")
    ap.add_argument("--also-checks", action="store_true",
                    help="also simulate non-owner (NotOwner) and failing-gate (GateNotPassed) variants")
    args = ap.parse_args()

    direction = 1 if args.direction == "YES" else 0
    market_id = keccak256(f"delphi:{args.market_uuid}".encode())

    if args.evidence_hash:
        evidence_hash = bytes.fromhex(args.evidence_hash.removeprefix("0x"))
        receipt_desc = f"precomputed hash {args.evidence_hash}"
    else:
        if args.receipt_file:
            receipt = open(args.receipt_file).read()
        elif args.receipt_text:
            receipt = args.receipt_text
        else:
            ap.error("one of --receipt-file / --receipt-text / --evidence-hash is required")
        evidence_hash = keccak256(receipt.encode())
        receipt_desc = f"keccak256 of {len(receipt)}-char receipt text"

    data = build_record_call(market_id, direction, evidence_hash,
                             args.evidence_bps, args.gap_bps, args.liquidity,
                             args.evidence_thr, args.gap_thr, args.liquidity_thr)

    print("=== CallGate.recordCall — ready-to-sign payload (simulation only, nothing sent) ===")
    print(f"to:            {CALLGATE}  (CallGate, X Layer 196)")
    print(f"from (owner):  {OWNER}")
    print(f"value:         0")
    print(f"marketId:      0x{market_id.hex()}  = keccak256('delphi:{args.market_uuid}')")
    print(f"direction:     {direction} ({args.direction})")
    print(f"evidenceHash:  0x{evidence_hash.hex()}  ({receipt_desc})")
    print(f"gate inputs:   evidenceBps={sat16(args.evidence_bps)} gapBps={sat16(args.gap_bps)} liquidity={sat16(args.liquidity)}")
    print(f"thresholds:    evidence={sat16(args.evidence_thr)} gap={sat16(args.gap_thr)} liquidity={sat16(args.liquidity_thr)}")
    print(f"calldata:      {data}")

    sim = simulate(OWNER, data)
    if sim["ok"]:
        ret = int(sim["result"], 16) if sim["result"] not in ("0x", "") else None
        print(f"SIMULATION from owner: OK — recordCall would succeed, new call id = {ret}")
    else:
        print(f"SIMULATION from owner: REVERT ({revert_name(sim['data'])}) — {sim['error']}")
    gas, gerr = estimate_gas(OWNER, data)
    print(f"gas estimate:  {gas if gas else 'failed: ' + gerr}")

    if args.also_checks:
        sim2 = simulate(NON_OWNER, data)
        print(f"SIMULATION from non-owner: {'OK (unexpected!)' if sim2['ok'] else 'REVERT ' + revert_name(sim2['data']) + ' (expected)'}")
        bad = build_record_call(market_id, direction, evidence_hash,
                                6000, args.gap_bps, args.liquidity,
                                args.evidence_thr, args.gap_thr, args.liquidity_thr)
        sim3 = simulate(OWNER, bad)
        print(f"SIMULATION failing evidence (6000 < {args.evidence_thr}): "
              f"{'OK (unexpected!)' if sim3['ok'] else 'REVERT ' + revert_name(sim3['data']) + ' (expected)'}")

    if args.out:
        payload = {
            "to": CALLGATE, "from": OWNER, "value": "0x0", "data": data,
            "chainId": 196,
            "decoded": {
                "marketUuid": args.market_uuid,
                "marketId": "0x" + market_id.hex(),
                "direction": direction, "directionLabel": args.direction,
                "evidenceHash": "0x" + evidence_hash.hex(),
                "evidenceBps": sat16(args.evidence_bps), "gapBps": sat16(args.gap_bps),
                "liquidity": sat16(args.liquidity),
                "evidenceThr": sat16(args.evidence_thr), "gapThr": sat16(args.gap_thr),
                "liquidityThr": sat16(args.liquidity_thr),
            },
            "simulationFromOwner": "ok" if sim["ok"] else f"revert:{revert_name(sim['data'])}",
            "gasEstimate": gas,
        }
        with open(args.out, "w") as fh:
            json.dump(payload, fh, indent=2)
        print(f"payload written: {args.out}")

    return 0 if sim["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
