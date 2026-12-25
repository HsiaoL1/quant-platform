// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/access/Ownable.sol";

contract LiquidityPool is ERC20, ReentrancyGuard, Ownable {
    using SafeERC20 for IERC20;
    
    IERC20 public immutable tokenA;
    IERC20 public immutable tokenB;
    
    uint256 public reserveA;
    uint256 public reserveB;
    uint256 public lastUpdated;
    
    uint256 public constant FEE_RATE = 3; // 0.3% fee
    uint256 public constant FEE_DENOMINATOR = 1000;
    uint256 private constant MINIMUM_LIQUIDITY = 10**3;
    
    event AddLiquidity(
        address indexed provider,
        uint256 amountA,
        uint256 amountB,
        uint256 liquidity
    );
    
    event RemoveLiquidity(
        address indexed provider,
        uint256 amountA,
        uint256 amountB,
        uint256 liquidity
    );
    
    event Swap(
        address indexed user,
        address indexed tokenIn,
        address indexed tokenOut,
        uint256 amountIn,
        uint256 amountOut
    );
    
    constructor(
        address _tokenA,
        address _tokenB,
        string memory _name,
        string memory _symbol
    ) ERC20(_name, _symbol) Ownable(msg.sender) {
        require(_tokenA != address(0), "Token A cannot be zero address");
        require(_tokenB != address(0), "Token B cannot be zero address");
        require(_tokenA != _tokenB, "Tokens must be different");
        
        tokenA = IERC20(_tokenA);
        tokenB = IERC20(_tokenB);
    }
    
    /// @dev Refresh reserves from the actual token balances of the pool.
    function _syncReserves() internal {
        reserveA = tokenA.balanceOf(address(this));
        reserveB = tokenB.balanceOf(address(this));
        lastUpdated = block.timestamp;
    }
    
    function addLiquidity(
        uint256 amountADesired,
        uint256 amountBDesired,
        uint256 amountAMin,
        uint256 amountBMin,
        address to
    ) external nonReentrant returns (uint256 liquidity) {
        require(amountADesired > 0 && amountBDesired > 0, "Amounts must be positive");
        require(to != address(0), "Recipient cannot be zero address");
        
        _syncReserves();
        
        bool isFirstProvision = reserveA == 0 || reserveB == 0;
        uint256 amountA;
        uint256 amountB;
        
        if (isFirstProvision) {
            require(amountADesired >= amountAMin, "Insufficient A amount");
            require(amountBDesired >= amountBMin, "Insufficient B amount");
            amountA = amountADesired;
            amountB = amountBDesired;
        } else {
            // Calculate optimal amounts
            uint256 amountBOptimal = (amountADesired * reserveB) / reserveA;
            if (amountBOptimal <= amountBDesired) {
                require(amountBOptimal >= amountBMin, "Insufficient B amount");
                require(amountADesired >= amountAMin, "Insufficient A amount");
                amountA = amountADesired;
                amountB = amountBOptimal;
            } else {
                uint256 amountAOptimal = (amountBDesired * reserveA) / reserveB;
                require(amountAOptimal <= amountADesired && amountAOptimal >= amountAMin, "Insufficient A amount");
                require(amountBDesired >= amountBMin, "Insufficient B amount");
                amountA = amountAOptimal;
                amountB = amountBDesired;
            }
        }
        
        // Measure actual amounts received to support fee-on-transfer tokens
        uint256 balanceABefore = tokenA.balanceOf(address(this));
        uint256 balanceBBefore = tokenB.balanceOf(address(this));
        tokenA.safeTransferFrom(msg.sender, address(this), amountA);
        tokenB.safeTransferFrom(msg.sender, address(this), amountB);
        uint256 receivedA = tokenA.balanceOf(address(this)) - balanceABefore;
        uint256 receivedB = tokenB.balanceOf(address(this)) - balanceBBefore;
        
        if (isFirstProvision) {
            liquidity = sqrt(receivedA * receivedB) - MINIMUM_LIQUIDITY;
            // Permanently lock MINIMUM_LIQUIDITY tokens by minting to address(1)
            _mint(address(1), MINIMUM_LIQUIDITY);
        } else {
            uint256 totalLiquidity = totalSupply();
            uint256 liquidityA = (receivedA * totalLiquidity) / reserveA;
            uint256 liquidityB = (receivedB * totalLiquidity) / reserveB;
            liquidity = liquidityA < liquidityB ? liquidityA : liquidityB;
        }
        
        require(liquidity > 0, "Liquidity amount too small");
        
        _mint(to, liquidity);
        _syncReserves();
        
        emit AddLiquidity(msg.sender, receivedA, receivedB, liquidity);
    }
    
    function removeLiquidity(
        uint256 liquidity,
        uint256 amountAMin,
        uint256 amountBMin,
        address to
    ) external nonReentrant returns (uint256 amountA, uint256 amountB) {
        require(liquidity > 0, "Liquidity must be positive");
        require(to != address(0), "Recipient cannot be zero address");
        require(balanceOf(msg.sender) >= liquidity, "Insufficient liquidity balance");
        
        _syncReserves();
        
        uint256 totalLiquidity = totalSupply();
        
        // Calculate token amounts to return
        amountA = (liquidity * reserveA) / totalLiquidity;
        amountB = (liquidity * reserveB) / totalLiquidity;
        
        require(amountA >= amountAMin, "Insufficient A amount");
        require(amountB >= amountBMin, "Insufficient B amount");
        
        // Burn LP tokens
        _burn(msg.sender, liquidity);
        
        // Transfer tokens back
        tokenA.safeTransfer(to, amountA);
        tokenB.safeTransfer(to, amountB);
        
        _syncReserves();
        
        emit RemoveLiquidity(msg.sender, amountA, amountB, liquidity);
    }
    
    function swapAForB(
        uint256 amountIn,
        uint256 amountOutMin,
        address to
    ) external nonReentrant returns (uint256 amountOut) {
        require(amountIn > 0, "Amount in must be positive");
        require(to != address(0), "Recipient cannot be zero address");
        
        _syncReserves();
        
        uint256 balanceABefore = tokenA.balanceOf(address(this));
        tokenA.safeTransferFrom(msg.sender, address(this), amountIn);
        uint256 amountInActual = tokenA.balanceOf(address(this)) - balanceABefore;
        
        amountOut = getAmountOut(amountInActual, reserveA, reserveB);
        require(amountOut >= amountOutMin, "Insufficient output amount");
        
        // Transfer token out
        tokenB.safeTransfer(to, amountOut);
        
        _syncReserves();
        
        emit Swap(msg.sender, address(tokenA), address(tokenB), amountInActual, amountOut);
    }
    
    function swapBForA(
        uint256 amountIn,
        uint256 amountOutMin,
        address to
    ) external nonReentrant returns (uint256 amountOut) {
        require(amountIn > 0, "Amount in must be positive");
        require(to != address(0), "Recipient cannot be zero address");
        
        _syncReserves();
        
        uint256 balanceBBefore = tokenB.balanceOf(address(this));
        tokenB.safeTransferFrom(msg.sender, address(this), amountIn);
        uint256 amountInActual = tokenB.balanceOf(address(this)) - balanceBBefore;
        
        amountOut = getAmountOut(amountInActual, reserveB, reserveA);
        require(amountOut >= amountOutMin, "Insufficient output amount");
        
        // Transfer token out
        tokenA.safeTransfer(to, amountOut);
        
        _syncReserves();
        
        emit Swap(msg.sender, address(tokenB), address(tokenA), amountInActual, amountOut);
    }
    
    function getAmountOut(
        uint256 amountIn,
        uint256 reserveIn,
        uint256 reserveOut
    ) public pure returns (uint256 amountOut) {
        require(amountIn > 0, "Amount in must be positive");
        require(reserveIn > 0 && reserveOut > 0, "Insufficient liquidity");
        
        // Apply 0.3% fee
        uint256 amountInWithFee = amountIn * (FEE_DENOMINATOR - FEE_RATE);
        uint256 numerator = amountInWithFee * reserveOut;
        uint256 denominator = (reserveIn * FEE_DENOMINATOR) + amountInWithFee;
        
        amountOut = numerator / denominator;
    }
    
    function getAmountIn(
        uint256 amountOut,
        uint256 reserveIn,
        uint256 reserveOut
    ) public pure returns (uint256 amountIn) {
        require(amountOut > 0, "Amount out must be positive");
        require(reserveIn > 0 && reserveOut > 0, "Insufficient liquidity");
        require(amountOut < reserveOut, "Amount out exceeds reserve");
        
        uint256 numerator = reserveIn * amountOut * FEE_DENOMINATOR;
        uint256 denominator = (reserveOut - amountOut) * (FEE_DENOMINATOR - FEE_RATE);
        
        amountIn = (numerator / denominator) + 1;
    }
    
    function getReserves() external view returns (uint256, uint256, uint256) {
        return (tokenA.balanceOf(address(this)), tokenB.balanceOf(address(this)), lastUpdated);
    }
    
    function sqrt(uint256 x) private pure returns (uint256) {
        if (x == 0) return 0;
        uint256 z = (x + 1) / 2;
        uint256 y = x;
        while (z < y) {
            y = z;
            z = (x / z + z) / 2;
        }
        return y;
    }
}
