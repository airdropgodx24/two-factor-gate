#!/usr/bin/env python3
"""Build demo-bench/index.html from template.html + ledger.json.

Also verifies:
- the embedded JS parses (node --check on the extracted script)
- the hand ABI encoders are byte-identical to cast references for
  eval(1, packed 8000/7000), checkGates(8000,3700,5000,7000,2500,1000),
  getCall(0), stats(), circuitInfo(1)
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAST = (os.environ.get("CAST_BIN") or shutil.which("cast")
        or os.path.expanduser("~/.foundry/bin/cast"))


def cast_calldata(sig, *args):
    out = subprocess.run([CAST, "calldata", sig, *[str(a) for a in args]],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def main():
    tpl = open(f"{HERE}/template.html").read()
    ledger = open(f"{HERE}/ledger.json").read()
    assert "/*__LEDGER_JSON__*/null" in tpl
    html = tpl.replace("/*__LEDGER_JSON__*/null", ledger)
    with open(f"{HERE}/index.html", "w") as fh:
        fh.write(html)
    print(f"wrote {HERE}/index.html ({len(html)} bytes)")

    # extract script and syntax-check + run encoder checks in node
    m = re.search(r"<script>(.*)</script>", html, re.S)
    script = m.group(1)
    # cut everything from the JSON-RPC section on (DOM/fetch code) — keep encoders
    cut = script.index("// ---------- JSON-RPC ----------")
    enc = script[:cut]
    # the LEDGER line is a huge JSON literal; keep it (valid JS)
    checks = enc + """
// ---- encoder checks (node) ----
function sat16(v){v=Math.floor(Number(v)||0);if(v<0)v=0;return v>65535?65535:v;}
console.log("eval1=" + buildEval(1, evalInputHex(8000, 7000)));
console.log("checkGates=" + buildCheckGates(8000, 3700, 5000, 7000, 2500, 1000));
console.log("getCall0=" + buildGetCall(0));
console.log("stats=0x" + SEL.cgStats);
console.log("circuitInfo1=" + buildCircuitInfo(1));
console.log("fireInput(1,1,1)=" + fireInputHex(true,true,true));
console.log("fireInput(1,0,1)=" + fireInputHex(true,false,true));
"""
    with open("/tmp/bench_enc_check.js", "w") as fh:
        fh.write(checks)
    r = subprocess.run(["node", "/tmp/bench_enc_check.js"], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout, r.stderr, file=sys.stderr)
        sys.exit(1)
    got = dict(line.split("=", 1) for line in r.stdout.strip().splitlines())

    # cast references: eval input for value=8000 (0x1f40), thr=7000 (0x1b58) -> LE bytes 40 1f 58 1b
    refs = {
        "eval1": cast_calldata("eval(uint256,bytes)", 1, "0x401f581b"),
        "checkGates": cast_calldata(
            "checkGates(uint16,uint16,uint16,uint16,uint16,uint16)", 8000, 3700, 5000, 7000, 2500, 1000),
        "getCall0": cast_calldata("getCall(uint256)", 0),
        "stats": cast_calldata("stats()"),
        "circuitInfo1": cast_calldata("circuitInfo(uint256)", 1),
    }
    ok = True
    for k, ref in refs.items():
        match = got.get(k, "").lower() == ref.lower()
        print(f"  {k}: {'MATCH' if match else 'MISMATCH'}")
        if not match:
            ok = False
            print(f"    js:   {got.get(k)}")
            print(f"    cast: {ref}")
    print("  fireInput(1,1,1) =", got.get("fireInput(1,1,1)"), "(want 07)")
    print("  fireInput(1,0,1) =", got.get("fireInput(1,0,1)"), "(want 05)")
    if got.get("fireInput(1,1,1)") != "07" or got.get("fireInput(1,0,1)") != "05":
        ok = False

    # full-script syntax check
    with open("/tmp/bench_full.js", "w") as fh:
        fh.write(script)
    r = subprocess.run(["node", "--check", "/tmp/bench_full.js"], capture_output=True, text=True)
    print("  node --check full script:", "OK" if r.returncode == 0 else "FAIL\n" + r.stderr)
    if r.returncode != 0:
        ok = False
    if not ok:
        sys.exit(1)
    print("encoder checks vs cast: all byte-identical")


if __name__ == "__main__":
    main()
