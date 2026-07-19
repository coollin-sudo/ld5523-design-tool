from flask import Flask, jsonify, request, send_from_directory

from backtest_00631l import BacktestConfig, RebalanceMode, run_backtest, serialize_result
from ld5523.calculator import calculate, inputs_from_dict
from ld5523.ic_spec import IC_TYPES

app = Flask(__name__, static_folder="static")


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.get("/design")
@app.get("/ld5523")
def ld5523_page():
    return send_from_directory("static/ld5523", "index.html")


@app.get("/api/ld5523/ic-types")
def api_ld5523_ic_types():
    return jsonify(IC_TYPES)


@app.post("/api/ld5523/calculate")
def api_ld5523_calculate():
    data = request.get_json(force=True)
    try:
        inputs = inputs_from_dict(data)
        result = calculate(inputs)
        return jsonify(result)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"計算失敗：{exc}"}), 500


@app.post("/api/backtest")
def api_backtest():
    data = request.get_json(force=True)

    try:
        config = BacktestConfig(
            initial_capital=float(data.get("initial_capital", 1_000_000)),
            target_cash_ratio=float(data.get("target_cash_ratio", 0.5)),
            rebalance_mode=RebalanceMode(data.get("rebalance_mode", "etf_pnl")),
            rebalance_threshold=float(data.get("rebalance_threshold", 0.5)),
            cash_annual_rate=float(data.get("cash_annual_rate", 0.01)),
            credit_amount=float(data.get("credit_amount", 0)),
            credit_annual_rate=float(data.get("credit_annual_rate", 0.03)),
            start_date=data.get("start_date", "2014-11-01"),
            end_date=data.get("end_date") or None,
            plot_path=None,
        )
        result = run_backtest(config)
        return jsonify(serialize_result(result))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"回測失敗：{exc}"}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
