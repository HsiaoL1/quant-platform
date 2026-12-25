// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import {Test} from "forge-std/Test.sol";
import {DQPToken} from "../src/DQPToken.sol";
import {TokenVesting} from "../src/TokenVesting.sol";

contract TokenVestingTest is Test {
    DQPToken public token;
    TokenVesting public vesting;
    
    address public beneficiary = address(0xBEEF);
    uint256 public constant TOTAL = 1000 * 10**18;
    uint256 public constant DURATION = 400 days;
    uint256 public constant CLIFF_DELAY = 100 days;
    
    uint256 public start;
    uint256 public cliff;
    
    function setUp() public {
        token = new DQPToken(address(this), address(this), address(this), address(this));
        start = block.timestamp;
        cliff = start + CLIFF_DELAY;
        
        vesting = new TokenVesting(
            address(token),
            beneficiary,
            start,
            cliff,
            DURATION,
            TOTAL
        );
        
        token.transfer(address(vesting), TOTAL);
    }
    
    function testConstructorValidation() public {
        vm.expectRevert("Token cannot be zero address");
        new TokenVesting(address(0), beneficiary, start, cliff, DURATION, TOTAL);
        
        vm.expectRevert("Beneficiary cannot be zero address");
        new TokenVesting(address(token), address(0), start, cliff, DURATION, TOTAL);
        
        vm.expectRevert("Duration must be positive");
        new TokenVesting(address(token), beneficiary, start, start, 0, TOTAL);
        
        vm.expectRevert("Cliff before start");
        new TokenVesting(address(token), beneficiary, start, start - 1, DURATION, TOTAL);
        
        vm.expectRevert("Cliff after end");
        new TokenVesting(address(token), beneficiary, start, start + DURATION + 1, DURATION, TOTAL);
        
        vm.expectRevert("Amount must be positive");
        new TokenVesting(address(token), beneficiary, start, cliff, DURATION, 0);
    }
    
    function testNothingVestedBeforeStartOrCliff() public {
        assertEq(vesting.vestedAmount(start), 0);
        assertEq(vesting.vestedAmount(cliff - 1), 0);
        
        vm.warp(cliff - 1);
        assertEq(vesting.releasable(), 0);
        vm.expectRevert("Nothing to release");
        vesting.release();
    }
    
    function testLinearReleaseSchedule() public {
        // At cliff: 100 / 400 = 25% vested
        vm.warp(cliff);
        uint256 atCliff = vesting.releasable();
        assertEq(atCliff, (TOTAL * CLIFF_DELAY) / DURATION);
        
        vesting.release();
        assertEq(token.balanceOf(beneficiary), atCliff);
        assertEq(vesting.released(), atCliff);
        
        // Immediately after: nothing new to release
        vm.expectRevert("Nothing to release");
        vesting.release();
        
        // Halfway through the schedule: 50% cumulative
        vm.warp(start + DURATION / 2);
        uint256 half = (TOTAL * (DURATION / 2)) / DURATION;
        vesting.release();
        assertEq(token.balanceOf(beneficiary), half);
        assertEq(vesting.released(), half);
        
        // At the end: fully vested and fully released after claiming
        vm.warp(start + DURATION);
        assertEq(vesting.vestedAmount(block.timestamp), TOTAL);
        vesting.release();
        assertEq(token.balanceOf(beneficiary), TOTAL);
        assertEq(token.balanceOf(address(vesting)), 0);
        assertEq(vesting.releasable(), 0);
        
        vm.expectRevert("Nothing to release");
        vesting.release();
    }
    
    function testReleaseRevertsWithoutFunding() public {
        TokenVesting unfunded = new TokenVesting(
            address(token),
            beneficiary,
            start,
            cliff,
            DURATION,
            TOTAL
        );
        
        vm.warp(cliff);
        vm.expectRevert();
        unfunded.release();
    }
}
