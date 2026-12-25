// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import {Script, console2} from "forge-std/Script.sol";
import {Deployer} from "./Deployer.sol";

/// @notice Usage:
///   PRIVATE_KEY=0x... QUOTE_TOKEN=0x... \
///   [COMMUNITY_WALLET=0x...] [TREASURY_WALLET=0x...] \
///   [TEAM_BENEFICIARY=0x...] [ECOSYSTEM_BENEFICIARY=0x...] \
///   forge script script/Deploy.s.sol --rpc-url $RPC_URL --broadcast
contract Deploy is Script {
    function run() external returns (Deployer.Deployments memory d) {
        uint256 deployerPrivateKey = vm.envUint("PRIVATE_KEY");
        address admin = vm.addr(deployerPrivateKey);
        
        Deployer.Config memory cfg = Deployer.Config({
            admin: admin,
            communityWallet: vm.envOr("COMMUNITY_WALLET", admin),
            treasuryWallet: vm.envOr("TREASURY_WALLET", admin),
            teamBeneficiary: vm.envOr("TEAM_BENEFICIARY", admin),
            ecosystemBeneficiary: vm.envOr("ECOSYSTEM_BENEFICIARY", admin),
            quoteToken: vm.envAddress("QUOTE_TOKEN"),
            vestingStart: block.timestamp
        });
        
        vm.startBroadcast(deployerPrivateKey);
        d = Deployer.deploy(cfg);
        vm.stopBroadcast();
        
        console2.log("DQPToken:        ", d.token);
        console2.log("TeamVesting:     ", d.teamVesting);
        console2.log("EcosystemVesting:", d.ecosystemVesting);
        console2.log("PriceOracle:     ", d.oracle);
        console2.log("LiquidityPool:   ", d.liquidityPool);
        console2.log("StrategyVault:   ", d.vault);
        console2.log("Timelock:        ", d.timelock);
        console2.log("Governor:        ", d.governor);
    }
}
