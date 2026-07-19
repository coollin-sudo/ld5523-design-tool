#!/usr/bin/env python3
"""
00631L 槓桿 ETF 投資法回測工具（大仁哥 50/50 + 再平衡）

支援自訂：
- 再平衡門檻與模式
- 現金年利率
- 現金 / ETF 目標比例
- 信貸金額與年利率
- 交易成本
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf

TRADING_DAYS_PER_YEAR = 252


class RebalanceMode(str, Enum):
    """再平衡觸發模式。"""

    ETF_PNL = "etf_pnl"
    """00631L 部位自上次再平衡後漲跌超過門檻（大仁哥書中常見說法）。"""

    ALLOCATION = "allocation"
    """ETF 佔淨值比例偏離目標超過門檻（絕對比例，例如 0.1 = 偏離 10 個百分點）。"""

    RELATIVE_DRIFT = "relative_drift"
    """ETF 佔比相對目標比例的偏離超過門檻（例如 0.5 = 偏離 50%）。"""

    ANNUAL = "annual"
    """每年固定再平衡一次。"""

    NONE = "none"
    """買入後不再平衡。"""


@dataclass
class BacktestConfig:
    initial_capital: float = 1_000_000.0
    target_cash_ratio: float = 0.5
    rebalance_mode: RebalanceMode = RebalanceMode.ETF_PNL
    rebalance_threshold: float = 0.5
    cash_annual_rate: float = 0.01
    credit_amount: float = 0.0
    credit_annual_rate: float = 0.03
    buy_fee_rate: float = 0.001425
    sell_fee_rate: float = 0.002425
    ticker: str = "00631L.TW"
    benchmark_ticker: str = "0050.TW"
    start_date: str = "2014-11-01"
    end_date: Optional[str] = None
    plot_path: Optional[str] = "backtest_result.png"


@dataclass
class BacktestResult:
    config: BacktestConfig
    daily: pd.DataFrame
    metrics: dict
    rebalance_log: pd.DataFrame
    benchmark_metrics: dict


@dataclass
class Portfolio:
    etf_shares: float = 0.0
    cash: float = 0.0
    loan: float = 0.0
    etf_value_at_last_rebalance: float = 0.0
    total_cash_interest: float = 0.0
    total_loan_interest: float = 0.0
    total_fees: float = 0.0
    rebalance_count: int = 0


def repair_unrecorded_splits(prices: pd.Series, jump_threshold: float = 0.5) -> pd.Series:
    """修正 Yahoo Finance 未記錄的拆股/反拆股（00631L 在 2015-01-05 有此問題）。"""
    fixed = prices.astype(float).copy()
    for i in range(1, len(fixed)):
        prev_p = fixed.iloc[i - 1]
        curr_p = fixed.iloc[i]
        if prev_p <= 0:
            continue
        ratio = curr_p / prev_p
        if ratio < (1.0 - jump_threshold):
            fixed.iloc[:i] /= prev_p / curr_p
        elif ratio > (1.0 + jump_threshold):
            fixed.iloc[:i] *= ratio
    return fixed


def fetch_prices(ticker: str, start: str, end: Optional[str]) -> pd.Series:
    data = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
    if data.empty:
        raise ValueError(f"無法取得 {ticker} 的股價資料")
    prices = data["Close"].copy()
    prices.index = prices.index.tz_localize(None).normalize()
    prices = prices.sort_index()
    return repair_unrecorded_splits(prices)


def net_worth(etf_value: float, cash: float, loan: float) -> float:
    return etf_value + cash - loan


def target_etf_ratio(config: BacktestConfig) -> float:
    return 1.0 - config.target_cash_ratio


def initialize_portfolio(config: BacktestConfig, first_price: float) -> Portfolio:
    """依目標比例與信貸金額建立初始部位。"""
    p = Portfolio()
    equity = config.initial_capital
    loan = min(config.credit_amount, equity * 10)  # 避免不合理槓桿
    tgt_etf_value = equity * target_etf_ratio(config)

    own_cash_for_etf = max(tgt_etf_value - loan, 0.0)
    if own_cash_for_etf > equity:
        raise ValueError(
            f"自有資金不足：需要 {own_cash_for_etf:,.0f} 買 ETF，"
            f"但自有資金只有 {equity:,.0f}。請降低 target_cash_ratio 或 credit_amount。"
        )

    buy_amount = tgt_etf_value
    fee = buy_amount * config.buy_fee_rate
    p.etf_shares = (buy_amount - fee) / first_price
    p.cash = equity - own_cash_for_etf - fee
    p.loan = loan
    p.total_fees += fee
    p.etf_value_at_last_rebalance = p.etf_shares * first_price
    return p


def accrue_interest(portfolio: Portfolio, config: BacktestConfig) -> None:
    daily_cash_rate = config.cash_annual_rate / TRADING_DAYS_PER_YEAR
    daily_loan_rate = config.credit_annual_rate / TRADING_DAYS_PER_YEAR
    cash_interest = portfolio.cash * daily_cash_rate
    loan_interest = portfolio.loan * daily_loan_rate
    portfolio.cash += cash_interest
    portfolio.loan += loan_interest
    portfolio.total_cash_interest += cash_interest
    portfolio.total_loan_interest += loan_interest


def should_rebalance(
    portfolio: Portfolio,
    etf_value: float,
    config: BacktestConfig,
    day_index: int,
    last_rebalance_index: int,
) -> bool:
    mode = config.rebalance_mode
    threshold = config.rebalance_threshold
    nw = net_worth(etf_value, portfolio.cash, portfolio.loan)
    if nw <= 0:
        return False

    if mode == RebalanceMode.NONE:
        return False

    if mode == RebalanceMode.ANNUAL:
        return day_index - last_rebalance_index >= TRADING_DAYS_PER_YEAR

    current_etf_ratio = etf_value / nw
    tgt_ratio = target_etf_ratio(config)

    if mode == RebalanceMode.ETF_PNL:
        base = portfolio.etf_value_at_last_rebalance
        if base <= 0:
            return False
        change = etf_value / base - 1.0
        return abs(change) >= threshold

    if mode == RebalanceMode.ALLOCATION:
        return abs(current_etf_ratio - tgt_ratio) >= threshold

    if mode == RebalanceMode.RELATIVE_DRIFT:
        if tgt_ratio <= 0:
            return False
        drift = abs(current_etf_ratio / tgt_ratio - 1.0)
        return drift >= threshold

    raise ValueError(f"未知再平衡模式: {mode}")


def rebalance_portfolio(
    portfolio: Portfolio,
    price: float,
    config: BacktestConfig,
    date: pd.Timestamp,
) -> dict:
    etf_value = portfolio.etf_shares * price
    nw = net_worth(etf_value, portfolio.cash, portfolio.loan)
    tgt_etf_value = nw * target_etf_ratio(config)
    delta = tgt_etf_value - etf_value

    trade = {"date": date, "action": "hold", "trade_value": 0.0, "fee": 0.0}

    if abs(delta) < 1.0:
        portfolio.etf_value_at_last_rebalance = portfolio.etf_shares * price
        return trade

    if delta > 0:
        # 買入：優先動用現金，不足時維持既有貸款（不主動增貸）
        affordable = portfolio.cash / (1.0 + config.buy_fee_rate)
        buy_value = min(delta, affordable)
        if buy_value <= 0:
            portfolio.etf_value_at_last_rebalance = portfolio.etf_shares * price
            return trade
        fee = buy_value * config.buy_fee_rate
        shares = buy_value / price
        portfolio.etf_shares += shares
        portfolio.cash -= buy_value + fee
        portfolio.total_fees += fee
        trade.update({"action": "buy", "trade_value": buy_value, "fee": fee})
    else:
        sell_value = min(-delta, etf_value)
        if sell_value <= 0:
            portfolio.etf_value_at_last_rebalance = portfolio.etf_shares * price
            return trade
        fee = sell_value * config.sell_fee_rate
        shares = sell_value / price
        portfolio.etf_shares -= shares
        proceeds = sell_value - fee
        portfolio.cash += proceeds
        portfolio.total_fees += fee
        trade.update({"action": "sell", "trade_value": sell_value, "fee": fee})

    portfolio.rebalance_count += 1
    portfolio.etf_value_at_last_rebalance = portfolio.etf_shares * price
    return trade


def run_backtest(config: BacktestConfig) -> BacktestResult:
    prices = fetch_prices(config.ticker, config.start_date, config.end_date)
    first_price = float(prices.iloc[0])
    portfolio = initialize_portfolio(config, first_price)

    records: list[dict] = []
    trades: list[dict] = []
    last_rebalance_index = 0

    for i, (date, price) in enumerate(prices.items()):
        price = float(price)
        accrue_interest(portfolio, config)

        etf_value = portfolio.etf_shares * price
        nw = net_worth(etf_value, portfolio.cash, portfolio.loan)

        if i > 0 and should_rebalance(
            portfolio, etf_value, config, i, last_rebalance_index
        ):
            trade = rebalance_portfolio(portfolio, price, config, date)
            if trade["action"] != "hold":
                trades.append(trade)
                last_rebalance_index = i
            etf_value = portfolio.etf_shares * price
            nw = net_worth(etf_value, portfolio.cash, portfolio.loan)

        etf_ratio = etf_value / nw if nw > 0 else 0.0
        cash_ratio = portfolio.cash / nw if nw > 0 else 0.0
        loan_ratio = portfolio.loan / nw if nw > 0 else 0.0
        records.append(
            {
                "date": date,
                "price": price,
                "etf_value": etf_value,
                "cash": portfolio.cash,
                "loan": portfolio.loan,
                "net_worth": nw,
                "etf_ratio": etf_ratio,
                "cash_ratio": cash_ratio,
                "loan_ratio": loan_ratio,
            }
        )

    daily = pd.DataFrame(records).set_index("date")
    metrics = compute_metrics(daily["net_worth"], label="策略")
    metrics.update(
        {
            "rebalance_count": portfolio.rebalance_count,
            "total_cash_interest": portfolio.total_cash_interest,
            "total_loan_interest": portfolio.total_loan_interest,
            "total_fees": portfolio.total_fees,
            "final_net_worth": float(daily["net_worth"].iloc[-1]),
            "final_etf_ratio": float(daily["etf_ratio"].iloc[-1]),
            "final_cash_ratio": float(daily["cash_ratio"].iloc[-1]),
            "final_loan_ratio": float(daily["loan_ratio"].iloc[-1]),
            "final_loan": float(daily["loan"].iloc[-1]),
        }
    )

    benchmark_metrics = run_benchmark(
        config.benchmark_ticker,
        config.initial_capital,
        prices.index.min(),
        prices.index.max(),
    )

    rebalance_log = pd.DataFrame(trades)
    result = BacktestResult(
        config=config,
        daily=daily,
        metrics=metrics,
        rebalance_log=rebalance_log,
        benchmark_metrics=benchmark_metrics,
    )

    if config.plot_path:
        plot_result(result)

    return result


def run_benchmark(
    ticker: str, initial_capital: float, start: pd.Timestamp, end: pd.Timestamp
) -> dict:
    prices = fetch_prices(ticker, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
    shares = initial_capital / float(prices.iloc[0])
    equity = prices * shares
    return compute_metrics(equity, label=f"100% {ticker.replace('.TW', '')}")


def compute_metrics(equity: pd.Series, label: str) -> dict:
    equity = equity.astype(float)
    returns = equity.pct_change().dropna()
    years = len(equity) / TRADING_DAYS_PER_YEAR
    total_return = equity.iloc[-1] / equity.iloc[0] - 1.0
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if years > 0 else 0.0
    rolling_max = equity.cummax()
    drawdown = equity / rolling_max - 1.0
    max_drawdown = float(drawdown.min())
    volatility = float(returns.std() * np.sqrt(TRADING_DAYS_PER_YEAR))
    sharpe = (
        float((returns.mean() * TRADING_DAYS_PER_YEAR) / volatility)
        if volatility > 0
        else 0.0
    )
    return {
        "label": label,
        "total_return": float(total_return),
        "cagr": float(cagr),
        "max_drawdown": max_drawdown,
        "volatility": volatility,
        "sharpe": sharpe,
        "final_value": float(equity.iloc[-1]),
    }


def plot_result(result: BacktestResult) -> None:
    daily = result.daily
    benchmark = fetch_prices(
        result.config.benchmark_ticker,
        daily.index.min().strftime("%Y-%m-%d"),
        daily.index.max().strftime("%Y-%m-%d"),
    )
    bench_equity = (
        benchmark / benchmark.iloc[0] * result.config.initial_capital
    )

    fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)

    axes[0].plot(daily.index, daily["net_worth"], label="Strategy", linewidth=1.5)
    axes[0].plot(
        bench_equity.index,
        bench_equity.values,
        label=f"100% {result.config.benchmark_ticker.replace('.TW', '')}",
        linewidth=1.2,
        alpha=0.8,
    )
    axes[0].set_ylabel("Net Worth (TWD)")
    axes[0].set_title("00631L Leveraged ETF Backtest")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(daily.index, daily["etf_ratio"], label="ETF Weight")
    axes[1].axhline(
        target_etf_ratio(result.config),
        color="red",
        linestyle="--",
        alpha=0.6,
        label="Target ETF Weight",
    )
    axes[1].set_ylabel("Ratio")
    axes[1].legend()
    axes[1].grid(alpha=0.3)

    rolling_max = daily["net_worth"].cummax()
    drawdown = daily["net_worth"] / rolling_max - 1.0
    axes[2].fill_between(daily.index, drawdown, 0, alpha=0.3, color="firebrick")
    axes[2].set_ylabel("Drawdown")
    axes[2].set_xlabel("Date")
    axes[2].grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(result.config.plot_path, dpi=150)
    plt.close()


def serialize_result(result: BacktestResult, chart_step: int = 5) -> dict:
    """將回測結果轉為 JSON 可序列化格式（供網頁使用）。"""
    daily = result.daily.iloc[::chart_step].copy()
    benchmark_prices = fetch_prices(
        result.config.benchmark_ticker,
        daily.index.min().strftime("%Y-%m-%d"),
        daily.index.max().strftime("%Y-%m-%d"),
    )
    bench_equity = (
        benchmark_prices / benchmark_prices.iloc[0] * result.config.initial_capital
    ).reindex(daily.index, method="ffill")

    rolling_max = daily["net_worth"].cummax()
    drawdown = (daily["net_worth"] / rolling_max - 1.0).tolist()

    dates = [d.strftime("%Y-%m-%d") for d in daily.index]
    trades = []
    if not result.rebalance_log.empty:
        for _, row in result.rebalance_log.iterrows():
            trades.append(
                {
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "action": row["action"],
                    "trade_value": float(row["trade_value"]),
                    "fee": float(row["fee"]),
                }
            )

    cfg = result.config
    return {
        "config": {
            "initial_capital": cfg.initial_capital,
            "target_cash_ratio": cfg.target_cash_ratio,
            "credit_amount": cfg.credit_amount,
            "credit_annual_rate": cfg.credit_annual_rate,
            "cash_annual_rate": cfg.cash_annual_rate,
            "rebalance_mode": cfg.rebalance_mode.value,
            "rebalance_threshold": cfg.rebalance_threshold,
            "start_date": cfg.start_date,
            "end_date": cfg.end_date,
        },
        "period": {
            "start": result.daily.index.min().strftime("%Y-%m-%d"),
            "end": result.daily.index.max().strftime("%Y-%m-%d"),
        },
        "metrics": result.metrics,
        "benchmark": result.benchmark_metrics,
        "chart": {
            "dates": dates,
            "net_worth": daily["net_worth"].tolist(),
            "benchmark": bench_equity.tolist(),
            "etf_ratio": daily["etf_ratio"].tolist(),
            "target_etf_ratio": target_etf_ratio(cfg),
            "drawdown": drawdown,
        },
        "trades": trades[-10:],
    }


    cfg = result.config
    m = result.metrics
    b = result.benchmark_metrics

    print("\n" + "=" * 60)
    print("00631L 槓桿 ETF 投資法回測報告")
    print("=" * 60)

    print("\n【參數設定】")
    print(f"  自有資金:        {cfg.initial_capital:>14,.0f} 元")
    print(f"  目標現金比例:    {cfg.target_cash_ratio:>14.1%}")
    print(f"  信貸金額:        {cfg.credit_amount:>14,.0f} 元")
    print(f"  信貸年利率:      {cfg.credit_annual_rate:>14.2%}")
    print(f"  現金年利率:      {cfg.cash_annual_rate:>14.2%}")
    print(f"  再平衡模式:      {cfg.rebalance_mode.value}")
    print(f"  再平衡門檻:      {cfg.rebalance_threshold:>14.2%}")
    print(f"  回測區間:        {result.daily.index.min().date()} ~ {result.daily.index.max().date()}")

    print("\n【策略績效】")
    print(f"  最終淨值:        {m['final_net_worth']:>14,.0f} 元")
    print(f"  總報酬率:        {m['total_return']:>14.2%}")
    print(f"  年化報酬 (CAGR): {m['cagr']:>14.2%}")
    print(f"  最大回撤:        {m['max_drawdown']:>14.2%}")
    print(f"  年化波動率:      {m['volatility']:>14.2%}")
    print(f"  Sharpe 比率:     {m['sharpe']:>14.2f}")

    print("\n【成本與再平衡】")
    print(f"  再平衡次數:      {m['rebalance_count']:>14d} 次")
    print(f"  累計手續費:      {m['total_fees']:>14,.0f} 元")
    print(f"  累計現金利息:    {m['total_cash_interest']:>14,.0f} 元")
    print(f"  累計信貸利息:    {m['total_loan_interest']:>14,.0f} 元")
    print(f"  淨利息成本:      {m['total_loan_interest'] - m['total_cash_interest']:>14,.0f} 元")

    print("\n【最終配置】")
    print(f"  ETF 佔比:        {m['final_etf_ratio']:>14.2%}")
    print(f"  現金佔比:        {m['final_cash_ratio']:>14.2%}")
    print(f"  信貸佔比:        {m['final_loan_ratio']:>14.2%}")
    print(f"  未償還信貸:      {m['final_loan']:>14,.0f} 元")

    print(f"\n【基準比較：{b['label']}】")
    print(f"  最終淨值:        {b['final_value']:>14,.0f} 元")
    print(f"  年化報酬 (CAGR): {b['cagr']:>14.2%}")
    print(f"  最大回撤:        {b['max_drawdown']:>14.2%}")

    if not result.rebalance_log.empty:
        print("\n【最近 5 次再平衡】")
        tail = result.rebalance_log.tail(5)
        for _, row in tail.iterrows():
            print(
                f"  {row['date'].date()}  {row['action']:4s}  "
                f"{row['trade_value']:>12,.0f} 元  手續費 {row['fee']:,.0f}"
            )

    if cfg.plot_path:
        print(f"\n圖表已儲存至: {Path(cfg.plot_path).resolve()}")
    print("=" * 60 + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="00631L 槓桿 ETF 投資法回測（大仁哥 50/50 策略）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--capital", type=float, default=1_000_000, help="自有資金（元）")
    parser.add_argument(
        "--cash-ratio",
        type=float,
        default=0.5,
        help="目標現金佔淨值比例（0.5 = 50%% 現金 + 50%% ETF）",
    )
    parser.add_argument(
        "--rebalance-mode",
        choices=[m.value for m in RebalanceMode],
        default=RebalanceMode.ETF_PNL.value,
        help="再平衡觸發模式",
    )
    parser.add_argument(
        "--rebalance-threshold",
        type=float,
        default=0.5,
        help="再平衡門檻（依模式而定，見說明）",
    )
    parser.add_argument(
        "--cash-rate",
        type=float,
        default=0.01,
        help="現金年利率（例如 0.01 = 1%%）",
    )
    parser.add_argument(
        "--credit",
        type=float,
        default=0.0,
        help="信貸金額，用於初期買入 ETF（元）",
    )
    parser.add_argument(
        "--credit-rate",
        type=float,
        default=0.03,
        help="信貸年利率（例如 0.03 = 3%%）",
    )
    parser.add_argument("--start", type=str, default="2014-11-01", help="回測起始日")
    parser.add_argument("--end", type=str, default=None, help="回測結束日")
    parser.add_argument(
        "--plot",
        type=str,
        default="backtest_result.png",
        help="輸出圖表路徑（設為 none 則不輸出）",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    config = BacktestConfig(
        initial_capital=args.capital,
        target_cash_ratio=args.cash_ratio,
        rebalance_mode=RebalanceMode(args.rebalance_mode),
        rebalance_threshold=args.rebalance_threshold,
        cash_annual_rate=args.cash_rate,
        credit_amount=args.credit,
        credit_annual_rate=args.credit_rate,
        start_date=args.start,
        end_date=args.end,
        plot_path=None if args.plot.lower() == "none" else args.plot,
    )

    print("\n再平衡模式說明：")
    print("  etf_pnl         - 00631L 自上次再平衡後漲跌超過門檻（大仁哥常用）")
    print("  allocation      - ETF 佔淨值偏離目標超過門檻（絕對值，如 0.1 = 10pp）")
    print("  relative_drift  - ETF 佔比相對目標偏離超過門檻（如 0.5 = 50%%）")
    print("  annual          - 每年再平衡一次")
    print("  none            - 不再平衡\n")

    result = run_backtest(config)
    print_report(result)


if __name__ == "__main__":
    main()
