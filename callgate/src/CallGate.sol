// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @notice Minimal view of the TapeOut processor's evaluator (TAP-02 / TAP-10).
/// @dev Matches the deployed X Layer processor: `eval` is a free read call.
///      Inputs are bit-packed LSB-first (TAP-02 §5): bit i of the input word
///      is circuit pin i, byte i/8, bit i%8.
interface ITapeOutProcessor {
    function eval(uint256 id, bytes calldata inputs) external view returns (bytes memory outputs);
}

/// @title CallGate — on-chain track record for the two-factor prediction agent
/// @notice Records every fired call only after re-checking, on-chain, that the
///         three TapeOut gate circuits (evidence, gap, liquidity — each a
///         two-input `value >= threshold` comparator) and the fire combiner
///         all pass for the recorded inputs. Outcomes are recorded when the
///         market resolves, so the agent's calibration scoreboard is a
///         tamper-evident public record: anyone can re-run `processor.eval`
///         on the recorded inputs and verify every verdict.
///
/// @dev Recording is owner-only (the agent operator). All reads are public.
///      Inputs wider than 16 bits (e.g. raw liquidity) must be SATURATED to
///      65535 by the caller before recording, never truncated (TAP-02 §5
///      convention, same as ViperX's TapeOutSignal).
contract CallGate {
    // ------------------------------------------------------------------ types

    struct Call {
        bytes32 marketId; // hash of the market identifier (venue + market id)
        bytes32 evidenceHash; // hash of the evidence receipt published off-chain
        uint64 firedAt; // block.timestamp when the call was recorded
        uint64 resolvedAt; // block.timestamp when the outcome was recorded (0 = open)
        uint16 evidenceBps; // evidence-implied probability, basis points
        uint16 gapBps; // mispricing gap (evidence prob - market price), basis points
        uint16 liquidity; // market liquidity/depth, saturated to 16 bits
        uint16 evidenceThr; // thresholds the gates were checked against
        uint16 gapThr;
        uint16 liquidityThr;
        uint8 direction; // DIR_NO (0) or DIR_YES (1)
        bool resolved;
        bool resolvedYes; // market resolved YES (meaningful only once resolved)
    }

    uint8 public constant DIR_NO = 0;
    uint8 public constant DIR_YES = 1;

    // ------------------------------------------------------------------ state

    address public immutable owner;
    ITapeOutProcessor public immutable processor;

    uint256 public evidenceCircuit;
    uint256 public gapCircuit;
    uint256 public liquidityCircuit;
    uint256 public fireCircuit;

    Call[] internal _calls;
    uint256 public resolvedCount;
    uint256 public correctCount;

    // ----------------------------------------------------------------- events

    event CallRecorded(
        uint256 indexed id,
        bytes32 indexed marketId,
        uint8 direction,
        bytes32 evidenceHash,
        uint16 evidenceBps,
        uint16 gapBps,
        uint16 liquidity,
        uint64 firedAt
    );
    event OutcomeRecorded(uint256 indexed id, bool resolvedYes, bool correct);
    event CircuitsUpdated(uint256 evidenceCircuit, uint256 gapCircuit, uint256 liquidityCircuit, uint256 fireCircuit);

    // ----------------------------------------------------------------- errors

    error NotOwner();
    error BadDirection();
    error GateNotPassed();
    error NoSuchCall();
    error AlreadyResolved();
    error NotResolved();

    // ------------------------------------------------------------ constructor

    constructor(
        address processor_,
        uint256 evidenceCircuit_,
        uint256 gapCircuit_,
        uint256 liquidityCircuit_,
        uint256 fireCircuit_
    ) {
        owner = msg.sender;
        processor = ITapeOutProcessor(processor_);
        evidenceCircuit = evidenceCircuit_;
        gapCircuit = gapCircuit_;
        liquidityCircuit = liquidityCircuit_;
        fireCircuit = fireCircuit_;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    // ------------------------------------------------------------- gate logic

    /// @notice Pack a comparator input word: pins 0..15 = value (LSB first),
    ///         pins 16..31 = threshold (LSB first), 4 bytes little-endian.
    function _packGe(uint16 value, uint16 threshold) internal pure returns (bytes memory b) {
        b = new bytes(4);
        b[0] = bytes1(uint8(value));
        b[1] = bytes1(uint8(value >> 8));
        b[2] = bytes1(uint8(threshold));
        b[3] = bytes1(uint8(threshold >> 8));
    }

    /// @notice Pack the fire combiner input: bit0 evidence, bit1 gap, bit2 liquidity.
    function _packFire(bool e, bool g, bool l) internal pure returns (bytes memory b) {
        b = new bytes(1);
        b[0] = bytes1(uint8((e ? 1 : 0) | (g ? 2 : 0) | (l ? 4 : 0)));
    }

    function _evalBit(uint256 circuitId, bytes memory inputs) internal view returns (bool) {
        bytes memory out = processor.eval(circuitId, inputs);
        return out.length > 0 && (uint8(out[0]) & 1) == 1;
    }

    /// @notice Run all four gate circuits for a candidate call. Public and
    ///         read-only: the dashboard / demo bench can verify any verdict
    ///         without recording anything.
    function checkGates(
        uint16 evidenceBps,
        uint16 gapBps,
        uint16 liquidity,
        uint16 evidenceThr,
        uint16 gapThr,
        uint16 liquidityThr
    ) public view returns (bool e, bool g, bool l, bool fire) {
        e = _evalBit(evidenceCircuit, _packGe(evidenceBps, evidenceThr));
        g = _evalBit(gapCircuit, _packGe(gapBps, gapThr));
        l = _evalBit(liquidityCircuit, _packGe(liquidity, liquidityThr));
        fire = _evalBit(fireCircuit, _packFire(e, g, l));
    }

    // --------------------------------------------------------------- recording

    /// @notice Record a fired call. Reverts unless every gate circuit passes
    ///         for the supplied inputs — the contract, not the agent's word,
    ///         is what attests the gate verdict.
    function recordCall(
        bytes32 marketId,
        uint8 direction,
        bytes32 evidenceHash,
        uint16 evidenceBps,
        uint16 gapBps,
        uint16 liquidity,
        uint16 evidenceThr,
        uint16 gapThr,
        uint16 liquidityThr
    ) external onlyOwner returns (uint256 id) {
        if (direction > DIR_YES) revert BadDirection();
        (,,, bool fire) = checkGates(evidenceBps, gapBps, liquidity, evidenceThr, gapThr, liquidityThr);
        if (!fire) revert GateNotPassed();

        id = _calls.length;
        _calls.push(
            Call({
                marketId: marketId,
                evidenceHash: evidenceHash,
                firedAt: uint64(block.timestamp),
                resolvedAt: 0,
                evidenceBps: evidenceBps,
                gapBps: gapBps,
                liquidity: liquidity,
                evidenceThr: evidenceThr,
                gapThr: gapThr,
                liquidityThr: liquidityThr,
                direction: direction,
                resolved: false,
                resolvedYes: false
            })
        );
        emit CallRecorded(id, marketId, direction, evidenceHash, evidenceBps, gapBps, liquidity, uint64(block.timestamp));
    }

    /// @notice Record how a market resolved. `resolvedYes` is the market's
    ///         outcome; correctness is derived from the recorded direction.
    function recordOutcome(uint256 id, bool resolvedYes) external onlyOwner {
        if (id >= _calls.length) revert NoSuchCall();
        Call storage c = _calls[id];
        if (c.resolved) revert AlreadyResolved();
        c.resolved = true;
        c.resolvedYes = resolvedYes;
        c.resolvedAt = uint64(block.timestamp);
        resolvedCount += 1;
        bool correct = (c.direction == DIR_YES) == resolvedYes;
        if (correct) correctCount += 1;
        emit OutcomeRecorded(id, resolvedYes, correct);
    }

    /// @notice Point the gate at re-taped circuits (e.g. after a redo).
    ///         Historical calls keep the inputs they were checked with, so
    ///         old verdicts stay re-verifiable against the circuits named
    ///         in the submission; this only affects future recordings.
    function setCircuits(uint256 e, uint256 g, uint256 l, uint256 f) external onlyOwner {
        evidenceCircuit = e;
        gapCircuit = g;
        liquidityCircuit = l;
        fireCircuit = f;
        emit CircuitsUpdated(e, g, l, f);
    }

    // ------------------------------------------------------------------- reads

    function callCount() external view returns (uint256) {
        return _calls.length;
    }

    function getCall(uint256 id) external view returns (Call memory) {
        if (id >= _calls.length) revert NoSuchCall();
        return _calls[id];
    }

    /// @notice Aggregate scoreboard: total fired, resolved so far, correct so far.
    function stats() external view returns (uint256 total, uint256 resolved, uint256 correct) {
        return (_calls.length, resolvedCount, correctCount);
    }

    function wasCorrect(uint256 id) external view returns (bool) {
        if (id >= _calls.length) revert NoSuchCall();
        Call storage c = _calls[id];
        if (!c.resolved) revert NotResolved();
        return (c.direction == DIR_YES) == c.resolvedYes;
    }
}
