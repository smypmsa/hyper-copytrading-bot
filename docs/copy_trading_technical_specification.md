# Hyperliquid Copy Trading Technical Specification

## ⚠️ CRITICAL ARCHITECTURAL DECISION

**THIS SYSTEM COPIES INDIVIDUAL ORDERS, NOT NET POSITIONS**

The fundamental principle of this copy trading system is **order-by-order replication**:
- Each leader order generates exactly one corresponding follower order
- Order types, prices, and timing are preserved when possible
- Cancellations and modifications are replicated in real-time
- We do NOT calculate net position changes and try to match them
- We do NOT aggregate multiple orders into position-level decisions

## 1. Overview

This technical specification defines the comprehensive architecture for a copy trading system operating exclusively on Hyperliquid perpetual futures markets. The system monitors leader trading activities via WebSocket connections and replicates their individual orders and trades (NOT net positions) on follower accounts with configurable order sizing and risk management.

### 1.1 Core Principles

- **Perpetual Futures Only**: System operates exclusively on Hyperliquid perp markets
- **Real-time Monitoring**: WebSocket-based leader order tracking with <100ms latency
- **Order-based Copying**: Mirrors leader's individual orders and trades, NOT net positions
- **Trade-by-Trade Replication**: Each leader order generates a corresponding follower order
- **Risk-first Design**: All operations pass through risk validation before execution
- **Deterministic Scaling**: Mathematical order sizing based on account equity ratios

## 2. Hyperliquid Trading Mechanics Deep Dive

### 2.1 Asset Structure

```typescript
// Hyperliquid asset identification
interface AssetMetadata {
    assetId: number;          // 0-based index (BTC=0, ETH=1, etc.)
    name: string;             // "BTC", "ETH", etc.
    szDecimals: number;       // Position size decimals (5 for BTC = 0.00001 min size)
    maxLeverage: number;      // Maximum allowed leverage
    tickSize: string;         // Minimum price increment
    lotSize: string;          // Minimum position size increment
}
```

### 2.2 Order Types and Parameters

#### 2.2.1 Limit Orders
```typescript
interface LimitOrder {
    coin: string;             // Asset name ("BTC", "ETH")
    is_buy: boolean;          // true = long, false = short
    sz: number;               // Position size (absolute value)
    limit_px: number;         // Limit price
    reduce_only: boolean;     // Only reduce existing position
    order_type: {
        limit: {
            tif: "Alo" | "Ioc" | "Gtc";  // Time-in-Force
        }
    };
    cloid?: string;          // Client order ID (optional)
}

// Time-in-Force Options:
// - "Alo" (Add Liquidity Only): Post-only, never takes liquidity
// - "Ioc" (Immediate or Cancel): Fill immediately or cancel
// - "Gtc" (Good Till Canceled): Stays open until filled/canceled
```

#### 2.2.2 Market Orders (via Limit with Aggressive Pricing)
```typescript
interface MarketOrderLogic {
    // Hyperliquid has no native market orders
    // Implement via limit orders with aggressive pricing:
    marketBuyPrice: number = midPrice * (1 + slippageTolerance);
    marketSellPrice: number = midPrice * (1 - slippageTolerance);
    tif: "Ioc";  // Always use IOC for market-like behavior
}
```

#### 2.2.3 Trigger Orders (Stop Loss / Take Profit)
```typescript
interface TriggerOrder {
    coin: string;
    is_buy: boolean;
    sz: number;
    limit_px: number;         // Execution price when triggered
    order_type: {
        trigger: {
            triggerPx: number;    // Trigger price
            isMarket: boolean;    // Execute as market when triggered
            tpsl: "tp" | "sl";   // Take profit or stop loss
        }
    };
}
```

### 2.3 Position Data Structure

```typescript
interface Position {
    position: {
        coin: string;                    // Asset symbol
        entryPx: string | null;         // Average entry price (null if no position)
        leverage: {
            type: "cross" | "isolated";  // Margin type
            value: number;               // Leverage multiplier
            rawUsd?: string;             // Isolated margin amount (if applicable)
        };
        liquidationPx: string | null;   // Liquidation price
        marginUsed: string;             // Margin allocated to position
        positionValue: string;          // Total position value in USD
        returnOnEquity: string;         // ROE percentage
        szi: string;                    // Signed size (positive = long, negative = short)
        unrealizedPnl: string;          // Current unrealized P&L
    };
    type: "oneWay";                     // Position type (Hyperliquid uses oneWay)
}

interface MarginSummary {
    accountValue: string;       // Total account value in USD
    totalMarginUsed: string;    // Total margin across all positions
    totalNtlPos: string;        // Total notional position value
    totalRawUsd: string;        // Total USD balance
}
```

## 3. Copy Trading Architecture

### 3.1 Event-Driven Copy Flow

```mermaid
graph TB
    A[WebSocket: Leader Order/Fill Event] --> B[Order Event Detector]
    B --> C[Risk Validator]
    C --> D[Order Size Calculator]
    D --> E[Follower Order Generator]
    E --> F[Order Executor]
    F --> G[Trade Tracker Update]
    G --> H[Performance Monitor]

    C -->|Risk Violation| I[Risk Alert]
    F -->|Order Failed| J[Error Handler]
```

### 3.2 Hybrid Order and Fill Event Detection

**CRITICAL**: The system combines immediate order replication with position verification through fills.

```typescript
interface LeaderOrderEvent {
    leaderId: string;
    asset: string;
    eventType: OrderEventType;
    eventSource: "orderUpdates" | "userEvents";  // Which WebSocket stream
    orderData: {
        orderId: number;              // Hyperliquid order ID
        clientOrderId?: string;       // Leader's client order ID
        side: "B" | "A";             // Buy or Sell
        size: number;                // Order size
        price: number;               // Order price
        orderType: {
            limit?: { tif: "Alo" | "Ioc" | "Gtc" };
            trigger?: { triggerPx: number; isMarket: boolean; tpsl: "tp" | "sl" };
        };
        reduceOnly: boolean;
        timestamp: number;
    };
    fillData?: {
        fillId: string;              // Unique fill identifier
        filledSize: number;          // Amount filled
        fillPrice: number;           // Actual fill price
        fees: number;                // Trading fees paid
        timestamp: number;
        hash: string;                // Hyperliquid fill hash
        closedPnl?: number;          // P&L if position closed
    };
}

interface LeaderFillEvent {
    leaderId: string;
    asset: string;
    eventType: "FILL_CONFIRMED";
    eventSource: "userEvents";
    fillData: {
        fillId: string;
        orderId?: number;            // May not always be present
        coin: string;
        side: "B" | "A";
        filledSize: number;
        fillPrice: number;
        fees: number;
        timestamp: number;
        hash: string;
        closedPnl?: number;
        liquidation?: boolean;       // If fill was due to liquidation
    };
}

enum OrderEventType {
    ORDER_PLACED = "order_placed",         // New order placed by leader
    ORDER_FILLED = "order_filled",         // Order filled (from orderUpdates)
    ORDER_CANCELLED = "order_cancelled",   // Order cancelled by leader
    ORDER_MODIFIED = "order_modified",     // Order parameters changed
    ORDER_REJECTED = "order_rejected",     // Order rejected by exchange
}

interface EventProcessingStrategy {
    // Phase 1: Immediate order replication (speed-focused)
    immediateReplication: {
        source: "orderUpdates";
        trigger: OrderEventType.ORDER_PLACED;
        action: "replicate_order_immediately";
        targetLatency: 100; // milliseconds
    };

    // Phase 2: Fill verification (accuracy-focused)
    fillVerification: {
        source: "userEvents";
        trigger: "fills";
        action: "verify_position_alignment";
        correctionThreshold: 0.001; // 0.1% position drift tolerance
    };

    // Phase 3: Periodic reconciliation (consistency-focused)
    periodicReconciliation: {
        source: "api_polling";
        frequency: 300000; // 5 minutes
        action: "full_position_reconciliation";
    };
}
```

