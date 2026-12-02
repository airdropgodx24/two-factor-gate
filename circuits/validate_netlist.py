#!/usr/bin/env python3
"""Independent validation of the generated evidence_ge netlist.

Decodes the TAP-02 byte format from scratch (no imports from the ViperX repo)
and simulates the NAND network against plain integer comparison.
Format (from the netlist bytes themselves + TAP-02 spec summary):
  signals: 0 = const 0, 1 = const 1, 2..2+nIn-1 = inputs (LSB first),
  then each element produces the next signal index.
  NAND record: opcode 0x00, then two 3-byte big-endian signal indices.
"""
import json
import sys
from pathlib import Path

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "workspace/xlayer-tapeout/circuits/evidence_ge.json"
d = json.loads(path.read_text())
netlist = bytes.fromhex(d["netlist"][2:])
n_in, n_out, k = d["nIn"], d["nOut"], d["min"]

# --- independent decode ---
els = []
p = 0
while p < len(netlist):
    op = netlist[p]; p += 1
    assert op == 0x00, f"unexpected opcode {op:#x} at {p-1} (only NAND expected)"
    a = int.from_bytes(netlist[p:p+3], "big"); p += 3
    b = int.from_bytes(netlist[p:p+3], "big"); p += 3
    els.append((a, b))
assert p == len(netlist), "trailing bytes"
print(f"decoded {len(els)} NAND elements; file claims gates={d['gates']}")
assert len(els) == d["gates"], "gate count mismatch"

def simulate(x: int) -> int:
    sig = [0, 1] + [(x >> i) & 1 for i in range(n_in)]
    for a, b in els:
        assert a < len(sig) and b < len(sig), "forward reference"
        sig.append(1 - (sig[a] & sig[b]))
    return sig[-1]  # single output = last signal

# --- required vectors ---
required = [0, 6499, 6500, 6501, 10000, 65535]
for x in required:
    got, want = simulate(x), int(x >= k)
    status = "OK " if got == want else "FAIL"
    print(f"  {status} x={x:6d} -> {got} (want {want})")
    assert got == want, f"mismatch at {x}"

# --- exhaustive ---
bad = [x for x in range(1 << n_in) if simulate(x) != int(x >= k)]
print(f"exhaustive 0..{(1 << n_in) - 1}: {len(bad)} mismatches")
assert not bad

# --- cross-check the JSON's own vectors ---
def unpack(data: bytes, n: int):
    return [(data[i >> 3] >> (i & 7)) & 1 if (i >> 3) < len(data) else 0 for i in range(n)]

for inp_hex, out_hex in zip(d["inputs"], d["outputs"]):
    bits = unpack(bytes.fromhex(inp_hex[2:]), n_in)
    x = sum(b << i for i, b in enumerate(bits))
    want = unpack(bytes.fromhex(out_hex[2:]), n_out)[0]
    assert simulate(x) == want, f"JSON vector mismatch at x={x}"
print(f"JSON vectors: {len(d['inputs'])} all match independent simulation")
print("VALIDATION PASSED")
