#!/usr/bin/env python3
"""
MiniMax-powered trading bot for Kalshi prediction markets.
"""

import os
import json
import time
import logging
from datetime import datetime
from typing import Optional
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
KALSHI_BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"
MINIMAX_BASE_URL = "https://api.minimax.chat/v1/text/chatcompletion_v2"

# Trading parameters
MAX_BET_PERCENT = 0.01  # 1% of balance
BUY_THRESHOLD = 30      # Buy when YES < 30%
SELL_THRESHOLD = 50     # Sell when YES > 50%
STOP_LOSS = 12          # Stop loss at -12%
PAPER_MODE = True


class MiniMaxClient:
    """Client for MiniMax API."""
    
    def __init__(self, api_key: str, model: str = "MiniMax-Text-01"):
        self.api_key = api_key
        self.model = model
        
    def analyze_market(self, market_data: str) -> str:
        """Ask MiniMax to analyze market and decide buy/sell/hold."""
        prompt = f"""You are a trading assistant for prediction markets. 
Analyze this market data and respond with ONLY one word: BUY, SELL, or HOLD.

Rules:
- BUY if probability is < 30% (undervalued)
- SELL if probability is > 70% (overvalued)  
- HOLD if probability is between 30-70%

Market data:
{market_data}

Respond with just BUY, SELL, or HOLD:"""

        try:
            response = requests.post(
                MINIMAX_BASE_URL,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": 10,
                    "temperature": 0.3
                },
                timeout=30
            )
            
            result = response.json()
            decision = result.get("choices", [{}])[0].get("message", {}).get("content", "HOLD").strip().upper()
            
            if decision not in ["BUY", "SELL", "HOLD"]:
                decision = "HOLD"
                
            return decision
            
        except Exception as e:
            logger.error(f"MiniMax API error: {e}")
            return "HOLD"


class KalshiClient:
    """Client for Kalshi Trading API."""
    
    def __init__(self, api_key: str, private_key: str, demo: bool = True):
        self.api_key = api_key
        self.private_key = private_key
        self.demo = demo
        self.base_url = "https://demo-api.kalshi.co/trade-api/v2" if demo else KALSHI_BASE_URL
        
    def get_markets(self, series_id: str = "KXBTCD", status: str = "active") -> list:
        """Get active markets."""
        try:
            url = f"{self.base_url}/markets"
            params = {"series_id": series_id, "status": status}
            response = requests.get(url, params=params, timeout=30)
            return response.json().get("markets", [])
        except Exception as e:
            logger.error(f"Failed to get markets: {e}")
            return []
    
    def get_balance(self) -> float:
        """Get account balance."""
        try:
            response = requests.get(
                f"{self.base_url}/balance",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=30
            )
            data = response.json()
            return data.get("balance", 0) / 100  # Convert cents to dollars
        except Exception as e:
            logger.error(f"Failed to get balance: {e}")
            return 0
    
    def place_order(self, market_ticker: str, side: str, yes_price: int, count: int) -> dict:
        """Place an order."""
        try:
            order = {
                "ticker": market_ticker,
                "side": side,
                "order_type": "yes",
                "price": yes_price,
                "count": count
            }
            response = requests.post(
                f"{self.base_url}/orders",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"orders": [order]},
                timeout=30
            )
            return response.json()
        except Exception as e:
            logger.error(f"Failed to place order: {e}")
            return {}
    
    def get_positions(self) -> list:
        """Get current positions."""
        try:
            response = requests.get(
                f"{self.base_url}/positions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=30
            )
            return response.json().get("positions", [])
        except Exception as e:
            logger.error(f"Failed to get positions: {e}")
            return []


class TradingBot:
    """Main trading bot."""
    
    def __init__(self, minimax_key: str, kalshi_key: str, kalshi_private: str, paper: bool = True):
        self.minimax = MiniMaxClient(minimax_key)
        self.kalshi = KalshiClient(kalshi_key, kalshi_private, demo=paper)
        self.paper = paper
        
    def scan_and_trade(self):
        """Main trading loop."""
        logger.info(f"Starting bot in {'PAPER' if self.paper else 'LIVE'} mode")
        
        balance = self.kalshi.get_balance()
        logger.info(f"Current balance: ${balance:.2f}")
        
        max_bet = balance * MAX_BET_PERCENT
        logger.info(f"Max bet: ${max_bet:.2f}")
        
        # Get crypto markets (15-min)
        markets = self.kalshi.get_markets("KXBTC15M")
        markets += self.kalshi.get_markets("KXETH15M")
        markets += self.kalshi.get_markets("KXSOL15M")
        
        logger.info(f"Found {len(markets)} active markets")
        
        for market in markets[:5]:  # Check top 5
            ticker = market.get("ticker")
            yes_bid = market.get("yes_bid", 0)
            yes_ask = market.get("yes_ask", 0)
            
            if yes_bid == 0 or yes_ask == 0:
                continue
                
            mid_price = (yes_bid + yes_ask) / 2
            logger.info(f"{ticker}: YES={mid_price:.1f}%")
            
            # Ask MiniMax for decision
            market_info = f"{ticker} YES price: {mid_price:.1f}%"
            decision = self.minimax.analyze_market(market_info)
            logger.info(f"MiniMax decision: {decision}")
            
            if decision == "BUY" and mid_price < BUY_THRESHOLD:
                count = int(max_bet * 100 / yes_ask)
                logger.info(f"BUY {count} shares of {ticker} @ {yes_ask}")
                if not self.paper:
                    self.kalshi.place_order(ticker, "buy", yes_ask, count)
                    
            elif decision == "SELL":
                # Check positions for this ticker and sell
                positions = self.kalshi.get_positions()
                for pos in positions:
                    if pos.get("ticker") == ticker and pos.get("side") == "yes":
                        profit = pos.get("realized_pnl", 0)
                        if profit > 0:
                            logger.info(f"SELL position in {ticker}, P/L: ${profit/100:.2f}")
                            if not self.paper:
                                # Sell logic here
                                pass
    
    def run_continuous(self, interval: int = 600):
        """Run bot continuously."""
        logger.info(f"Running continuously, checking every {interval/60:.0f} minutes")
        while True:
            try:
                self.scan_and_trade()
            except Exception as e:
                logger.error(f"Error in trading loop: {e}")
            time.sleep(interval)


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="MiniMax-powered Kalshi Trading Bot")
    parser.add_argument("--paper", action="store_true", default=True, help="Paper trading mode")
    parser.add_argument("--live", action="store_true", help="Use real money")
    parser.add_argument("--interval", type=int, default=600, help="Check interval in seconds")
    args = parser.parse_args()
    
    # Load keys from environment
    minimax_key = os.getenv("MINIMAX_API_KEY")
    kalshi_key = os.getenv("KALSHI_API_KEY")
    kalshi_private = os.getenv("KALSHI_PRIVATE_KEY")
    
    if not all([minimax_key, kalshi_key, kalshi_private]):
        logger.error("Missing required API keys in .env file")
        logger.info("Please set: MINIMAX_API_KEY, KALSHI_API_KEY, KALSHI_PRIVATE_KEY")
        return
    
    bot = TradingBot(minimax_key, kalshi_key, kalshi_private, paper=not args.live)
    bot.run_continuous(args.interval)


if __name__ == "__main__":
    main()