### 3.3 Order Size Calculation (Not Position Size!)

```typescript
interface OrderCopyCalculation {
    leaderAccountValue: number;        // Leader's total account value
    followerAccountValue: number;      // Follower's total account value
    copyRatio: number;                // User-defined copy ratio (0.1 = 10%)
    maxOrderRatio: number;            // Max % of account per single order (0.05 = 5%)

    // Calculated values
    effectiveMultiplier: number;       // (followerValue / leaderValue) * copyRatio
    maxAllowedOrderSize: number;      // followerValue * maxOrderRatio
    targetOrderSize: number;          // min(leaderOrderSize * effectiveMultiplier, maxAllowedOrderSize)
}

// CRITICAL: Calculate follower order size based on leader's individual order
function calculateFollowerOrderSize(
    leaderOrderEvent: LeaderOrderEvent,
    followerAccount: MarginSummary,
    leaderAccount: MarginSummary,
    copySettings: CopySettings
): number {
    const leaderOrderSize = leaderOrderEvent.orderData.size;
    const leaderAccountValue = parseFloat(leaderAccount.accountValue);
    const followerAccountValue = parseFloat(followerAccount.accountValue);

    // Calculate base multiplier
    const accountRatio = followerAccountValue / leaderAccountValue;
    const effectiveMultiplier = accountRatio * copySettings.copyRatio;

    // Calculate target order size (NOT position size!)
    const targetOrderSize = leaderOrderSize * effectiveMultiplier;

    // Apply per-order size limits
    const maxOrderValue = followerAccountValue * copySettings.maxOrderRatio;
    const orderPrice = leaderOrderEvent.orderData.price;
    const maxAllowedOrderSize = maxOrderValue / orderPrice;

    // Return final order size
    return Math.min(targetOrderSize, maxAllowedOrderSize);
}
```

## 4. Order Replication Strategies

### 4.1 Order Copying Strategy

**FUNDAMENTAL PRINCIPLE**: Each leader order generates exactly one corresponding follower order with scaled size.

```typescript
interface OrderReplicationStrategy {
    // Strategy 1: Exact Replication (mirror leader's order type and parameters)
    exactReplication: {
        preserveOrderType: boolean;      // Copy limit/trigger order type exactly
        preserveTIF: boolean;            // Copy time-in-force settings
        priceStrategy: "exact" | "market_adjusted";  // Use leader's price or adjust for slippage
        executionTime: "<100ms";         // Target replication speed
    };

    // Strategy 2: Market Order Conversion (convert all to market orders)
    marketConversion: {
        convertToMarket: boolean;        // Convert all orders to market equivalent
        slippageTolerance: 0.003;        // 0.3% slippage tolerance
        reasoning: "faster_execution";   // Prioritize speed over price precision
    };
}
```

### 4.2 Hybrid Order Synchronization and Position Correction Strategy

```typescript
interface HybridSynchronizationStrategy {
    // Phase 1: Immediate order synchronization
    orderSynchronization: {
        // When leader cancels an order
        orderCancellation: {
            method: "immediate_cancel";      // Cancel follower order immediately
            maxDelay: 200;                  // Max delay in milliseconds
            fallbackAction: "market_close"; // If cancel fails, close at market
            verificationRequired: true;     // Verify cancellation through fills
        };

        // When leader modifies an order
        orderModification: {
            approach: "cancel_and_replace";  // Cancel old, place new with modified params
            preserveQueue: boolean;          // Try to maintain queue position if possible
            priceAdjustment: "proportional"; // Adjust price proportionally to leader's change
            trackModification: true;         // Track modification for verification
        };
    };

    // Phase 2: Fill-based position verification
    positionVerification: {
        fillMatchingTolerance: 0.001;        // 0.1% tolerance for fill size differences
        driftCorrectionThreshold: 0.005;     // 0.5% position drift triggers correction
        maxCorrectionSize: 0.1;             // Max 10% of position for single correction
        correctionMethod: "market_order";    // Use market orders for fast correction
    };

    // Phase 3: Periodic reconciliation
    periodicReconciliation: {
        interval: 300000;                    // 5 minutes
        fullPositionCheck: true;             // Compare leader vs follower positions
        autoCorrection: true;                // Automatically correct significant drifts
        maxDriftBeforeAlert: 0.02;          // 2% drift triggers user alert
    };

    // Order state tracking with verification
    stateManagement: {
        trackLeaderOrderId: boolean;         // Map follower orders to leader orders
        trackFillVerification: boolean;      // Track pending fill verifications
        handlePartialFills: "verify_and_correct"; // Verify fills and correct drift
        orphanedOrderPolicy: "cancel_and_reconcile"; // Cancel and reconcile position
        retainOrderHistory: 86400000;       // 24 hours order history retention
    };
}
```

### 4.3 Hybrid Order Replication and Verification Pipeline

