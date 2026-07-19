"""自訂參數回測範例：直接修改下方數值後執行 python run_my_backtest.py"""

from backtest_00631l import BacktestConfig, RebalanceMode, print_report, run_backtest

config = BacktestConfig(
    initial_capital=1_000_000,      # 自有資金（元）
    target_cash_ratio=0.5,          # 目標現金佔淨值 50%（= 50% 00631L + 50% 現金）
    rebalance_mode=RebalanceMode.ETF_PNL,  # 大仁哥：00631L 漲跌 50% 再平衡
    rebalance_threshold=0.5,        # 再平衡門檻
    cash_annual_rate=0.01,          # 現金年利率 1%
    credit_amount=300_000,            # 信貸金額（用於買 ETF）
    credit_annual_rate=0.028,       # 信貸年利率 2.8%
    start_date="2014-11-01",
    plot_path="my_backtest.png",
)

result = run_backtest(config)
print_report(result)
