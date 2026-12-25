// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import {Test} from "forge-std/Test.sol";
import {Deployer} from "../script/Deployer.sol";
import {DQPToken} from "../src/DQPToken.sol";
import {PriceOracle} from "../src/PriceOracle.sol";
import {LiquidityPool} from "../src/LiquidityPool.sol";
import {StrategyVault} from "../src/StrategyVault.sol";
import {DQPTimelock} from "../src/DQPTimelock.sol";
import {DQPGovernor} from "../src/DQPGovernor.sol";
import {TokenVesting} from "../src/TokenVesting.sol";

contract DeployTest is Test {
    Deployer.Deployments public d;
    Deployer.Config internal cfg;
    
    DQPToken public quote;
    address public admin;
    address public community = address(0xB0B);
    address public treasury = address(0xCAFE);
    address public teamBeneficiary = address(0x7EAA);
    address public ecosystemBeneficiary = address(0xEC0);
    
    function setUp() public {
        admin = address(this);
        quote = new DQPToken(address(this), address(this), address(this), address(this));
        
        cfg = Deployer.Config({
            admin: admin,
            communityWallet: community,
            treasuryWallet: treasury,
            teamBeneficiary: teamBeneficiary,
            ecosystemBeneficiary: ecosystemBeneficiary,
            quoteToken: address(quote),
            vestingStart: block.timestamp
        });
        
        d = Deployer.deploy(cfg);
    }
    
    function testDeploymentWiring() public {
        DQPToken token = DQPToken(d.token);
        
        assertEq(token.totalSupply(), token.TOTAL_SUPPLY());
        assertEq(token.balanceOf(community), token.COMMUNITY_ALLOCATION());
        assertEq(token.balanceOf(treasury), token.TREASURY_ALLOCATION());
        
        // Team and ecosystem allocations sit in their vesting contracts
        assertEq(token.balanceOf(d.teamVesting), token.TEAM_ALLOCATION());
        assertEq(token.balanceOf(d.ecosystemVesting), token.ECOSYSTEM_ALLOCATION());
        
        TokenVesting teamVesting = TokenVesting(d.teamVesting);
        assertEq(teamVesting.beneficiary(), teamBeneficiary);
        assertEq(teamVesting.totalAmount(), token.TEAM_ALLOCATION());
        assertEq(teamVesting.cliff() - teamVesting.start(), Deployer.TEAM_CLIFF);
        assertEq(teamVesting.duration(), Deployer.TEAM_DURATION);
        
        TokenVesting ecoVesting = TokenVesting(d.ecosystemVesting);
        assertEq(ecoVesting.beneficiary(), ecosystemBeneficiary);
        assertEq(ecoVesting.totalAmount(), token.ECOSYSTEM_ALLOCATION());
        assertEq(ecoVesting.cliff() - ecoVesting.start(), Deployer.ECOSYSTEM_CLIFF);
        assertEq(ecoVesting.duration(), Deployer.ECOSYSTEM_DURATION);
        
        // Ownership handed to admin
        assertEq(token.owner(), admin);
        assertEq(PriceOracle(d.oracle).owner(), admin);
        assertEq(LiquidityPool(d.liquidityPool).owner(), admin);
        StrategyVault vault = StrategyVault(d.vault);
        assertEq(vault.owner(), admin);
        assertEq(vault.strategy(), admin);
        assertEq(vault.feeRecipient(), admin);
        assertEq(address(vault.asset()), d.token);
        assertEq(address(vault.liquidityPool()), d.liquidityPool);
        
        // Liquidity pool configured with DQP + quote token
        LiquidityPool pool = LiquidityPool(d.liquidityPool);
        assertEq(address(pool.tokenA()), d.token);
        assertEq(address(pool.tokenB()), address(quote));
        
        // Timelock: governor holds proposer/executor, admin holds admin role
        DQPTimelock timelock = DQPTimelock(payable(d.timelock));
        assertEq(timelock.getMinDelay(), Deployer.TIMELOCK_DELAY);
        assertTrue(timelock.hasRole(timelock.PROPOSER_ROLE(), d.governor));
        assertTrue(timelock.hasRole(timelock.EXECUTOR_ROLE(), d.governor));
        assertTrue(timelock.hasRole(timelock.DEFAULT_ADMIN_ROLE(), admin));
        
        // Governor configured
        DQPGovernor governor = DQPGovernor(payable(d.governor));
        assertEq(address(governor.token()), d.token);
        assertEq(address(governor.timelock()), d.timelock);
        assertEq(governor.votingDelay(), Deployer.VOTING_DELAY);
        assertEq(governor.votingPeriod(), Deployer.VOTING_PERIOD);
        assertEq(governor.proposalThreshold(), Deployer.PROPOSAL_THRESHOLD);
    }
    
    function testVestingReleasesAfterCliff() public {
        TokenVesting teamVesting = TokenVesting(d.teamVesting);
        
        vm.warp(block.timestamp + 365 days);
        assertGt(teamVesting.releasable(), 0);
        
        uint256 before = DQPToken(d.token).balanceOf(teamBeneficiary);
        teamVesting.release();
        assertGt(DQPToken(d.token).balanceOf(teamBeneficiary), before);
    }
    
    function deployStack(Deployer.Config calldata c) external returns (Deployer.Deployments memory) {
        return Deployer.deploy(c);
    }
    
    function testDeployRejectsZeroAddresses() public {
        cfg.admin = address(0);
        vm.expectRevert("Admin cannot be zero address");
        this.deployStack(cfg);
        
        cfg.admin = admin;
        cfg.quoteToken = address(0);
        vm.expectRevert("Quote token cannot be zero address");
        this.deployStack(cfg);
    }
}