```typescript
class HybridReplicationPipeline {
    private verificationQueue: Map<string, PendingVerification[]> = new Map();
    private positionCache: Map<string, PositionState> = new Map();

    async replicateLeaderOrder(
        leaderOrderEvent: LeaderOrderEvent,
        followerAccount: string,
        copySettings: CopySettings
    ): Promise<ReplicationResult> {

        // Step 1: Pre-replication validation
        const validation = await this.preReplicationValidation(leaderOrderEvent, followerAccount);
        if (!validation.isValid) {
            throw new ValidationError(validation.reason);
        }

        // Step 2: Calculate follower order parameters
        const followerOrderParams = await this.calculateFollowerOrder(leaderOrderEvent, copySettings);

        // Step 3: Execute follower order with retry logic
        try {
            const result = await this.executeFollowerOrderWithRetry(followerOrderParams, followerAccount);

            // Step 4: Track order mapping for future cancellations/modifications
            await this.trackOrderMapping(leaderOrderEvent.orderData.orderId, result.orderId);

            // Step 5: Add to verification queue
            await this.addToVerificationQueue(leaderOrderEvent.leaderId, {
                leaderOrderId: leaderOrderEvent.orderData.orderId,
                followerOrderId: result.orderId,
                expectedSize: followerOrderParams.size,
                expectedPrice: followerOrderParams.price,
                asset: leaderOrderEvent.asset,
                timestamp: Date.now(),
                verificationStatus: "pending"
            });

            return {
                success: true,
                leaderOrderId: leaderOrderEvent.orderData.orderId,
                followerOrderId: result.orderId,
                replicationRatio: followerOrderParams.size / leaderOrderEvent.orderData.size,
                executionTime: Date.now() - leaderOrderEvent.orderData.timestamp,
                verificationPending: true
            };
        } catch (error) {
            // Handle order replication failure
            await this.handleReplicationFailure(leaderOrderEvent, error);
            throw error;
        }
    }

    async verifyFillAlignment(
        leaderFillEvent: LeaderFillEvent,
        followerAccount: string
    ): Promise<VerificationResult> {
        const leaderId = leaderFillEvent.leaderId;
        const pendingVerifications = this.verificationQueue.get(leaderId) || [];

        // Find matching pending verification
        const verification = pendingVerifications.find(v =>
            v.asset === leaderFillEvent.asset &&
            v.verificationStatus === "pending"
        );

        if (!verification) {
            // No pending verification - may be a manual trade or system issue
            await this.handleUnexpectedFill(leaderFillEvent, followerAccount);
            return { verified: false, reason: "no_pending_verification" };
        }

        // Get corresponding follower fill
        const followerFill = await this.getFollowerFill(verification.followerOrderId);

        if (!followerFill) {
            // Follower order not filled - may need position correction
            await this.handleMissedFill(verification, leaderFillEvent, followerAccount);
            return { verified: false, reason: "follower_not_filled" };
        }

        // Calculate position drift
        const expectedRatio = verification.expectedSize / leaderFillEvent.fillData.filledSize;
        const actualRatio = followerFill.filledSize / leaderFillEvent.fillData.filledSize;
        const driftRatio = Math.abs(expectedRatio - actualRatio) / expectedRatio;

        // Mark verification as completed
        verification.verificationStatus = "completed";
        verification.actualFillRatio = actualRatio;
        verification.driftRatio = driftRatio;

        // Check if drift correction is needed
        if (driftRatio > this.driftCorrectionThreshold) {
            await this.correctPositionDrift(
                leaderId,
                leaderFillEvent.asset,
                followerAccount,
                driftRatio
            );
            return {
                verified: true,
                driftCorrected: true,
                driftRatio: driftRatio
            };
        }

        return {
            verified: true,
            driftCorrected: false,
            driftRatio: driftRatio
        };
    }

    async handleLeaderOrderCancellation(
        leaderOrderId: number,
        followerAccount: string
    ): Promise<void> {
        // Find corresponding follower order
        const followerOrderId = await this.getFollowerOrderId(leaderOrderId);
        if (followerOrderId) {
            await this.cancelFollowerOrder(followerOrderId, followerAccount);

            // Remove from verification queue
            await this.removeFromVerificationQueue(leaderOrderId);
        }
    }

    async performPeriodicReconciliation(
        leaderId: string,
        followerAccount: string
    ): Promise<ReconciliationResult> {
        // Get current positions from API
        const leaderPositions = await this.getLeaderPositions(leaderId);
        const followerPositions = await this.getFollowerPositions(followerAccount);

        const reconciliationResults: AssetReconciliation[] = [];

        for (const [asset, leaderPosition] of leaderPositions.entries()) {
            const followerPosition = followerPositions.get(asset);
            const expectedFollowerSize = leaderPosition.size * this.getCopyRatio(leaderId);
            const actualFollowerSize = followerPosition?.size || 0;
            const positionDrift = Math.abs(expectedFollowerSize - actualFollowerSize);

            if (positionDrift > this.reconciliationThreshold) {
                // Perform position correction
                const correctionSize = expectedFollowerSize - actualFollowerSize;
                await this.performPositionCorrection(
                    leaderId,
                    asset,
                    followerAccount,
                    correctionSize
                );

                reconciliationResults.push({
                    asset,
                    driftDetected: true,
                    driftSize: positionDrift,
                    correctionApplied: true
                });
            } else {
                reconciliationResults.push({
                    asset,
                    driftDetected: false,
                    driftSize: positionDrift,
                    correctionApplied: false
                });
            }
        }

        return {
            reconciledAssets: reconciliationResults.length,
            correctionsApplied: reconciliationResults.filter(r => r.correctionApplied).length,
            details: reconciliationResults
        };
    }
}
```

## 5. Risk Management System

### 5.1 Pre-Trade Risk Checks

```typescript
interface RiskValidation {
    accountLevelChecks: {
        maxAccountDrawdown: number;         // Max % account loss (0.2 = 20%)
        maxDailyLoss: number;              // Max daily loss limit
        maxOpenPositions: number;          // Max number of concurrent positions
        minAccountBalance: number;         // Minimum account balance to trade
    };

    positionLevelChecks: {
        maxPositionSize: number;           // Max position size (% of account)
        maxLeverage: number;               // Maximum leverage allowed
        correlationLimit: number;          // Max correlation between positions
        liquidationDistanceMin: number;    // Min distance to liquidation (%)
    };

    orderLevelChecks: {
        minOrderSize: number;              // Minimum order size (USD)
        maxOrderSize: number;              // Maximum single order size
        maxSlippage: number;               // Maximum acceptable slippage
        priceValidation: boolean;          // Validate prices against market
    };
}

class RiskEngine {
    async validateTrade(
        change: PositionChangeEvent,
        followerAccount: string,
        copySettings: CopySettings
    ): Promise<RiskValidationResult> {

        const checks: RiskCheck[] = [
            await this.checkAccountBalance(followerAccount),
            await this.checkPositionSize(change, followerAccount, copySettings),
            await this.checkLeverage(change, followerAccount),
            await this.checkCorrelation(change, followerAccount),
            await this.checkMarketConditions(change.asset),
            await this.checkLiquidationDistance(change, followerAccount)
        ];

        const failedChecks = checks.filter(check => !check.passed);

        return {
            isValid: failedChecks.length === 0,
            failedChecks: failedChecks,
            warnings: checks.filter(check => check.warning).map(check => check.warning),
            riskScore: this.calculateRiskScore(checks)
        };
    }
}
```

