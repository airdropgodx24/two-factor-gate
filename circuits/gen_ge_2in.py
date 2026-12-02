#!/usr/bin/env python3
"""Generate TapeOut (TAP-02) netlists for the configurable two-factor gates.

Two-input 16-bit unsigned comparator: output 1 iff value >= threshold.
  pins 0..15  = value_bps     (LSB first)
  pins 16..31 = threshold_bps (LSB first)
Built as value + ~threshold + 1: a ripple carry chain where
  carry_{i+1} = maj(value_i, NOT threshold_i, carry_i), carry_0 = 1,
and the final carry is 1 exactly when value >= threshold.
maj(a,b,c) = NAND3(NAND(a,b), NAND(b,c), NAND(a,c))  (6 NAND2 gates)
Per bit: 1 INV + 6 = 7 gates; 16 bits = 112 gates.

Also generates the fire combiner: 3-input AND (4 NAND gates).

Follows the same pattern as viperx/contracts/tapeout/gen_comparator.py
(Builder + vendored TAP-02 reference evaluator for encode/load/beat checks).
Pure local Python: no network, no wallet interaction.

Usage:
    python3 gen_ge_2in.py [--out-dir DIR]
Writes evidence_ge_2in.json, gap_ge_2in.json, liquidity_ge_2in.json, fire.json.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "viperx/contracts/tapeout/vendor"))
import tap02_reference as ref  # noqa: E402

CONST0, CONST1 = 0, 1
BITS = 16


class Builder:
    """Appends NAND elements; signal indices follow TAP-02 §2 numbering."""

    def __init__(self, n_in: int):
        self.n_in = n_in
        self.els: list[ref.Element] = []

    def inp(self, i: int) -> int:
        return 2 + i

    def nand(self, a: int, b: int) -> int:
        idx = 2 + self.n_in + len(self.els)
        self.els.append(ref.Element(ref.NAND, [a, b], first_out=idx))
        return idx

    def inv(self, a: int) -> int:
        return self.nand(a, a)

    def maj(self, a: int, b: int, c: int) -> int:
        """Majority of three signals in 6 NAND2 gates."""
        n1 = self.nand(a, b)
        n2 = self.nand(b, c)
        n3 = self.nand(a, c)
        # NAND3(n1, n2, n3) = NAND(INV(NAND(n1, n2)), n3)
        return self.nand(self.inv(self.nand(n1, n2)), n3)

    def and3(self, a: int, b: int, c: int) -> int:
        """3-input AND in 4 NAND gates."""
        ab = self.inv(self.nand(a, b))
        return self.inv(self.nand(ab, c))


def build_ge_2in(bits: int = BITS) -> Builder:
    """value >= threshold via value + ~threshold + 1 carry chain."""
    b = Builder(2 * bits)
    carry = CONST1
    for i in range(bits):
        v = b.inp(i)
        nt = b.inv(b.inp(bits + i))
        carry = b.maj(v, nt, carry)
    # Output (final carry) must be the last signal produced.
    assert carry == 2 + 2 * bits + len(b.els) - 1, "output is not the last signal"
    return b


def build_fire() -> Builder:
    b = Builder(3)
    out = b.and3(b.inp(0), b.inp(1), b.inp(2))
    assert out == 2 + 3 + len(b.els) - 1, "output is not the last signal"
    return b


def bits_of(v: int, n: int) -> list[int]:
    return [(v >> i) & 1 for i in range(n)]


def check_ge(circuit, pairs: list[tuple[int, int]]) -> tuple[list[str], list[str]]:
    inputs, outputs = [], []
    for v, t in pairs:
        word = bits_of(v, BITS) + bits_of(t, BITS)
        _, out = ref.beat(circuit, [], word)
        want = int(v >= t)
        if out != [want]:
            raise SystemExit(f"reference evaluator disagrees at v={v} t={t}: got {out}, want {want}")
        inputs.append("0x" + ref.pack(word).hex())
        outputs.append("0x" + ref.pack(out).hex())
    return inputs, outputs


def ge_pairs() -> list[tuple[int, int]]:
    """Boundary-heavy vector set: every threshold's neighbourhood + spread + random."""
    top = (1 << BITS) - 1
    pairs: set[tuple[int, int]] = set()
    # Corners and the equality diagonal neighbourhood at key thresholds.
    for t in (0, 1, 2, 100, 1499, 1500, 1501, 6499, 6500, 6501, 10000, 32767, 32768, 65534, 65535):
        for v in (0, 1, t - 1, t, t + 1, top - 1, top):
            if 0 <= v <= top:
                pairs.add((v, t))
    # Every value against a few fixed thresholds (full sweeps).
    for t in (0, 1, 6500, 32768, 65535):
        pairs |= {(v, t) for v in range(1 << BITS)}
    # Every threshold against a few fixed values.
    for v in (0, 1, 6500, 32768, 65535):
        pairs |= {(v, t) for t in range(1 << BITS)}
    rng = random.Random(20261202)
    pairs |= {(rng.randrange(top + 1), rng.randrange(top + 1)) for _ in range(4096)}
    return sorted(pairs)


