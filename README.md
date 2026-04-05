# MiniMax Kalshi Trading Bot

A simple AI-powered trading bot for Kalshi prediction markets, powered by MiniMax.

## Setup

```bash
# Install dependencies
pip install requests python-dotenv

# Copy env template
cp env.template .env
```

## Configuration

Edit `.env` with your keys:
```
KALSHI_API_KEY=your-kalshi-key-id
KALSHI_PRIVATE_KEY=your-private-key-pem
MINIMAX_API_KEY=your-minimax-key
```

## Run

```bash
# Paper trading (no real money)
python bot.py --paper

# Real trading
python bot.py
```

## How it works

1. Fetches active markets from Kalshi
2. Sends market data to MiniMax for analysis
3. MiniMax decides: BUY, SELL, or HOLD
4. Executes trade if signal is strong
5. Monitors position and sells at 50%+ profit