## 6. WebSocket Integration and Event Processing

### 6.1 WebSocket Subscription Management

```typescript
interface HyperliquidWebSocketSubscription {
    // Primary: User events subscription (includes fills, funding, liquidations)
    userEvents: {
        type: "userEvents";
        user: string;                      // Leader's wallet address
    };

    // Secondary: Order updates subscription (immediate order replication)
    orderUpdates: {
        type: "orderUpdates";
        user: string;                      // Leader's wallet address
    };

    // Optional: User fills subscription (focused fill tracking)
    userFills: {
        type: "userFills";
        user: string;                      // Leader's wallet address
        aggregateByTime?: boolean;         // Optional aggregation
    };

    // Market data subscriptions
    marketSubscriptions: {
        type: "trades" | "l2Book" | "candle";
        coin: string;                      // Asset to monitor
        interval?: string;                 // For candle data
    };
}

enum UserEventType {
    FILLS = "fills",                       // Trade executions (position-affecting)
    FUNDING = "funding",                   // Funding payments
    LIQUIDATION = "liquidation",           // Position liquidations
    NON_USER_CANCEL = "nonUserCancel"      // System order cancellations
}

enum OrderUpdateType {
    ORDER_PLACED = "order_placed",         // New order placement
    ORDER_MODIFIED = "order_modified",     // Order parameter changes
    ORDER_CANCELLED = "order_cancelled",   // Order cancellation
    ORDER_FILLED = "order_filled"          // Order execution (may be partial)
}
```

### 6.2 Hybrid WebSocket Event Processing

**ARCHITECTURE**: The system uses a hybrid approach combining immediate order replication with position verification through fills.

```typescript
class HybridWebSocketEventProcessor {
    private orderMappings: Map<string, Map<number, number>> = new Map(); // leader->follower order mapping
    private positionSnapshots: Map<string, Map<string, Position>> = new Map();
    private pendingVerification: Map<string, PendingVerification[]> = new Map();

    async processOrderUpdate(event: OrderUpdateEvent): Promise<void> {
        const { user, type, orderData } = event;

        switch (type) {
            case OrderUpdateType.ORDER_PLACED:
                // IMMEDIATE: Replicate leader's order placement
                await this.replicateOrderImmediately(user, orderData);
                break;

            case OrderUpdateType.ORDER_CANCELLED:
                // IMMEDIATE: Cancel corresponding follower order
                await this.cancelFollowerOrder(user, orderData.orderId);
                break;

            case OrderUpdateType.ORDER_MODIFIED:
                // IMMEDIATE: Modify follower order accordingly
                await this.modifyFollowerOrder(user, orderData);
                break;

            case OrderUpdateType.ORDER_FILLED:
                // QUEUE: Add to pending verification (wait for userEvents fill)
                await this.queueFillVerification(user, orderData);
                break;
        }
    }

    async processUserEvent(event: UserEvent): Promise<void> {
        const { user, type, data } = event;

        switch (type) {
            case UserEventType.FILLS:
                // VERIFY: Check if follower positions align with leader fills
                await this.verifyPositionAlignment(user, data);
                break;

            case UserEventType.LIQUIDATION:
                // IMMEDIATE: Handle liquidation scenario
                await this.handleLeaderLiquidation(user, data);
                break;

            case UserEventType.NON_USER_CANCEL:
                // IMMEDIATE: Handle system cancellation
                await this.handleSystemCancellation(user, data);
                break;
        }
    }

    private async replicateOrderImmediately(
        leaderAddress: string,
        orderData: OrderData
    ): Promise<void> {
        // Step 1: Calculate follower order size
        const followerOrderParams = await this.calculateFollowerOrder(leaderAddress, orderData);

        // Step 2: Place follower order with risk validation
        const followerOrderId = await this.executeFollowerOrder(followerOrderParams);

        // Step 3: Track order mapping for future operations
        this.trackOrderMapping(leaderAddress, orderData.orderId, followerOrderId);

        // Step 4: Add to pending verification queue
        this.addToPendingVerification(leaderAddress, {
            leaderOrderId: orderData.orderId,
            followerOrderId: followerOrderId,
            expectedSize: followerOrderParams.size,
            timestamp: Date.now()
        });
    }

    private async verifyPositionAlignment(
        leaderAddress: string,
        fillData: FillData
    ): Promise<void> {
        // Step 1: Process leader fill event
        const leaderFill = this.processFillEvent(fillData);

        // Step 2: Check if we have corresponding follower order
        const followerOrderId = this.getFollowerOrderId(leaderAddress, leaderFill.orderId);

        if (followerOrderId) {
            // Step 3: Verify follower order filled proportionally
            const followerFill = await this.getFollowerFill(followerOrderId);
            const positionDrift = this.calculatePositionDrift(leaderFill, followerFill);

            // Step 4: Correct position drift if necessary
            if (Math.abs(positionDrift) > this.driftTolerance) {
                await this.correctPositionDrift(leaderAddress, leaderFill.coin, positionDrift);
            }
        }

        // Step 5: Update position snapshots for monitoring
        await this.updatePositionSnapshot(leaderAddress, leaderFill);
    }

    private async correctPositionDrift(
        leaderAddress: string,
        asset: string,
        driftAmount: number
    ): Promise<void> {
        // Calculate correction order size
        const correctionSize = Math.abs(driftAmount);
        const correctionSide = driftAmount > 0 ? "buy" : "sell";

        // Place correction order
        await this.placeCorrectionOrder(leaderAddress, asset, correctionSize, correctionSide);

        // Log drift correction for monitoring
        this.logPositionDriftCorrection(leaderAddress, asset, driftAmount);
    }
}
```

## 7. Error Handling and Recovery

### 7.1 Error Classification

```typescript
enum ErrorType {
    // Network and connectivity
    WEBSOCKET_DISCONNECTION = "websocket_disconnection",
    API_RATE_LIMIT = "api_rate_limit",
    API_TIMEOUT = "api_timeout",

    // Trading and execution
    INSUFFICIENT_BALANCE = "insufficient_balance",
    ORDER_REJECTION = "order_rejection",
    SLIPPAGE_EXCEEDED = "slippage_exceeded",
    POSITION_SIZE_VIOLATION = "position_size_violation",

    // Risk management
    RISK_LIMIT_EXCEEDED = "risk_limit_exceeded",
    LEVERAGE_TOO_HIGH = "leverage_too_high",
    LIQUIDATION_RISK = "liquidation_risk",

    // System and data
    DATA_INCONSISTENCY = "data_inconsistency",
    POSITION_SYNC_FAILURE = "position_sync_failure",
    ACCOUNT_STATE_MISMATCH = "account_state_mismatch"
}

interface ErrorRecoveryStrategy {
    retryable: boolean;
    maxRetries: number;
    backoffStrategy: "exponential" | "linear" | "fixed";
    retryDelayMs: number;
    alternativeAction?: () => Promise<void>;
    notificationRequired: boolean;
    severity: "low" | "medium" | "high" | "critical";
}
```

