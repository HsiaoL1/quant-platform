// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

/// @title TokenVesting
/// @notice Non-revocable linear vesting with a cliff for a single beneficiary.
///         Tokens must be funded into this contract before the first release.
contract TokenVesting is ReentrancyGuard {
    using SafeERC20 for IERC20;
    
    IERC20 public immutable token;
    address public immutable beneficiary;
    
    /// @notice Unix timestamp when the linear schedule starts.
    uint256 public immutable start;
    /// @notice Unix timestamp before which nothing is releasable.
    uint256 public immutable cliff;
    /// @notice Total length of the linear schedule, in seconds from `start`.
    uint256 public immutable duration;
    /// @notice Total amount of tokens subject to this schedule.
    uint256 public immutable totalAmount;
    
    uint256 public released;
    
    event Released(uint256 amount);
    
    constructor(
        address _token,
        address _beneficiary,
        uint256 _start,
        uint256 _cliff,
        uint256 _duration,
        uint256 _totalAmount
    ) {
        require(_token != address(0), "Token cannot be zero address");
        require(_beneficiary != address(0), "Beneficiary cannot be zero address");
        require(_duration > 0, "Duration must be positive");
        require(_cliff >= _start, "Cliff before start");
        require(_cliff <= _start + _duration, "Cliff after end");
        require(_totalAmount > 0, "Amount must be positive");
        
        token = IERC20(_token);
        beneficiary = _beneficiary;
        start = _start;
        cliff = _cliff;
        duration = _duration;
        totalAmount = _totalAmount;
    }
    
    /// @notice Amount vested at a given timestamp.
    function vestedAmount(uint256 timestamp) public view returns (uint256) {
        if (timestamp < cliff) {
            return 0;
        }
        if (timestamp >= start + duration) {
            return totalAmount;
        }
        return (totalAmount * (timestamp - start)) / duration;
    }
    
    /// @notice Amount currently releasable to the beneficiary.
    function releasable() public view returns (uint256) {
        return vestedAmount(block.timestamp) - released;
    }
    
    /// @notice Transfer all vested-but-unreleased tokens to the beneficiary.
    function release() external nonReentrant returns (uint256 amount) {
        amount = releasable();
        require(amount > 0, "Nothing to release");
        
        released += amount;
        token.safeTransfer(beneficiary, amount);
        
        emit Released(amount);
    }
}
