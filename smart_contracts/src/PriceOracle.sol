// SPDX-License-Identifier: MIT
pragma solidity ^0.8.13;

import "@openzeppelin/contracts/access/Ownable.sol";

interface AggregatorV3Interface {
    function decimals() external view returns (uint8);
    function description() external view returns (string memory);
    function version() external view returns (uint256);
    function getRoundData(uint80 _roundId)
        external
        view
        returns (
            uint80 roundId,
            int256 answer,
            uint256 startedAt,
            uint256 updatedAt,
            uint80 answeredInRound
        );
    function latestRoundData()
        external
        view
        returns (
            uint80 roundId,
            int256 answer,
            uint256 startedAt,
            uint256 updatedAt,
            uint80 answeredInRound
        );
}

contract PriceOracle is Ownable {
    mapping(string => address) public priceFeeds;
    mapping(string => uint8) public feedDecimals;
    /// @notice Optional per-pair staleness threshold; 0 means use the default.
    mapping(string => uint256) public stalenessThreshold;
    
    string[] private _pairs;
    mapping(string => uint256) private _pairIndex; // 1-based index into _pairs
    
    uint256 public constant STALENESS_THRESHOLD = 1 hours;
    uint256 public constant MIN_STALENESS_THRESHOLD = 1 minutes;
    uint256 public constant MAX_STALENESS_THRESHOLD = 7 days;
    uint256 public constant PRICE_PRECISION = 10**18;
    
    event PriceFeedAdded(string indexed pair, address indexed priceFeed);
    event PriceFeedRemoved(string indexed pair);
    event PriceUpdate(string indexed pair, int256 price, uint256 timestamp);
    event StalenessThresholdUpdated(string indexed pair, uint256 threshold);
    
    constructor() Ownable(msg.sender) {}
    
    function addPriceFeed(string memory pair, address priceFeed) external onlyOwner {
        require(priceFeed != address(0), "Price feed cannot be zero address");
        require(bytes(pair).length > 0, "Pair cannot be empty");
        
        AggregatorV3Interface feed = AggregatorV3Interface(priceFeed);
        uint8 decimals = feed.decimals();
        
        bool isNewPair = priceFeeds[pair] == address(0);
        
        priceFeeds[pair] = priceFeed;
        feedDecimals[pair] = decimals;
        
        if (isNewPair) {
            _pairs.push(pair);
            _pairIndex[pair] = _pairs.length;
        }
        
        emit PriceFeedAdded(pair, priceFeed);
    }
    
    function removePriceFeed(string memory pair) external onlyOwner {
        require(priceFeeds[pair] != address(0), "Price feed does not exist");
        
        delete priceFeeds[pair];
        delete feedDecimals[pair];
        delete stalenessThreshold[pair];
        
        uint256 index = _pairIndex[pair];
        if (index != 0) {
            uint256 lastIndex = _pairs.length;
            if (index != lastIndex) {
                string memory lastPair = _pairs[lastIndex - 1];
                _pairs[index - 1] = lastPair;
                _pairIndex[lastPair] = index;
            }
            _pairs.pop();
            delete _pairIndex[pair];
        }
        
        emit PriceFeedRemoved(pair);
    }
    
    /// @notice Override the staleness threshold for a pair. Pass 0 to reset to default.
    function setStalenessThreshold(string calldata pair, uint256 threshold) external onlyOwner {
        require(priceFeeds[pair] != address(0), "Price feed not found");
        if (threshold != 0) {
            require(threshold >= MIN_STALENESS_THRESHOLD, "Threshold too short");
            require(threshold <= MAX_STALENESS_THRESHOLD, "Threshold too long");
        }
        
        stalenessThreshold[pair] = threshold;
        
        emit StalenessThresholdUpdated(pair, threshold == 0 ? STALENESS_THRESHOLD : threshold);
    }
    
    function _getLatestPrice(string memory pair) internal view returns (int256, uint256) {
        address priceFeed = priceFeeds[pair];
        require(priceFeed != address(0), "Price feed not found");
        
        AggregatorV3Interface feed = AggregatorV3Interface(priceFeed);
        
        (
            uint80 roundId,
            int256 price,
            uint256 startedAt,
            uint256 updatedAt,
            uint80 answeredInRound
        ) = feed.latestRoundData();
        
        require(price > 0, "Invalid price from oracle");
        require(updatedAt > 0 && startedAt > 0, "Round not complete");
        require(answeredInRound >= roundId, "Stale round");
        
        uint256 threshold = stalenessThreshold[pair];
        if (threshold == 0) {
            threshold = STALENESS_THRESHOLD;
        }
        require(block.timestamp - updatedAt <= threshold, "Price data is stale");
        
        return (price, updatedAt);
    }
    
    function getLatestPrice(string memory pair) external view returns (int256, uint256) {
        return _getLatestPrice(pair);
    }
    
    function getLatestPriceWithDecimals(string memory pair) external view returns (int256, uint8, uint256) {
        (int256 price, uint256 updatedAt) = _getLatestPrice(pair);
        uint8 decimals = feedDecimals[pair];
        
        return (price, decimals, updatedAt);
    }
    
    function getNormalizedPrice(string memory pair) external view returns (uint256) {
        (int256 price, uint256 updatedAt) = _getLatestPrice(pair);
        uint8 decimals = feedDecimals[pair];
        
        require(price > 0, "Price must be positive");
        
        uint256 normalizedPrice;
        if (decimals < 18) {
            normalizedPrice = uint256(price) * (10 ** (18 - decimals));
        } else if (decimals > 18) {
            normalizedPrice = uint256(price) / (10 ** (decimals - 18));
        } else {
            normalizedPrice = uint256(price);
        }
        
        return normalizedPrice;
    }
    
    function isPriceFeedActive(string memory pair) external view returns (bool) {
        address priceFeed = priceFeeds[pair];
        if (priceFeed == address(0)) {
            return false;
        }
        
        try this.getLatestPrice(pair) returns (int256, uint256) {
            return true;
        } catch {
            return false;
        }
    }
    
    function getSupportedPairs() external view returns (string[] memory) {
        return _pairs;
    }
}