### 7.2 Recovery Mechanisms

```typescript
class ErrorRecoverySystem {
    private recoveryStrategies: Map<ErrorType, ErrorRecoveryStrategy> = new Map([
        [ErrorType.WEBSOCKET_DISCONNECTION, {
            retryable: true,
            maxRetries: 10,
            backoffStrategy: "exponential",
            retryDelayMs: 1000,
            alternativeAction: this.fallbackToPolling,
            notificationRequired: true,
            severity: "high"
        }],

        [ErrorType.ORDER_REJECTION, {
            retryable: true,
            maxRetries: 3,
            backoffStrategy: "fixed",
            retryDelayMs: 500,
            alternativeAction: this.adjustOrderParameters,
            notificationRequired: false,
            severity: "medium"
        }],

        [ErrorType.INSUFFICIENT_BALANCE, {
            retryable: false,
            maxRetries: 0,
            backoffStrategy: "fixed",
            retryDelayMs: 0,
            alternativeAction: this.pauseCopyTrading,
            notificationRequired: true,
            severity: "critical"
        }]
    ]);

    async handleError(error: TradingError): Promise<boolean> {
        const strategy = this.recoveryStrategies.get(error.type);
        if (!strategy) {
            throw new Error(`No recovery strategy for error type: ${error.type}`);
        }

        if (strategy.notificationRequired) {
            await this.notifyUser(error, strategy.severity);
        }

        if (!strategy.retryable) {
            if (strategy.alternativeAction) {
                await strategy.alternativeAction();
            }
            return false;
        }

        return await this.executeRetryStrategy(error, strategy);
    }
}
```

## 8. Performance Optimization and Caching

### 8.1 Multi-tier Caching Strategy

```typescript
interface CacheConfiguration {
    // L1: In-memory cache (fastest)
    l1Cache: {
        positions: { ttlMs: 1000 };        // Position data cache
        marketData: { ttlMs: 5000 };       // Market price cache
        accountState: { ttlMs: 2000 };     // Account balance cache
    };

    // L2: Redis cache (persistent)
    l2Cache: {
        historicalTrades: { ttlMs: 300000 }; // 5 min historical data
        riskMetrics: { ttlMs: 60000 };       // 1 min risk calculations
        leaderAnalytics: { ttlMs: 600000 };  // 10 min leader performance
    };

    // L3: Database cache (long-term)
    l3Cache: {
        dailyPerformance: { ttlMs: 86400000 }; // 24 hour performance data
        positionHistory: { ttlMs: 604800000 }; // 7 day position history
    };
}

class OptimizedDataManager {
    async getPositionData(
        userAddress: string,
        useCache: boolean = true
    ): Promise<Position[]> {
        const cacheKey = `positions:${userAddress}`;

        if (useCache) {
            // Check L1 cache first
            const l1Data = this.l1Cache.get(cacheKey);
            if (l1Data && !this.isStale(l1Data, 1000)) {
                return l1Data.data;
            }

            // Check L2 cache
            const l2Data = await this.l2Cache.get(cacheKey);
            if (l2Data && !this.isStale(l2Data, 5000)) {
                // Update L1 cache
                this.l1Cache.set(cacheKey, l2Data);
                return l2Data.data;
            }
        }

        // Fetch from API
        const freshData = await this.hyperliquidClient.getUserState(userAddress);
        const positionData = freshData.assetPositions;

        // Update all cache layers
        const cachedData = {
            data: positionData,
            timestamp: Date.now()
        };

        this.l1Cache.set(cacheKey, cachedData);
        await this.l2Cache.set(cacheKey, cachedData);

        return positionData;
    }
}
```

### 8.2 Batch Processing Optimization

```typescript
interface BatchProcessingConfig {
    maxBatchSize: number;              // Maximum orders per batch
    batchTimeoutMs: number;            // Max time to wait for batch filling
    priorityQueues: {
        critical: OrderExecutionRequest[];   // Risk management orders
        high: OrderExecutionRequest[];       // Opening positions
        normal: OrderExecutionRequest[];     // Adjusting positions
        low: OrderExecutionRequest[];        // Closing positions
    };
}

class BatchProcessor {
    private pendingBatches: Map<string, OrderExecutionRequest[]> = new Map();

    async processBatch(requests: OrderExecutionRequest[]): Promise<BatchResult> {
        // Group by asset and account for optimal execution
        const groupedRequests = this.groupRequestsForOptimalExecution(requests);
        const results: ExecutionResult[] = [];

        for (const [groupKey, groupRequests] of groupedRequests) {
            try {
                // Execute group concurrently where possible
                const groupResults = await Promise.allSettled(
                    groupRequests.map(req => this.executeRequest(req))
                );

                results.push(...this.processGroupResults(groupResults));
            } catch (error) {
                // Handle batch execution failure
                await this.handleBatchFailure(groupRequests, error);
            }
        }

        return {
            totalProcessed: requests.length,
            successful: results.filter(r => r.success).length,
            failed: results.filter(r => !r.success).length,
            results: results
        };
    }
}
```

## 9. Order-Based Copy Trading Scenarios and Edge Cases

### 9.1 Standard Order Replication Scenarios

**CRITICAL**: All scenarios are based on individual order events, NOT position changes.

#### Scenario 1: Leader Places New Limit Order
```typescript
interface NewLimitOrderScenario {
    trigger: {
        orderEvent: "ORDER_PLACED";
        orderData: {
            side: "B";                    // Buy order
            size: 2.5;                    // 2.5 BTC
            price: 45000;                 // $45,000 limit price
            orderType: { limit: { tif: "Gtc" } };
            asset: "BTC";
        };
    };

    followerAction: {
        calculation: "2.5 * (followerAccountValue / leaderAccountValue) * copyRatio";
        orderReplication: {
            preserveOrderType: true;      // Copy as limit order
            preservePrice: true;          // Use same $45,000 price
            preserveTIF: true;            // Use same Gtc
        };
        riskChecks: ["order_size_limit", "leverage_limit", "account_balance"];
        expectedLatency: "<100ms";
    };

    edgeCases: [
        "follower_insufficient_balance_for_order",
        "order_price_outside_follower_risk_limits",
        "asset_not_enabled_for_follower"
    ];
}
```

