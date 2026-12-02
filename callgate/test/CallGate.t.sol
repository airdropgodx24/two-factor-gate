// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {Test} from "forge-std/Test.sol";
import {CallGate} from "../src/CallGate.sol";

/// @notice Stand-in for the TapeOut processor: circuit 1..3 are two-input
///         `value >= threshold` comparators, circuit 4 is the 3-input AND.
contract MockProcessor {
    function eval(uint256 id, bytes calldata inputs) external pure returns (bytes memory out) {
        out = new bytes(1);
        if (id == 4) {
            out[0] = bytes1(uint8((uint8(inputs[0]) & 7) == 7 ? 1 : 0));
        } else {
            uint16 v = uint16(uint8(inputs[0])) | (uint16(uint8(inputs[1])) << 8);
            uint16 t = uint16(uint8(inputs[2])) | (uint16(uint8(inputs[3])) << 8);
            out[0] = bytes1(uint8(v >= t ? 1 : 0));
        }
    }
}

contract CallGateTest is Test {
    CallGate internal gate;
    address internal stranger = address(0xB0B);

    bytes32 internal constant MARKET = keccak256("delphi:market:example");
    bytes32 internal constant EVIDENCE = keccak256("evidence receipt v1");

    function setUp() public {
        gate = new CallGate(address(new MockProcessor()), 1, 2, 3, 4);
    }

    function _recordPassing() internal returns (uint256) {
        // evidence 7000 >= 6500, gap 2000 >= 1500, liquidity 5000 >= 1000
        return gate.recordCall(MARKET, 1, EVIDENCE, 7000, 2000, 5000, 6500, 1500, 1000);
    }

    function testCheckGates() public view {
        (bool e, bool g, bool l, bool f) = gate.checkGates(7000, 2000, 5000, 6500, 1500, 1000);
        assertTrue(e && g && l && f);
        (e, g, l, f) = gate.checkGates(6499, 2000, 5000, 6500, 1500, 1000);
        assertTrue(!e && g && l && !f);
        // boundary: value == threshold passes
        (e, g, l, f) = gate.checkGates(6500, 1500, 1000, 6500, 1500, 1000);
        assertTrue(e && g && l && f);
    }

    function testRecordCallPassesAndStores() public {
        uint256 id = _recordPassing();
        assertEq(id, 0);
        assertEq(gate.callCount(), 1);
        CallGate.Call memory c = gate.getCall(0);
        assertEq(c.marketId, MARKET);
        assertEq(c.evidenceHash, EVIDENCE);
        assertEq(c.direction, 1);
        assertEq(c.evidenceBps, 7000);
        assertEq(c.gapBps, 2000);
        assertEq(c.liquidity, 5000);
        assertEq(c.evidenceThr, 6500);
        assertEq(c.gapThr, 1500);
        assertEq(c.liquidityThr, 1000);
        assertTrue(!c.resolved);
        (uint256 total, uint256 resolved, uint256 correct) = gate.stats();
        assertEq(total, 1);
        assertEq(resolved, 0);
        assertEq(correct, 0);
    }

    function testRecordCallRevertsWhenGateFails() public {
        vm.expectRevert(CallGate.GateNotPassed.selector);
        gate.recordCall(MARKET, 1, EVIDENCE, 6499, 2000, 5000, 6500, 1500, 1000);
        vm.expectRevert(CallGate.GateNotPassed.selector);
        gate.recordCall(MARKET, 1, EVIDENCE, 7000, 1499, 5000, 6500, 1500, 1000);
        vm.expectRevert(CallGate.GateNotPassed.selector);
        gate.recordCall(MARKET, 1, EVIDENCE, 7000, 2000, 999, 6500, 1500, 1000);
        assertEq(gate.callCount(), 0);
    }

    function testRecordOutcomeAndStats() public {
        uint256 id = _recordPassing(); // direction YES
        gate.recordOutcome(id, true); // resolved YES -> correct
        assertTrue(gate.wasCorrect(id));
        (uint256 total, uint256 resolved, uint256 correct) = gate.stats();
        assertEq(total, 1);
        assertEq(resolved, 1);
        assertEq(correct, 1);

        uint256 id2 = gate.recordCall(MARKET, 0, EVIDENCE, 7000, 2000, 5000, 6500, 1500, 1000); // NO
        gate.recordOutcome(id2, true); // resolved YES -> wrong
        assertTrue(!gate.wasCorrect(id2));
        (, resolved, correct) = gate.stats();
        assertEq(resolved, 2);
        assertEq(correct, 1);
    }

    function testOutcomeTwiceReverts() public {
        uint256 id = _recordPassing();
        gate.recordOutcome(id, false);
        vm.expectRevert(CallGate.AlreadyResolved.selector);
        gate.recordOutcome(id, true);
    }

    function testWasCorrectRevertsWhenOpen() public {
        uint256 id = _recordPassing();
        vm.expectRevert(CallGate.NotResolved.selector);
        gate.wasCorrect(id);
    }

    function testOnlyOwnerRecords() public {
        vm.startPrank(stranger);
        vm.expectRevert(CallGate.NotOwner.selector);
        gate.recordCall(MARKET, 1, EVIDENCE, 7000, 2000, 5000, 6500, 1500, 1000);
        vm.expectRevert(CallGate.NotOwner.selector);
        gate.recordOutcome(0, true);
        vm.expectRevert(CallGate.NotOwner.selector);
        gate.setCircuits(5, 6, 7, 8);
        vm.stopPrank();
    }

    function testBadDirectionReverts() public {
        vm.expectRevert(CallGate.BadDirection.selector);
        gate.recordCall(MARKET, 2, EVIDENCE, 7000, 2000, 5000, 6500, 1500, 1000);
    }

    function testNoSuchCallReverts() public {
        vm.expectRevert(CallGate.NoSuchCall.selector);
        gate.getCall(0);
        vm.expectRevert(CallGate.NoSuchCall.selector);
        gate.recordOutcome(0, true);
    }
}
