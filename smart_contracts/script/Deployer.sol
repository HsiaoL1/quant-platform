// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import "../src/DQPToken.sol";
import "../src/PriceOracle.sol";
import "../src/LiquidityPool.sol";
import "../src/StrategyVault.sol";
import "../src/DQPTimelock.sol";
import "../src/DQPGovernor.sol";
import "../src/TokenVesting.sol";

/// @title Deployer
/// @notice Internal deployment helper shared by `script/Deploy.s.sol` and the
///         test suite. Being a library with an internal function, its code is
///         inlined into the caller and never deployed on-chain as a separate
///         (oversized) contract.
library Deployer {
    struct Config {
        /// @dev Must be the deploying account (msg.sender of the deployment calls).
        address admin;
        address communityWallet;
        address treasuryWallet;
        address teamBeneficiary;
        address ecosystemBeneficiary;
        address quoteToken;
        uint256 vestingStart;
    }
    
    struct Deployments {
        address token;
        address teamVesting;
        address ecosystemVesting;
        address oracle;
        address liquidityPool;
        address vault;
        address timelock;
        address governor;
    }
    
    uint256 internal constant QUORUM_PERCENTAGE = 4;
    uint48 internal constant VOTING_DELAY = 1 days;
    uint32 internal constant VOTING_PERIOD = 5 days;
    uint256 internal constant PROPOSAL_THRESHOLD = 1000 * 10**18;
    uint256 internal constant TIMELOCK_DELAY = 2 days;
    
    uint256 internal constant TEAM_CLIFF = 365 days;
    uint256 internal constant TEAM_DURATION = 3 * 365 days;
    uint256 internal constant ECOSYSTEM_CLIFF = 180 days;
    uint256 internal constant ECOSYSTEM_DURATION = 2 * 365 days;
    
    function deploy(Config memory cfg) internal returns (Deployments memory d) {
        require(cfg.admin != address(0), "Admin cannot be zero address");
        require(cfg.communityWallet != address(0), "Community wallet cannot be zero address");
        require(cfg.treasuryWallet != address(0), "Treasury wallet cannot be zero address");
        require(cfg.teamBeneficiary != address(0), "Team beneficiary cannot be zero address");
        require(cfg.ecosystemBeneficiary != address(0), "Ecosystem beneficiary cannot be zero address");
        require(cfg.quoteToken != address(0), "Quote token cannot be zero address");
        
        // Team and ecosystem allocations are minted to the admin temporarily so
        // they can be moved into the vesting contracts below.
        DQPToken token = new DQPToken(
            cfg.admin,
            cfg.communityWallet,
            cfg.admin,
            cfg.treasuryWallet
        );
        d.token = address(token);
        
        _setupVesting(token, cfg, d);
        _deployProtocol(token, cfg.quoteToken, d);
        _setupGovernance(token, cfg.admin, d);
    }
    
    function _setupVesting(
        DQPToken token,
        Config memory cfg,
        Deployments memory d
    ) internal {
        TokenVesting teamVesting = new TokenVesting(
            address(token),
            cfg.teamBeneficiary,
            cfg.vestingStart,
            cfg.vestingStart + TEAM_CLIFF,
            TEAM_DURATION,
            token.TEAM_ALLOCATION()
        );
        
        TokenVesting ecosystemVesting = new TokenVesting(
            address(token),
            cfg.ecosystemBeneficiary,
            cfg.vestingStart,
            cfg.vestingStart + ECOSYSTEM_CLIFF,
            ECOSYSTEM_DURATION,
            token.ECOSYSTEM_ALLOCATION()
        );
        
        token.transfer(address(teamVesting), token.TEAM_ALLOCATION());
        token.transfer(address(ecosystemVesting), token.ECOSYSTEM_ALLOCATION());
        
        d.teamVesting = address(teamVesting);
        d.ecosystemVesting = address(ecosystemVesting);
    }
    
    function _deployProtocol(
        DQPToken token,
        address quoteToken,
        Deployments memory d
    ) internal {
        d.oracle = address(new PriceOracle());
        d.liquidityPool = address(new LiquidityPool(
            address(token),
            quoteToken,
            "DQP-QUOTE LP",
            "DQP-LP"
        ));
        d.vault = address(new StrategyVault(
            address(token),
            d.liquidityPool,
            "DQP Strategy Vault",
            "vDQP"
        ));
    }
    
    function _setupGovernance(
        DQPToken token,
        address admin,
        Deployments memory d
    ) internal {
        address[] memory proposers = new address[](0);
        address[] memory executors = new address[](0);
        DQPTimelock timelock = new DQPTimelock(
            TIMELOCK_DELAY,
            proposers,
            executors,
            admin
        );
        
        DQPGovernor governor = new DQPGovernor(
            token,
            timelock,
            QUORUM_PERCENTAGE,
            VOTING_DELAY,
            VOTING_PERIOD,
            PROPOSAL_THRESHOLD
        );
        
        timelock.grantRole(timelock.PROPOSER_ROLE(), address(governor));
        timelock.grantRole(timelock.EXECUTOR_ROLE(), address(governor));
        
        d.timelock = address(timelock);
        d.governor = address(governor);
    }
}