#### Scenario 2: Leader Order Gets Filled
```typescript
interface OrderFillScenario {
    trigger: {
        orderEvent: "ORDER_FILLED";
        fillData: {
            orderId: 12345;
            filledSize: 1.2;              // Partial fill of 1.2 BTC out of 2.5
            fillPrice: 45050;             // Filled at $45,050
            fees: 15.0;                   // $15 in fees
        };
    };

    followerAction: {
        // Follower order should already exist and fill naturally
        // No additional action needed unless partial fill handling required
        monitoring: "track_follower_order_fill_progress";
        alerting: "notify_if_fill_ratio_diverges_significantly";
    };
}
```

#### Scenario 3: Leader Cancels Order
```typescript
interface OrderCancellationScenario {
    trigger: {
        orderEvent: "ORDER_CANCELLED";
        orderData: {
            orderId: 12345;
            remainingSize: 1.3;           // 1.3 BTC remaining when cancelled
            reason: "user_cancelled";
        };
    };

    followerAction: {
        method: "immediate_cancellation";
        target: "corresponding_follower_order";
        maxDelay: 200;                    // Cancel within 200ms
        fallback: "market_close_if_cancel_fails";
        orderMapping: "use_tracked_leader_to_follower_mapping";
    };
}
```

### 9.2 Complex Edge Cases

#### Edge Case 1: Position Flip (Long to Short)
```typescript
interface PositionFlipScenario {
    trigger: {
        leaderPreviousSize: 5.2;          // Long position
        leaderCurrentSize: -3.8;          // Flipped to short
        netChange: -9.0;                  // Total change magnitude
    };

    followerHandling: {
        approach: "two_step_execution";
        step1: "close_existing_position";
        step2: "open_opposite_position";
        validation: "ensure_no_intermediate_risk_violations";
    };

    riskConsiderations: [
        "double_execution_fees",
        "slippage_on_both_trades",
        "timing_gap_between_close_and_open",
        "partial_fill_scenarios"
    ];
}
```

#### Edge Case 2: Multiple Rapid Position Changes
```typescript
interface RapidChangeScenario {
    problem: "Leader makes multiple quick position adjustments";
    timeframe: "5 position changes within 30 seconds";

    solution: {
        approach: "batch_and_consolidate";
        logic: "Wait for position_update_timeout (5 seconds) then execute net change";
        benefits: ["reduced_fees", "better_execution", "lower_risk"];
    };

    implementation: {
        debounceTime: 5000;               // Wait 5 seconds for more changes
        consolidation: "calculate_net_position_target";
        execution: "single_order_to_target";
    };
}
```

#### Edge Case 3: Partial Fill Management
```typescript
interface PartialFillHandling {
    scenario: "Large order partially filled due to liquidity";

    strategies: {
        // Strategy 1: Accept partial and continue
        acceptPartial: {
            condition: "filled_amount >= minimum_threshold";
            action: "update_target_position_to_filled_amount";
            benefit: "maintains_position_alignment";
        };

        // Strategy 2: Cancel and retry smaller
        cancelRetry: {
            condition: "filled_amount < minimum_threshold";
            action: "cancel_remaining_and_retry_with_smaller_size";
            benefit: "ensures_execution_completion";
        };

        // Strategy 3: Keep trying
        persistentRetry: {
            condition: "critical_position_alignment_required";
            action: "split_remaining_into_smaller_chunks";
            timeout: "maximum_retry_duration";
        };
    };
}
```

### 9.3 System Failure Scenarios

#### Failure Scenario 1: WebSocket Disconnection During Critical Trade
```typescript
interface WebSocketFailureRecovery {
    detection: {
        method: "heartbeat_timeout";
        timeoutMs: 10000;
        backup: "api_polling_fallback";
    };

    recovery: {
        immediate: "switch_to_polling_mode";
        pollingInterval: 1000;            // 1 second polling
        reconnectionAttempts: 10;
        exponentialBackoff: true;
    };

    dataReconciliation: {
        method: "fetch_current_leader_positions";
        compare: "against_last_known_state";
        action: "process_missed_position_changes";
    };
}
```

#### Failure Scenario 2: Order Execution Failure
```typescript
interface OrderFailureRecovery {
    failureTypes: {
        rejection: {
            reasons: ["insufficient_balance", "invalid_parameters", "risk_violation"];
            action: "adjust_order_and_retry";
        };

        timeout: {
            duration: ">30_seconds";
            action: "cancel_and_retry_with_market_order";
        };

        partialFill: {
            threshold: "50%_filled";
            action: "accept_partial_or_cancel_remaining";
        };
    };

    escalationProcedure: [
        "retry_with_adjusted_parameters",
        "split_order_into_smaller_chunks",
        "use_alternative_execution_method",
        "manual_intervention_alert"
    ];
}
```

## 10. Data Models and Storage

### 10.1 Core Data Models

```typescript
// User and Settings Models
interface CopyTradingUser {
    id: string;                           // UUID
    telegramUserId: number;
    walletAddress: string;                // Follower's wallet
    encryptedPrivateKey: string;          // Encrypted with user-specific key
    createdAt: Date;
    lastActiveAt: Date;
    status: "active" | "paused" | "suspended";
}

interface LeaderConfiguration {
    id: string;
    followerId: string;                   // Reference to CopyTradingUser
    leaderAddress: string;                // Leader's wallet address
    copyRatio: number;                    // 0.1 = 10% copy ratio
    maxPositionRatio: number;             // Max % of account per position
    riskLimits: {
        maxLeverage: number;
        maxDailyLoss: number;
        maxDrawdown: number;
    };
    activeAssets: string[];               // Which assets to copy
    isActive: boolean;
    createdAt: Date;
    updatedAt: Date;
}

// Trading Data Models
interface TradeExecution {
    id: string;
    followerId: string;
    leaderAddress: string;
    asset: string;
    leaderChange: {
        previousSize: number;
        currentSize: number;
        changeType: PositionChangeType;
        timestamp: Date;
    };
    followerExecution: {
        targetSize: number;
        executedSize: number;
        averagePrice: number;
        totalFees: number;
        slippage: number;
        executionTimeMs: number;
        orders: OrderExecutionRecord[];
    };
    performance: {
        pnlUsd: number;
        roiPercent: number;
        holdingPeriod: number;            // Seconds
    };
    status: "pending" | "completed" | "failed" | "partially_filled";
    createdAt: Date;
    completedAt: Date;
}

interface OrderExecutionRecord {
    orderId: string;
    hyperliquidOrderId: number;
    side: "buy" | "sell";
    size: number;
    price: number;
    fees: number;
    timestamp: Date;
    status: "pending" | "filled" | "cancelled" | "rejected";
}
```

### 10.2 Performance Tracking Models

