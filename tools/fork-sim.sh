#!/usr/bin/env bash
# Local anvil-fork simulation of the TapeOut spike payload. NO real sends:
# everything runs against a local fork of X Layer mainnet.
set -euo pipefail
export PATH="$HOME/.foundry/bin:$PATH"
RPC=http://127.0.0.1:8545
FACTORY=0x1f09DAeFA827f02CBb40967cc91b259763760761
BEM=0x60e62Efa9405d6873C5deaBD4E6CC91c25363952
EOA=0x00000000000000000000000000000000000A11CE   # fresh fork-local EOA (no code on X Layer; anvil dev acct 0 has a 7702 delegation there)
NETLIST=$(python3 -c "import json; print(json.load(open('/home/hatch/workspace/xlayer-tapeout/circuits/evidence_ge.json'))['netlist'])")

gasof() { timeout 60 cast receipt "$1" --rpc-url $RPC | grep gasUsed | awk '{print $2}'; }
send() { timeout 120 cast send --unlocked --from $EOA --rpc-url $RPC "$@" | grep -oE '0x[0-9a-fA-F]{64}' | head -1; }
call() { timeout 60 cast call "$@" --rpc-url $RPC; }
cast rpc anvil_impersonateAccount $EOA --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $EOA 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null

echo "== fork block: $(cast block-number --rpc-url $RPC)"
echo "== factory BEM balance: $(cast call $BEM 'balanceOf(address)(uint256)' $FACTORY --rpc-url $RPC)"
echo "== deployFee: $(cast call $FACTORY 'deployFee()(uint256)' --rpc-url $RPC)"

# Fund test EOA with 0.11 BEM by impersonating the BEM token contract (holds 1.275 BEM; fork-local cheatcode only)
WHALE=$BEM
cast rpc anvil_impersonateAccount $WHALE --rpc-url $RPC >/dev/null
cast rpc anvil_setBalance $WHALE 0xDE0B6B3A7640000 --rpc-url $RPC >/dev/null
TX=$(timeout 120 cast send --unlocked --from $WHALE --rpc-url $RPC $BEM 'transfer(address,uint256)' $EOA 11000000 | grep -oE '0x[0-9a-fA-F]{64}' | head -1)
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
echo "mintPrice: $(cast call $TRANS 'mintPrice()(uint256)' --rpc-url $RPC)"
echo "protocolFee: $(cast call $TRANS 'protocolFee()(uint256)' --rpc-url $RPC)"
echo "supplyCap: $(cast call $TRANS 'supplyCap()(uint256)' --rpc-url $RPC)"
echo "NAND id: $(cast call $TRANS 'NAND()(uint256)' --rpc-url $RPC)"
echo "TAPEOUT_FEE: $(cast call $CPU 'TAPEOUT_FEE()(uint256)' --rpc-url $RPC)"

# 3. approve transistors for protocolFee, mint 33 NAND
TX=$(send $BEM 'approve(address,uint256)' $TRANS 1000000)
echo "approve(transistors, 0.01 BEM) gas: $(gasof $TX)"
TX=$(send $TRANS 'mint(uint256,uint256)' 0 33)
echo "mint(0, 33) gas: $(gasof $TX)"
echo "NAND balance: $(cast call $TRANS 'balanceOf(address,uint256)(uint256)' $EOA 0 --rpc-url $RPC)"

# 4. tapeout
TX=$(send $CPU 'tapeout(bytes,uint32,uint32)' $NETLIST 16 1 --value 1300000000000000)
echo "tapeout gas: $(gasof $TX)"
echo "nextId: $(cast call $CPU 'nextId()(uint256)' --rpc-url $RPC)"
echo "circuitInfo(1): $(cast call $CPU 'circuitInfo(uint256)(uint32,uint32,uint32,uint32)' 1 --rpc-url $RPC | tr '\n' ' ')"
echo "ownerOf(1): $(cast call $CPU 'ownerOf(uint256)(address)' 1 --rpc-url $RPC)"
echo "NAND balance after tapeout: $(cast call $TRANS 'balanceOf(address,uint256)(uint256)' $EOA 0 --rpc-url $RPC)"
echo "EOA BEM balance after: $(cast call $BEM 'balanceOf(address)(uint256)' $EOA --rpc-url $RPC)"

# 5. eval checks (16-bit LE bit-packed inputs)
for pair in "0 0x0000" "6499 0x6319" "6500 0x6419" "6501 0x6519" "10000 0x1027" "65535 0xffff"; do
  set -- $pair
  echo "eval($1): $(cast call $CPU 'eval(uint256,bytes)(bytes)' 1 $2 --rpc-url $RPC)"
done
echo "SIM DONE"
