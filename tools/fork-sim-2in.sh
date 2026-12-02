#!/usr/bin/env bash
# Local anvil-fork simulation of the UPGRADED TapeOut spike payload (two-input
# evidence_ge). NO real sends: everything runs against a local fork of X Layer.
# Mirrors fork-sim.sh, with mint quantity 112 (gate count of evidence_ge_2in),
# tapeout(netlist, 32, 1), and 32-bit packed eval vectors. A second section
# tapes out the fire combiner and evals it, for completeness.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
RPC=http://127.0.0.1:8545
FACTORY=0x1f09DAeFA827f02CBb40967cc91b259763760761
BEM=0x60e62Efa9405d6873C5deaBD4E6CC91c25363952
EOA=0x00000000000000000000000000000000000A11CE   # fresh fork-local EOA (no code on X Layer)
CIRCUITS=/home/hatch/workspace/xlayer-tapeout/circuits
NETLIST=$(python3 -c "import json; print(json.load(open('$CIRCUITS/evidence_ge_2in.json'))['netlist'])")
FIRE_NETLIST=$(python3 -c "import json; print(json.load(open('$CIRCUITS/fire.json'))['netlist'])")
GATES=$(python3 -c "import json; print(json.load(open('$CIRCUITS/evidence_ge_2in.json'))['gates'])")
FIRE_GATES=$(python3 -c "import json; print(json.load(open('$CIRCUITS/fire.json'))['gates'])")

gasof() { timeout 120 cast receipt "$1" --rpc-url $RPC --json 2>/dev/null | python3 -c "import json,sys; print(int(json.load(sys.stdin)['gasUsed'],16))" 2>/dev/null || echo "?"; }
send() { timeout 180 cast send --unlocked --from $EOA --rpc-url $RPC --json "$@" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['transactionHash'])" 2>/dev/null; }
cast rpc anvil_impersonateAccount $EOA --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $EOA 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null

echo "== fork block: $(cast block-number --rpc-url $RPC)"
echo "== deployFee: $(cast call $FACTORY 'deployFee()(uint256)' --rpc-url $RPC)"

# Fund test EOA with 0.12 BEM by impersonating the BEM token contract (fork-local cheatcode only;
# 0.11 for the spike sequence + 0.01 for the fire section's second mint)
WHALE=$BEM
cast rpc anvil_impersonateAccount $WHALE --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $WHALE 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null
TX=$(timeout 180 cast send --unlocked --from $WHALE --rpc-url $RPC --json $BEM 'transfer(address,uint256)' $EOA 12000000 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['transactionHash'])" 2>/dev/null)
echo "fund BEM tx gas: $(gasof $TX)"
cast rpc anvil_stopImpersonatingAccount $WHALE --rpc-url $RPC >/dev/null
echo "EOA BEM balance: $(cast call $BEM 'balanceOf(address)(uint256)' $EOA --rpc-url $RPC)"

COUNT_BEFORE=$(cast call $FACTORY 'cpuCount()(uint256)' --rpc-url $RPC | awk '{print $1}')
echo "cpuCount before: $COUNT_BEFORE"

# 1. approve factory for deployFee
TX=$(send $BEM 'approve(address,uint256)' $FACTORY 10000000)
echo "approve(factory, 0.10 BEM) gas: $(gasof $TX)"

# 2. createCPU
TX=$(send $FACTORY 'createCPU(string,string,string,uint256,uint256)' "Two-Factor Gate" "TFG" "Prediction-agent fire/no-fire gates as on-chain NAND circuits" 10000 0)
echo "createCPU gas: $(gasof $TX)"
CPU=$(cast call $FACTORY 'cpuAt(uint256)(address)' $COUNT_BEFORE --rpc-url $RPC)
echo "processor: $CPU"
TRANS=$(cast call $CPU 'transistorsContract()(address)' --rpc-url $RPC)
echo "transistors: $TRANS"
echo "protocolFee: $(cast call $TRANS 'protocolFee()(uint256)' --rpc-url $RPC)"
echo "TAPEOUT_FEE: $(cast call $CPU 'TAPEOUT_FEE()(uint256)' --rpc-url $RPC)"

# 3. approve transistors for protocolFee, mint GATES NAND
TX=$(send $BEM 'approve(address,uint256)' $TRANS 1000000)
echo "approve(transistors, 0.01 BEM) gas: $(gasof $TX)"
TX=$(send $TRANS 'mint(uint256,uint256)' 0 $GATES)
echo "mint(0, $GATES) gas: $(gasof $TX)"
echo "NAND balance: $(cast call $TRANS 'balanceOf(address,uint256)(uint256)' $EOA 0 --rpc-url $RPC)"

# 4. tapeout the two-input comparator (32 inputs, 1 output)
TX=$(send $CPU 'tapeout(bytes,uint32,uint32)' $NETLIST 32 1 --value 1300000000000000)
echo "tapeout(evidence_ge_2in) gas: $(gasof $TX)"
echo "nextId: $(cast call $CPU 'nextId()(uint256)' --rpc-url $RPC)"
echo "circuitInfo(1): $(cast call $CPU 'circuitInfo(uint256)(uint32,uint32,uint32,uint32)' 1 --rpc-url $RPC | tr '\n' ' ')"
echo "NAND balance after tapeout: $(cast call $TRANS 'balanceOf(address,uint256)(uint256)' $EOA 0 --rpc-url $RPC)"
echo "EOA BEM balance after: $(cast call $BEM 'balanceOf(address)(uint256)' $EOA --rpc-url $RPC)"

# 5. eval checks (32-bit input: value | threshold<<16, 4 bytes LE)
python3 - <<'PYEOF' > /tmp/eval-vectors.txt
for v, t in [(0,0),(6499,6500),(6500,6500),(6501,6500),(10000,6500),(65535,65535),(0,65535),(65535,0),(32768,32767),(32767,32768)]:
    word = v | (t << 16)
    print(f"{v} {t} 0x{word.to_bytes(4,'little').hex()} {int(v>=t)}")
PYEOF
while read -r V T HEX WANT; do
  OUT=$(cast call $CPU 'eval(uint256,bytes)(bytes)' 1 $HEX --rpc-url $RPC)
  echo "eval(v=$V,t=$T): $OUT (want 0x0$WANT)"
done < /tmp/eval-vectors.txt

# 6. fire combiner: mint 4 more NAND (second mint call, second protocol fee), tapeout, eval all 8
TX=$(send $TRANS 'mint(uint256,uint256)' 0 $FIRE_GATES)
echo "mint(0, $FIRE_GATES) [fire] gas: $(gasof $TX)"
TX=$(send $CPU 'tapeout(bytes,uint32,uint32)' $FIRE_NETLIST 3 1 --value 1300000000000000)
echo "tapeout(fire) gas: $(gasof $TX)"
echo "circuitInfo(2): $(cast call $CPU 'circuitInfo(uint256)(uint32,uint32,uint32,uint32)' 2 --rpc-url $RPC | tr '\n' ' ')"
for X in 0 1 2 3 4 5 6 7; do
  HEX=$(printf '0x%02x' $X)
  OUT=$(cast call $CPU 'eval(uint256,bytes)(bytes)' 2 $HEX --rpc-url $RPC)
  echo "fire eval(in=$X): $OUT (want 0x0$([ $X -eq 7 ] && echo 1 || echo 0))"
done
echo "SIM DONE"