```typescript
interface DailyPerformance {
    id: string;
    followerId: string;
    leaderAddress: string;
    date: Date;
    metrics: {
        totalTrades: number;
        successfulTrades: number;
        totalPnl: number;
        totalFees: number;
        averageLatency: number;           // Average execution time
        maxDrawdown: number;
        sharpeRatio: number;
    };
    assetBreakdown: Record<string, {
        trades: number;
        pnl: number;
        successRate: number;
    }>;
}

interface SystemMetrics {
    timestamp: Date;
    activeUsers: number;
    activeLeaders: number;
    totalPositions: number;
    systemLatency: {
        p50: number;
        p95: number;
        p99: number;
    };
    errorRates: Record<ErrorType, number>;
    throughput: {
        positionUpdatesPerSecond: number;
        ordersPerSecond: number;
        apiCallsPerSecond: number;
    };
}
```

## 11. API Integration Specifications

### 11.1 Hyperliquid API Wrapper

```typescript
interface HyperliquidAPIWrapper {
    // Rate-limited API calls
    getUserState(address: string): Promise<UserStateResponse>;
    getOpenOrders(address: string): Promise<OpenOrder[]>;
    getUserFills(address: string): Promise<Fill[]>;
    getMarketData(coin: string): Promise<MarketData>;

    // Trading operations
    placeOrder(order: OrderRequest): Promise<OrderResponse>;
    cancelOrder(orderId: number, coin: string): Promise<CancelResponse>;
    modifyOrder(modification: ModifyRequest): Promise<ModifyResponse>;

    // WebSocket management
    subscribeToUser(address: string, callback: (event: UserEvent) => void): void;
    subscribeToMarketData(coin: string, callback: (data: MarketEvent) => void): void;
    disconnect(): void;
}

// Response type definitions
interface UserStateResponse {
    assetPositions: Position[];
    crossMarginSummary: MarginSummary;
    marginSummary: MarginSummary;
    withdrawable: string;
}

interface OrderResponse {
    status: "ok" | "error";
    response: {
        type: "order";
        data: {
            statuses: OrderStatus[];
        };
    } | string;  // Error message if status is "error"
}

interface OrderStatus {
    resting: {
        oid: number;
        cloid?: string;
    } | null;
    filled: {
        totalSz: string;
        avgPx: string;
        oid: number;
    } | null;
    error?: string;
}
```

### 11.2 Rate Limiting and Circuit Breaker

```typescript
interface RateLimitConfiguration {
    // Hyperliquid API limits
    limits: {
        infoEndpoint: {
            requestsPerSecond: 10;
            burstCapacity: 20;
        };
        exchangeEndpoint: {
            requestsPerSecond: 5;
            burstCapacity: 10;
        };
        webSocket: {
            connectionsPerIP: 10;
            subscriptionsPerConnection: 100;
        };
    };

    // Circuit breaker configuration
    circuitBreaker: {
        failureThreshold: 5;              // Open circuit after 5 failures
        successThreshold: 3;              // Close circuit after 3 successes
        timeout: 60000;                   // 60 second timeout
    };
}

class RateLimitedHyperliquidClient {
    private tokenBucket: TokenBucket;
    private circuitBreaker: CircuitBreaker;

    async executeWithRateLimit<T>(
        operation: () => Promise<T>,
        endpoint: 'info' | 'exchange'
    ): Promise<T> {
        // Check circuit breaker
        if (this.circuitBreaker.isOpen()) {
            throw new Error("Circuit breaker is open - API temporarily unavailable");
        }

        // Wait for rate limit token
        await this.tokenBucket.waitForToken(endpoint);

        try {
            const result = await operation();
            this.circuitBreaker.recordSuccess();
            return result;
        } catch (error) {
            this.circuitBreaker.recordFailure();
            throw error;
        }
    }
}
```

## 12. Monitoring and Alerting

### 12.1 Performance Monitoring

```typescript
interface MonitoringConfiguration {
    metrics: {
        // Latency metrics
        positionUpdateLatency: {
            target: 100;                  // Target: <100ms
            warning: 200;                 // Warning: >200ms
            critical: 500;                // Critical: >500ms
        };

        orderExecutionLatency: {
            target: 200;                  // Target: <200ms
            warning: 500;                 // Warning: >500ms
            critical: 1000;               // Critical: >1000ms
        };

        // Success rates
        orderSuccessRate: {
            target: 0.99;                 // Target: >99%
            warning: 0.95;                // Warning: <95%
            critical: 0.90;               // Critical: <90%
        };

        positionSyncAccuracy: {
            target: 0.999;                // Target: >99.9%
            warning: 0.995;               // Warning: <99.5%
            critical: 0.990;              // Critical: <99.0%
        };
    };

    alerts: {
        channels: ["telegram", "email", "webhook"];
        escalation: {
            warning: ["telegram"];
            critical: ["telegram", "email"];
            emergency: ["telegram", "email", "webhook"];
        };
    };
}
```

### 12.2 System Health Checks

```typescript
interface HealthCheckSuite {
    connectivity: {
        hyperliquidAPI: () => Promise<boolean>;
        webSocketConnection: () => Promise<boolean>;
        database: () => Promise<boolean>;
        redis: () => Promise<boolean>;
    };

    functionality: {
        orderPlacement: () => Promise<boolean>;
        positionTracking: () => Promise<boolean>;
        riskValidation: () => Promise<boolean>;
        dataConsistency: () => Promise<boolean>;
    };

    performance: {
        apiLatency: () => Promise<number>;
        databaseLatency: () => Promise<number>;
        memoryUsage: () => Promise<number>;
        cpuUsage: () => Promise<number>;
    };
}

class SystemHealthMonitor {
    async performHealthCheck(): Promise<HealthReport> {
        const results = await Promise.allSettled([
            this.checkConnectivity(),
            this.checkFunctionality(),
            this.checkPerformance(),
            this.checkDataIntegrity()
        ]);

        return {
            overall: this.calculateOverallHealth(results),
            timestamp: new Date(),
            details: results,
            recommendations: this.generateRecommendations(results)
        };
    }
}
```

## 13. Security Considerations

### 13.1 API Key and Private Key Security

```typescript
interface SecurityConfiguration {
    encryption: {
        algorithm: "AES-256-GCM";
        keyDerivation: "PBKDF2";
        iterations: 100000;
        saltLength: 32;
    };

    keyManagement: {
        masterKeyRotation: "30_days";
        userKeyExpiry: "90_days";
        backupStrategy: "encrypted_offline_storage";
    };

    accessControl: {
        apiKeyPermissions: ["trade", "read"];    // Minimum required permissions
        ipWhitelisting: boolean;                 // Optional IP restriction
        sessionTimeout: 3600;                   // 1 hour session timeout
    };
}

class SecureKeyManager {
    async encryptPrivateKey(
        privateKey: string,
        userId: string,
        userPassword: string
    ): Promise<EncryptedKeyData> {
        // Generate user-specific salt
        const salt = crypto.randomBytes(32);

        // Derive encryption key from user password and salt
        const derivedKey = await crypto.pbkdf2(
            userPassword,
            salt,
            100000,
            32,
            'sha256'
        );

        // Encrypt private key
        const iv = crypto.randomBytes(16);
        const cipher = crypto.createCipher('aes-256-gcm', derivedKey);
        cipher.setAAD(Buffer.from(userId));

        const encrypted = Buffer.concat([
            cipher.update(privateKey, 'utf8'),
            cipher.final()
        ]);

        const authTag = cipher.getAuthTag();

        return {
            encryptedKey: encrypted.toString('base64'),
            salt: salt.toString('base64'),
            iv: iv.toString('base64'),
            authTag: authTag.toString('base64'),
            createdAt: new Date(),
            expiresAt: new Date(Date.now() + 90 * 24 * 60 * 60 * 1000) // 90 days
        };
    }
}
```