def write_ge(name: str, out_dir: Path) -> dict:
    b = build_ge_2in()
    netlist = ref.encode(b.els)
    circuit = ref.load(netlist, 2 * BITS, 1)
    pairs = ge_pairs()
    inputs, outputs = check_ge(circuit, pairs)
    # Bounded subset for on-chain replay: corners + even spread.
    keep = sorted({0, len(pairs) - 1, *range(0, len(pairs), max(1, len(pairs) // 64))})
    doc = {
        "name": name,
        "kind": "ge_2in",
        "bits": BITS,
        "operands": "pins 0..15 = value_bps (LSB first), pins 16..31 = threshold_bps (LSB first); output 1 iff value >= threshold",
        "generatedBy": f"python3 gen_ge_2in.py (circuit {name})",
        "nIn": 2 * BITS,
        "nOut": 1,
        "gates": circuit.n_gates,
        "netlist": "0x" + netlist.hex(),
        "vectorsCheckedOffChain": len(pairs),
        "inputs": [inputs[i] for i in keep],
        "outputs": [outputs[i] for i in keep],
    }
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"{name}: 16-bit value >= threshold (2-input), {circuit.n_gates} NAND gates, "
          f"{len(netlist)} bytes, {len(pairs)} vectors verified, {len(keep)} kept for chain -> {path}")
    return doc


def write_fire(out_dir: Path) -> dict:
    b = build_fire()
    netlist = ref.encode(b.els)
    circuit = ref.load(netlist, 3, 1)
    inputs, outputs = [], []
    for x in range(8):
        word = bits_of(x, 3)
        _, out = ref.beat(circuit, [], word)
        want = int(x == 7)
        if out != [want]:
            raise SystemExit(f"reference evaluator disagrees at x={x}: got {out}, want {want}")
        inputs.append("0x" + ref.pack(word).hex())
        outputs.append("0x" + ref.pack(out).hex())
    doc = {
        "name": "fire",
        "kind": "and3",
        "bits": 1,
        "operands": "pin 0 = evidence verdict, pin 1 = gap verdict, pin 2 = liquidity verdict; output 1 iff all three are 1",
        "generatedBy": "python3 gen_ge_2in.py (circuit fire)",
        "nIn": 3,
        "nOut": 1,
        "gates": circuit.n_gates,
        "netlist": "0x" + netlist.hex(),
        "vectorsCheckedOffChain": 8,
        "inputs": inputs,
        "outputs": outputs,
    }
    path = out_dir / "fire.json"
    path.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"fire: 3-input AND, {circuit.n_gates} NAND gates, {len(netlist)} bytes, "
          f"8 vectors verified -> {path}")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default=str(HERE / "circuits"))
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("evidence_ge_2in", "gap_ge_2in", "liquidity_ge_2in"):
        write_ge(name, out_dir)
    write_fire(out_dir)


if __name__ == "__main__":
    main()
