#!/usr/bin/env python3
"""Independent validation of the two-input gate netlists.

Decodes the TAP-02 byte format from scratch (no imports from the ViperX repo
or the generator) and checks:
  1. scalar simulation on boundary vectors,
  2. BIT-PARALLEL EXHAUSTIVE simulation over ALL 2^32 (value, threshold)
     pairs for the comparators (chunked by threshold: for each threshold,
     all 65,536 values are simulated simultaneously as 65,536-bit integers),
  3. exhaustive 8-vector check for the fire combiner,
  4. cross-check of each JSON's stored vectors.

Format: signals 0 = const 0, 1 = const 1, 2..2+nIn-1 = inputs (LSB first),
then each element produces the next signal. NAND record: opcode 0x00, then
two 3-byte big-endian signal indices. Output = last signal.
"""
import json
import sys
import time
from pathlib import Path

BASE = Path.home() / "workspace/xlayer-tapeout/circuits"
BITS = 16
TOP = (1 << BITS) - 1


def decode(netlist: bytes, n_in: int):
    els = []
    p = 0
    while p < len(netlist):
        op = netlist[p]; p += 1
        assert op == 0x00, f"unexpected opcode {op:#x} at {p-1} (only NAND expected)"
        a = int.from_bytes(netlist[p:p + 3], "big"); p += 3
        b = int.from_bytes(netlist[p:p + 3], "big"); p += 3
        els.append((a, b))
    assert p == len(netlist), "trailing bytes"
    return els


def simulate(els, n_in: int, x: int) -> int:
    sig = [0, 1] + [(x >> i) & 1 for i in range(n_in)]
    for a, b in els:
        assert a < len(sig) and b < len(sig), "forward reference"
        sig.append(1 - (sig[a] & sig[b]))
    return sig[-1]


def unpack(data: bytes, n: int):
    return [(data[i >> 3] >> (i & 7)) & 1 if (i >> 3) < len(data) else 0 for i in range(n)]


def check_json_vectors(d, els):
    n_in, n_out = d["nIn"], d["nOut"]
    for inp_hex, out_hex in zip(d["inputs"], d["outputs"]):
        bits = unpack(bytes.fromhex(inp_hex[2:]), n_in)
        x = sum(b << i for i, b in enumerate(bits))
        want = unpack(bytes.fromhex(out_hex[2:]), n_out)[0]
        assert simulate(els, n_in, x) == want, f"JSON vector mismatch at x={x:#x}"
    print(f"  JSON vectors: {len(d['inputs'])} all match independent simulation")


def check_comparator(path: Path):
    d = json.loads(path.read_text())
    assert d["kind"] == "ge_2in" and d["nIn"] == 32 and d["nOut"] == 1
    els = decode(bytes.fromhex(d["netlist"][2:]), 32)
    print(f"{path.name}: decoded {len(els)} NAND elements; file claims gates={d['gates']}")
    assert len(els) == d["gates"], "gate count mismatch"

    # --- scalar boundary vectors: (value, threshold) -> value >= threshold ---
    boundary = [(0, 0), (0, 1), (1, 0), (6499, 6500), (6500, 6500), (6501, 6500),
                (10000, 6500), (65535, 65535), (0, 65535), (65535, 0),
                (32768, 32767), (32767, 32768), (1500, 1500), (1499, 1500)]
    for v, t in boundary:
        got, want = simulate(els, 32, v | (t << 16)), int(v >= t)
        print(f"  {'OK ' if got == want else 'FAIL'} v={v:6d} t={t:6d} -> {got} (want {want})")
        assert got == want, f"mismatch at v={v} t={t}"

    # --- bit-parallel exhaustive over all 2^32 pairs, chunked by threshold ---
    # Value-bit patterns: bit i of the value, as a 65536-bit int over v=0..65535.
    vbits = []
    for i in range(BITS):
        pat = 0
        block = (1 << (1 << i)) - 1  # ones-run length 2^i
        # build by repetition: pattern period 2^(i+1), ones in upper half
        period = 1 << (i + 1)
        chunk = ((1 << (1 << i)) - 1) << (1 << i)
        reps = (1 << BITS) // period
        pat = 0
        for r in range(reps):
            pat |= chunk << (r * period)
        vbits.append(pat)
    MASK = (1 << (1 << BITS)) - 1
    t0 = time.time()
    total_bad = 0
    for t in range(1 << BITS):
        sig = [0, MASK] + vbits + [MASK if (t >> i) & 1 else 0 for i in range(BITS)]
        for a, b in els:
            sig.append(MASK ^ (sig[a] & sig[b]))
        want = MASK ^ ((1 << t) - 1)  # bits v >= t
        if sig[-1] != want:
            bad = bin(sig[-1] ^ want).count("1")
            total_bad += bad
            print(f"  FAIL threshold={t}: {bad} mismatched values")
            assert total_bad == 0
        if t % 16384 == 16383:
            print(f"  ... thresholds 0..{t} exhaustive-clean ({time.time() - t0:.0f}s)")
    print(f"  bit-parallel exhaustive: all {(1 << 32):,} (value, threshold) pairs, "
          f"0 mismatches ({time.time() - t0:.0f}s)")

    check_json_vectors(d, els)
    print(f"  {path.name} VALIDATION PASSED")


def check_fire(path: Path):
    d = json.loads(path.read_text())
    assert d["kind"] == "and3" and d["nIn"] == 3 and d["nOut"] == 1
    els = decode(bytes.fromhex(d["netlist"][2:]), 3)
    print(f"{path.name}: decoded {len(els)} NAND elements; file claims gates={d['gates']}")
    assert len(els) == d["gates"], "gate count mismatch"
    for x in range(8):
        got, want = simulate(els, 3, x), int(x == 7)
        print(f"  {'OK ' if got == want else 'FAIL'} in={x:03b} -> {got} (want {want})")
        assert got == want
    check_json_vectors(d, els)
    print(f"  {path.name} VALIDATION PASSED")


def main():
    names = sys.argv[1:] or ["evidence_ge_2in.json", "gap_ge_2in.json",
                             "liquidity_ge_2in.json", "fire.json"]
    for n in names:
        p = BASE / n
        if n == "fire.json":
            check_fire(p)
        else:
            check_comparator(p)
    print("ALL VALIDATION PASSED")


if __name__ == "__main__":
    main()
