#!/usr/bin/env bash
# Fire-combiner-only fork check: create processor, mint 4 NAND, tape out fire
# (3 inputs, 1 output), eval all 8 input combinations. NO real sends.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
RPC=http://127.0.0.1:8545
FACTORY=0x1f09DAeFA827f02CBb40967cc91b259763760761
BEM=0x60e62Efa9405d6873C5deaBD4E6CC91c25363952
EOA=0x00000000000000000000000000000000000A11CE
CIRCUITS=/home/hatch/workspace/xlayer-tapeout/circuits
FIRE_NETLIST=$(python3 -c "import json; print(json.load(open('$CIRCUITS/fire.json'))['netlist'])")

gasof() { timeout 120 cast receipt "$1" --rpc-url $RPC --json 2>/dev/null | python3 -c "import json,sys; print(int(json.load(sys.stdin)['gasUsed'],16))" 2>/dev/null || echo "?"; }
send() { timeout 180 cast send --unlocked --from $EOA --rpc-url $RPC --json "$@" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['transactionHash'])" 2>/dev/null; }
cast rpc anvil_impersonateAccount $EOA --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $EOA 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null

echo "== fork block: $(cast block-number --rpc-url $RPC)"
WHALE=$BEM
cast rpc anvil_impersonateAccount $WHALE --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $WHALE 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null
TX=$(timeout 180 cast send --unlocked --from $WHALE --rpc-url $RPC --json $BEM 'transfer(address,uint256)' $EOA 11000000 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['transactionHash'])" 2>/dev/null)
echo "fund BEM tx gas: $(gasof $TX)"
cast rpc anvil_stopImpersonatingAccount $WHALE --rpc-url $RPC >/dev/null

COUNT_BEFORE=$(cast call $FACTORY 'cpuCount()(uint256)' --rpc-url $RPC | awk '{print $1}')
TX=$(send $BEM 'approve(address,uint256)' $FACTORY 10000000)
echo "approve(factory) gas: $(gasof $TX)"
TX=$(send $FACTORY 'createCPU(string,string,string,uint256,uint256)' "Two-Factor Gate" "TFG" "fire fork check" 10000 0)
echo "createCPU gas: $(gasof $TX)"
CPU=$(cast call $FACTORY 'cpuAt(uint256)(address)' $COUNT_BEFORE --rpc-url $RPC)
TRANS=$(cast call $CPU 'transistorsContract()(address)' --rpc-url $RPC)
TX=$(send $BEM 'approve(address,uint256)' $TRANS 1000000)
echo "approve(transistors) gas: $(gasof $TX)"
TX=$(send $TRANS 'mint(uint256,uint256)' 0 4)
echo "mint(0, 4) gas: $(gasof $TX)"
TX=$(send $CPU 'tapeout(bytes,uint32,uint32)' $FIRE_NETLIST 3 1 --value 1300000000000000)
echo "tapeout(fire) gas: $(gasof $TX)"
echo "circuitInfo(1): $(cast call $CPU 'circuitInfo(uint256)(uint32,uint32,uint32,uint32)' 1 --rpc-url $RPC | tr '\n' ' ')"
for X in 0 1 2 3 4 5 6 7; do
  HEX=$(printf '0x%02x' $X)
  OUT=$(cast call $CPU 'eval(uint256,bytes)(bytes)' 1 $HEX --rpc-url $RPC)
  echo "fire eval(in=$X): $OUT (want 0x0$([ $X -eq 7 ] && echo 1 || echo 0))"
done
echo "FIRE SIM DONE"
