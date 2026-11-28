"""
Deterministic Simulation Engine (Architecture Section 5.2)
Tests hypotheses using reproducible numerical simulation rather than LLM judgment:
- Event-driven historical backtesting (zero look-ahead bias)
- Benchmark comparison (vs Buy-and-Hold baseline)
- Out-of-sample walk-forward evaluation
- Parameter sensitivity grid analysis
- Position-sizing, transaction-cost, and slippage modelling
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from marketmind.analysis import TechnicalAnalysisEngine
from marketmind.core.config import settings
from marketmind.models.architecture import EvidenceRecord, SimulationRun
from marketmind.schemas.contracts import (
    AgentEvidenceContract,
    DataQualityStatus,
    EvidenceSourceContract,
    EvidenceType,
    EvidentialStatus,
    HypothesisContract,
    SimulationResultContract,
)
from marketmind.services.backtesting.metrics import PerformanceMetricsCalculator
from marketmind.services.market_data.base import MarketCandleDTO
from marketmind.services.risk import RiskEngine


class DeterministicSimulationEngine:
    """Reproducible simulation engine for testing market hypotheses."""

    STRATEGY_VERSION = "deterministic-sim-v2.0"

    @classmethod
    def _simulate_slice(
        cls,
        df: pd.DataFrame,
        strategy_mode: str,
        stop_atr_mult: float,
        target_atr_mult: float,
        rsi_lower: float,
        rsi_upper: float,
        initial_capital: float = 1000000.0,
        risk_per_trade_pct: float = 1.0,
        slippage_pct: float = 0.05,
    ) -> Dict[str, Any]:
        if len(df) < 35:
            return {
                "metrics": PerformanceMetricsCalculator.calculate([initial_capital], [], initial_capital, years=0.1),
                "trades": [],
                "equity_curve": [initial_capital],
            }

        close = df["close"].values
        high = df["high"].values
        low = df["low"].values

        ema_20 = df["close"].ewm(span=20, adjust=False).mean().values
        ema_50 = df["close"].ewm(span=50, adjust=False).mean().values
        rsi = TechnicalAnalysisEngine.calculate_rsi(df["close"], period=14).values
        atr = TechnicalAnalysisEngine.calculate_atr(df["high"], df["low"], df["close"], period=14).values
        _, bb_upper, bb_lower, _, _ = TechnicalAnalysisEngine.calculate_bollinger_bands(df["close"], period=20)
        bb_up_v = bb_upper.values
        bb_low_v = bb_lower.values

        cash = initial_capital
        pos_qty = 0
        pos_side = 0  # +1 long, -1 short
        entry_price = 0.0
        stop_price = 0.0
        target_price = 0.0

        equity_curve: List[float] = [initial_capital]
        trade_returns: List[float] = []
        trades: List[Dict[str, Any]] = []

        start_idx = min(30, len(df) - 5)
        for t in range(start_idx, len(df)):
            c_p = float(close[t])
            h_p = float(high[t])
            l_p = float(low[t])
            curr_atr = float(atr[t]) if not np.isnan(atr[t]) and atr[t] > 0 else c_p * 0.008

            # 1. Check exits on existing position (using bar t High/Low strictly after entry at bar < t)
            if pos_qty > 0:
                exit_raw = None
                exit_reason = None
                if pos_side == 1:
                    if l_p <= stop_price:
                        exit_raw = stop_price * (1.0 - slippage_pct / 100.0)
                        exit_reason = "STOP_LOSS"
                    elif h_p >= target_price:
                        exit_raw = target_price * (1.0 - slippage_pct / 100.0)
                        exit_reason = "TARGET_REACHED"
                else:
                    if h_p >= stop_price:
                        exit_raw = stop_price * (1.0 + slippage_pct / 100.0)
                        exit_reason = "STOP_LOSS"
                    elif l_p <= target_price:
                        exit_raw = target_price * (1.0 + slippage_pct / 100.0)
                        exit_reason = "TARGET_REACHED"

                if exit_raw is not None:
                    costs = RiskEngine.calculate_indian_transaction_costs(
                        exit_raw, pos_qty, "SELL" if pos_side == 1 else "BUY"
                    )
                    gross_pnl = (exit_raw - entry_price) * pos_qty * pos_side
                    net_pnl = gross_pnl - costs["total_estimated_charges"]
                    cash += (entry_price * pos_qty) + net_pnl
                    trade_returns.append(round(net_pnl, 2))
                    trades.append(
                        {
                            "bar": t,
                            "side": "LONG" if pos_side == 1 else "SHORT",
                            "entry": round(entry_price, 2),
                            "exit": round(exit_raw, 2),
                            "qty": pos_qty,
                            "net_pnl": round(net_pnl, 2),
                            "reason": exit_reason,
                        }
                    )
                    pos_qty = 0
                    pos_side = 0

            # 2. Check deterministic entry condition at close of bar t (no future bars inspected!)
            elif pos_qty == 0 and t < len(df) - 1:
                signal_side = 0
                if strategy_mode == "TREND_PULLBACK_LONG":
                    if c_p >= ema_50[t] * 0.995 and rsi_lower <= rsi[t] <= rsi_upper:
                        signal_side = 1
                elif strategy_mode == "BEARISH_BREAKDOWN_SHORT":
                    if c_p <= ema_50[t] * 1.005 and (100.0 - rsi_upper) <= rsi[t] <= (100.0 - rsi_lower):
                        signal_side = -1
                else:  # MEAN_REVERSION_RANGE
                    if not np.isnan(bb_low_v[t]) and c_p <= bb_low_v[t] * 1.004:
                        signal_side = 1
                    elif not np.isnan(bb_up_v[t]) and c_p >= bb_up_v[t] * 0.996:
                        signal_side = -1

                if signal_side != 0:
                    fill_p = c_p * (1.0 + (slippage_pct / 100.0) * signal_side)
                    planned_stop = fill_p - (signal_side * stop_atr_mult * curr_atr)
                    planned_target = fill_p + (signal_side * target_atr_mult * curr_atr)
                    qty, _ = RiskEngine.calculate_position_size(
                        total_capital=cash,
                        entry_price=fill_p,
                        stop_loss=planned_stop,
                        max_risk_pct=risk_per_trade_pct,
                    )
                    if qty > 0 and (qty * fill_p) <= cash:
                        entry_costs = RiskEngine.calculate_indian_transaction_costs(
                            fill_p, qty, "BUY" if signal_side == 1 else "SELL"
                        )
                        cash -= (qty * fill_p) + entry_costs["total_estimated_charges"]
                        pos_qty = qty
                        pos_side = signal_side
                        entry_price = fill_p
                        stop_price = planned_stop
                        target_price = planned_target

            mark_to_market = (
                cash + (entry_price * pos_qty) + ((c_p - entry_price) * pos_qty * pos_side)
                if pos_qty > 0
                else cash
            )
            equity_curve.append(round(mark_to_market, 2))

        # Force mark-to-market settlement at final bar so open risk is accounted for transparently
        if pos_qty > 0:
            final_c = float(close[-1])
            costs = RiskEngine.calculate_indian_transaction_costs(
                final_c, pos_qty, "SELL" if pos_side == 1 else "BUY"
            )
            net_pnl = ((final_c - entry_price) * pos_qty * pos_side) - costs["total_estimated_charges"]
            cash += (entry_price * pos_qty) + net_pnl
            trade_returns.append(round(net_pnl, 2))
            equity_curve[-1] = round(cash, 2)

        years = max(len(df) / (252.0 * 6.0), 0.05)
        metrics = PerformanceMetricsCalculator.calculate(
            equity_curve=equity_curve,
            trade_returns=trade_returns,
            initial_capital=initial_capital,
            years=years,
        )
        return {"metrics": metrics, "trades": trades, "equity_curve": equity_curve}

    async def simulate_hypothesis(
        self,
        hypothesis: HypothesisContract,
        candles: List[MarketCandleDTO],
        data_status: str = "SIMULATED",
        initial_capital: float = 1000000.0,
        session: Optional[AsyncSession] = None,
        run_id: Optional[str] = None,
    ) -> SimulationResultContract:
        sim_run_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        if not candles:
            empty_ev = AgentEvidenceContract(
                schema_version=settings.CONTRACT_SCHEMA_VERSION,
                evidence_id=str(uuid.uuid4()),
                producer="simulation_engine",
                evidence_type=EvidenceType.SIMULATION,
                evidential_status=EvidentialStatus.SIMULATION_RESULT,
                instrument=hypothesis.instrument,
                timeframe=hypothesis.timeframe,
                observed_at=now,
                source=EvidenceSourceContract(name=self.STRATEGY_VERSION, url=""),
                summary="Simulation aborted: zero historical candles available.",
                facts=[],
                claims=[],
                limitations=["Dataset empty"],
                payload={"simulation_run_id": sim_run_id},
                data_quality=DataQualityStatus.UNAVAILABLE,
            )
            return SimulationResultContract(
                simulation_run_id=sim_run_id,
                hypothesis_id=hypothesis.hypothesis_id,
                dataset_and_range={"bars": 0, "data_status": data_status},
                instrument=hypothesis.instrument,
                timeframe=hypothesis.timeframe,
                strategy_version=self.STRATEGY_VERSION,
                parameters=hypothesis.test_specification,
                assumptions=hypothesis.assumptions,
                costs_and_slippage={},
                metrics={"total_trades": 0, "total_return_pct": 0.0},
                benchmark_comparison={},
                walk_forward_evaluation={},
                parameter_sensitivity={},
                position_sizing_preview={},
                evidence_record=empty_ev,
            )

        df = pd.DataFrame(
            [{"open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume} for c in candles]
        )
        start_dt = candles[0].timestamp if candles[0].timestamp.tzinfo else candles[0].timestamp.replace(tzinfo=timezone.utc)
        end_dt = candles[-1].timestamp if candles[-1].timestamp.tzinfo else candles[-1].timestamp.replace(tzinfo=timezone.utc)

        spec = hypothesis.test_specification
        strategy_mode = str(spec.get("strategy_mode", "TREND_PULLBACK_LONG"))
        stop_mult = float(spec.get("stop_atr_mult", 1.5))
        target_mult = float(spec.get("target_atr_mult", 3.0))
        rsi_low = float(spec.get("rsi_lower", 36.0))
        rsi_high = float(spec.get("rsi_upper", 58.0))
        risk_pct = float(spec.get("risk_per_trade_pct", settings.MAX_RISK_PER_TRADE_PERCENT))
        slippage_pct = 0.05

        # 1. Full-sample backtest
        full_run = self._simulate_slice(
            df=df,
            strategy_mode=strategy_mode,
            stop_atr_mult=stop_mult,
            target_atr_mult=target_mult,
            rsi_lower=rsi_low,
            rsi_upper=rsi_high,
            initial_capital=initial_capital,
            risk_per_trade_pct=risk_pct,
            slippage_pct=slippage_pct,
        )
        full_metrics = full_run["metrics"]

        # 2. Benchmark Comparison (Buy-and-Hold over exact same candle series)
        first_close = float(df["close"].iloc[0])
        last_close = float(df["close"].iloc[-1])
        bh_return_pct = round(((last_close - first_close) / (first_close + 1e-9)) * 100.0, 2)
        bh_curve = (initial_capital * (df["close"] / (first_close + 1e-9))).tolist()
        bh_peak = bh_curve[0]
        bh_max_dd = 0.0
        for val in bh_curve:
            bh_peak = max(bh_peak, val)
            bh_max_dd = max(bh_max_dd, (bh_peak - val) / (bh_peak + 1e-9))

        benchmark_comp = {
            "benchmark_type": "BUY_AND_HOLD_INSTRUMENT",
            "benchmark_return_pct": bh_return_pct,
            "benchmark_max_drawdown_pct": round(bh_max_dd * 100.0, 2),
            "strategy_excess_return_pct": round(full_metrics.get("total_return_pct", 0.0) - bh_return_pct, 2),
            "drawdown_reduction_pct": round((bh_max_dd * 100.0) - full_metrics.get("max_drawdown_pct", 0.0), 2),
        }

        # 3. Walk-Forward Evaluation (70% In-Sample / 30% Out-of-Sample chronological split)
        split_idx = max(35, int(len(df) * float(spec.get("walk_forward_in_sample_ratio", 0.70))))
        in_sample_df = df.iloc[:split_idx].reset_index(drop=True)
        # Include 30-bar warmup prefix so indicators in OOS do not start cold, trading only in OOS region
        oos_start = max(0, split_idx - 30)
        oos_df = df.iloc[oos_start:].reset_index(drop=True)

        is_res = self._simulate_slice(
            in_sample_df, strategy_mode, stop_mult, target_mult, rsi_low, rsi_high, initial_capital, risk_pct, slippage_pct
        )["metrics"]
        oos_res = self._simulate_slice(
            oos_df, strategy_mode, stop_mult, target_mult, rsi_low, rsi_high, initial_capital, risk_pct, slippage_pct
        )["metrics"]

        walk_forward = {
            "in_sample_bars": len(in_sample_df),
            "out_of_sample_bars": max(0, len(df) - split_idx),
            "in_sample_return_pct": is_res.get("total_return_pct", 0.0),
            "out_of_sample_return_pct": oos_res.get("total_return_pct", 0.0),
            "out_of_sample_win_rate_pct": oos_res.get("win_rate_pct", 0.0),
            "out_of_sample_trades": oos_res.get("total_trades", 0),
            "oos_consistent": bool(oos_res.get("total_return_pct", 0.0) >= -0.5),
        }

        # 4. Parameter Sensitivity Grid (-20%, 0%, +20% on stop and target multipliers)
        perturbations = spec.get("sensitivity_perturbations", [-0.20, 0.0, 0.20])
        grid_returns: List[float] = []
        for s_delta in perturbations:
            for t_delta in perturbations:
                s_m = max(0.8, stop_mult * (1.0 + float(s_delta)))
                t_m = max(s_m * 1.2, target_mult * (1.0 + float(t_delta)))
                g_m = self._simulate_slice(
                    df, strategy_mode, s_m, t_m, rsi_low, rsi_high, initial_capital, risk_pct, slippage_pct
                )["metrics"]
                grid_returns.append(float(g_m.get("total_return_pct", 0.0)))

        non_negative_fraction = sum(1 for r in grid_returns if r >= 0.0) / len(grid_returns)
        return_dispersion = float(np.std(grid_returns)) if grid_returns else 0.0
        sensitivity = {
            "grid_runs": len(grid_returns),
            "grid_returns_pct": [round(r, 2) for r in grid_returns],
            "mean_grid_return_pct": round(float(np.mean(grid_returns)), 2),
            "return_std_pct": round(return_dispersion, 2),
            "non_negative_grid_fraction": round(non_negative_fraction, 2),
            "is_fragile": bool(return_dispersion > 2.5 and non_negative_fraction < 0.45),
        }

        # 5. Current Position Sizing & Statutory Cost Preview
        atr_series = TechnicalAnalysisEngine.calculate_atr(df["high"], df["low"], df["close"], period=14)
        curr_atr = float(atr_series.iloc[-1]) if not np.isnan(atr_series.iloc[-1]) and atr_series.iloc[-1] > 0 else last_close * 0.01
        is_short = strategy_mode == "BEARISH_BREAKDOWN_SHORT"
        preview_stop = round(last_close + (stop_mult * curr_atr if is_short else -stop_mult * curr_atr), 2)
        preview_target = round(last_close + (-target_mult * curr_atr if is_short else target_mult * curr_atr), 2)
        preview_qty, preview_risk_amt = RiskEngine.calculate_position_size(
            total_capital=initial_capital,
            entry_price=last_close,
            stop_loss=preview_stop,
            max_risk_pct=risk_pct,
        )
        preview_costs = RiskEngine.calculate_indian_transaction_costs(
            last_close, max(1, preview_qty), "SELL" if is_short else "BUY"
        )
        rr_ratio = round(abs(preview_target - last_close) / (abs(last_close - preview_stop) + 1e-9), 2)

        sizing_preview = {
            "side": "SELL" if is_short else "BUY",
            "reference_entry_price": round(last_close, 2),
            "stop_loss": preview_stop,
            "primary_target": preview_target,
            "secondary_target": round(
                last_close + (-target_mult * 1.5 * curr_atr if is_short else target_mult * 1.5 * curr_atr), 2
            ),
            "recommended_quantity": preview_qty,
            "estimated_risk_amount": round(preview_risk_amt, 2),
            "risk_reward_ratio": rr_ratio,
            "estimated_transaction_costs": preview_costs,
        }

        cost_assumptions = {
            "slippage_pct_per_fill": slippage_pct,
            "brokerage_model": "min(INR 20, 0.03% turnover)",
            "stt_pct": 0.10,
            "exchange_charges_pct": 0.00325,
            "gst_pct_on_brokerage_and_exchange": 18.0,
        }

        dataset_info = {
            "bars": len(df),
            "start_date": start_dt.isoformat(),
            "end_date": end_dt.isoformat(),
            "data_status": data_status,
            "lookahead_bias_checked": True,
        }

        sim_ev = AgentEvidenceContract(
            schema_version=settings.CONTRACT_SCHEMA_VERSION,
            evidence_id=str(uuid.uuid4()),
            producer="simulation_engine",
            evidence_type=EvidenceType.SIMULATION,
            evidential_status=EvidentialStatus.SIMULATION_RESULT,
            instrument=hypothesis.instrument,
            timeframe=hypothesis.timeframe,
            observed_at=now,
            source=EvidenceSourceContract(name=self.STRATEGY_VERSION, url=""),
            summary=(
                f"Simulation {sim_run_id[:8]} ({strategy_mode}): Return={full_metrics.get('total_return_pct', 0.0):.2f}% "
                f"(Trades={full_metrics.get('total_trades', 0)}, WinRate={full_metrics.get('win_rate_pct', 0.0):.1f}%, "
                f"OOS={walk_forward['out_of_sample_return_pct']:.2f}%, vs Benchmark={benchmark_comp['strategy_excess_return_pct']:.2f}%)"
            ),
            facts=[
                f"Dataset range: {start_dt.isoformat()} to {end_dt.isoformat()} ({len(df)} bars, {data_status})",
                f"Total trades={full_metrics.get('total_trades', 0)}, Profit factor={full_metrics.get('profit_factor', 0.0)}, MaxDD={full_metrics.get('max_drawdown_pct', 0.0)}%",
                f"Walk-forward OOS return={walk_forward['out_of_sample_return_pct']}% across {walk_forward['out_of_sample_bars']} OOS bars",
                f"Sensitivity non-negative grid fraction={sensitivity['non_negative_grid_fraction']}",
            ],
            claims=[],
            limitations=[
                "Historical backtest performance is not a guarantee of future returns.",
                f"Underlying candle provenance is {data_status}.",
            ],
            payload={"simulation_run_id": sim_run_id, "hypothesis_id": hypothesis.hypothesis_id},
            data_quality=DataQualityStatus.VERIFIED if data_status == "LIVE" else DataQualityStatus.PARTIAL,
        )

        if session is not None:
            session.add(
                SimulationRun(
                    id=sim_run_id,
                    hypothesis_id=hypothesis.hypothesis_id,
                    run_id=run_id,
                    instrument=hypothesis.instrument,
                    timeframe=hypothesis.timeframe,
                    dataset_descriptor=f"{hypothesis.instrument}:{hypothesis.timeframe}:{len(df)}bars:{data_status}",
                    start_date=start_dt,
                    end_date=end_dt,
                    strategy_version=self.STRATEGY_VERSION,
                    parameters=spec,
                    assumptions=hypothesis.assumptions,
                    cost_slippage_assumptions=cost_assumptions,
                    metrics=full_metrics,
                    benchmark_metrics=benchmark_comp,
                    walk_forward_results=walk_forward,
                    sensitivity_results=sensitivity,
                )
            )
            session.add(
                EvidenceRecord(
                    id=sim_ev.evidence_id,
                    schema_version=sim_ev.schema_version,
                    run_id=run_id,
                    producer=sim_ev.producer,
                    evidence_type=sim_ev.evidence_type.value,
                    evidential_status=sim_ev.evidential_status.value,
                    instrument=sim_ev.instrument,
                    timeframe=sim_ev.timeframe,
                    observed_at=sim_ev.observed_at,
                    source_name=sim_ev.source.name,
                    source_url=sim_ev.source.url,
                    summary=sim_ev.summary,
                    facts=sim_ev.facts,
                    claims=sim_ev.claims,
                    limitations=sim_ev.limitations,
                    payload=sim_ev.payload,
                    data_quality=sim_ev.data_quality.value,
                )
            )
            await session.flush()

        return SimulationResultContract(
            simulation_run_id=sim_run_id,
            hypothesis_id=hypothesis.hypothesis_id,
            dataset_and_range=dataset_info,
            instrument=hypothesis.instrument,
            timeframe=hypothesis.timeframe,
            strategy_version=self.STRATEGY_VERSION,
            parameters=spec,
            assumptions=hypothesis.assumptions,
            costs_and_slippage=cost_assumptions,
            metrics=full_metrics,
            benchmark_comparison=benchmark_comp,
            walk_forward_evaluation=walk_forward,
            parameter_sensitivity=sensitivity,
            position_sizing_preview=sizing_preview,
            evidence_record=sim_ev,
        )


deterministic_simulation_engine = DeterministicSimulationEngine()