### 13.2 Transaction Security

```typescript
interface TransactionSecurity {
    signing: {
        method: "EIP-712";                       // Ethereum typed data signing
        verification: "on_chain_signature_validation";
        nonceManagement: "automatic_incremental";
    };

    validation: {
        preTransaction: [
            "balance_sufficient",
            "position_limits_respected",
            "market_hours_check",
            "suspicious_activity_detection"
        ];

        postTransaction: [
            "execution_confirmation",
            "position_sync_verification",
            "balance_reconciliation"
        ];
    };

    auditTrail: {
        logLevel: "comprehensive";
        retention: "7_years";
        immutableStorage: true;
        encryptionAtRest: true;
    };
}
```

## 14. Testing Strategy

### 14.1 Test Environment Setup

```typescript
interface TestEnvironment {
    // Hyperliquid Testnet Configuration
    testnet: {
        apiUrl: "https://api.hyperliquid-testnet.xyz";
        websocketUrl: "wss://api.hyperliquid-testnet.xyz/ws";
        faucetUrl: "https://app.hyperliquid-testnet.xyz/faucet";
    };

    // Mock Data Generation
    mockDataSets: {
        leaderPositions: LeaderPositionScenario[];
        marketConditions: MarketConditionScenario[];
        errorScenarios: ErrorScenario[];
    };

    // Test Accounts
    testAccounts: {
        leader: TestAccount;
        followers: TestAccount[];
        systemAccount: TestAccount;          // For system operations
    };
}

interface TestAccount {
    address: string;
    privateKey: string;
    initialBalance: number;
    role: "leader" | "follower" | "system";
}
```

### 14.2 Test Scenarios

```typescript
interface CopyTradingTestSuite {
    unitTests: {
        positionSizeCalculation: TestCase[];
        riskValidation: TestCase[];
        orderGeneration: TestCase[];
        errorHandling: TestCase[];
    };

    integrationTests: {
        endToEndCopyFlow: TestCase[];
        webSocketHandling: TestCase[];
        databaseConsistency: TestCase[];
        apiIntegration: TestCase[];
    };

    performanceTests: {
        latencyTests: PerformanceTestCase[];
        throughputTests: PerformanceTestCase[];
        stressTests: StressTestCase[];
        loadTests: LoadTestCase[];
    };

    edgeCaseTests: {
        partialFills: TestCase[];
        rapidPositionChanges: TestCase[];
        networkInterruptions: TestCase[];
        marketVolatility: TestCase[];
    };
}

interface TestCase {
    name: string;
    description: string;
    input: any;
    expectedOutput: any;
    timeout: number;
    retries: number;
    cleanupRequired: boolean;
}
```

## 15. Deployment and Operations

### 15.1 Production Deployment Configuration

```typescript
interface ProductionDeployment {
    infrastructure: {
        // Application Tier
        application: {
            instances: 3;                    // Multiple instances for redundancy
            loadBalancer: "nginx";
            healthCheckEndpoint: "/health";
            gracefulShutdownTimeout: 30;     // seconds
        };

        // Database Tier
        database: {
            primary: "postgresql_primary";
            replica: "postgresql_replica";   // Read replica for queries
            connectionPoolSize: 20;
            backupFrequency: "hourly";
        };

        // Cache Tier
        cache: {
            redis: {
                cluster: true;
                nodes: 3;
                maxMemory: "4gb";
                evictionPolicy: "allkeys-lru";
            };
        };

        // Monitoring Tier
        monitoring: {
            metrics: "prometheus";
            logging: "elasticsearch";
            alerting: "alertmanager";
            dashboards: "grafana";
        };
    };

    // Environment Configuration
    environment: {
        nodeEnv: "production";
        logLevel: "info";
        apiRateLimit: "strict";
        enableDebugEndpoints: false;
    };
}
```

### 15.2 Operational Procedures

```typescript
interface OperationalProcedures {
    // Deployment Procedures
    deployment: {
        blueGreenDeployment: boolean;
        rollbackProcedure: string[];
        preDeploymentChecks: string[];
        postDeploymentValidation: string[];
    };

    // Incident Response
    incidentResponse: {
        escalationMatrix: EscalationLevel[];
        communicationChannels: string[];
        postmortemRequired: boolean;
        maxResolutionTime: number;           // minutes
    };

    // Maintenance
    maintenance: {
        scheduledDowntime: "sunday_2am_utc";
        maxDowntimeDuration: 30;             // minutes
        rollbackTimeLimit: 15;               // minutes
        affectedServices: string[];
    };
}

interface EscalationLevel {
    severity: "low" | "medium" | "high" | "critical";
    responseTime: number;                    // minutes
    personnel: string[];
    automaticActions: string[];
}
```

## 16. Conclusion

This technical specification provides a comprehensive blueprint for implementing a robust copy trading system on the Hyperliquid perpetual futures platform. The architecture emphasizes:

1. **Real-time Performance**: Sub-200ms execution latency for critical trading operations
2. **Risk Management**: Multi-layered risk validation with dynamic adjustment capabilities
3. **Reliability**: Comprehensive error handling, circuit breakers, and failover mechanisms
4. **Scalability**: Batch processing, caching strategies, and horizontal scaling support
5. **Security**: End-to-end encryption, secure key management, and comprehensive audit trails
6. **Observability**: Detailed monitoring, alerting, and performance tracking

The implementation should follow the event-driven architecture pattern with clear separation of concerns between position monitoring, risk management, order execution, and user interface components. All components must be designed with failure recovery in mind and should gracefully handle the various edge cases and market conditions outlined in this specification.

**Key Success Metrics:**
- Position synchronization accuracy > 99.9%
- Order execution latency < 200ms (p95)
- System uptime > 99.9%
- Risk violation rate < 0.1%
- User satisfaction score > 4.5/5.0

This specification serves as the foundation for the implementation phase, providing detailed technical requirements for each system component while maintaining flexibility for optimization and enhancement during development.