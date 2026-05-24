"""
Forecasts future price trajectory.
Primary engine: Facebook Prophet (handles seasonality and trend changes well).
Fallback: simple linear regression when Prophet is unavailable or data is thin.

Returns (forecast_df, spike_predicted) where spike_predicted=True means
the model expects a >5% price increase within the configured FORECAST_DAYS window.
"""
import warnings
from typing import Optional, Tuple

import numpy as np
import pandas as pd

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config

_SPIKE_PCT_THRESHOLD = 5.0  # % increase over FORECAST_DAYS to call a spike


def forecast_price(
    df: pd.DataFrame,
) -> Optional[Tuple[pd.DataFrame, bool]]:
    """
    Returns (forecast_df, spike_predicted) or None if data is insufficient.
    forecast_df has columns [ds, yhat, yhat_lower, yhat_upper].
    """
    if df.empty or len(df) < 10:
        return None

    try:
        return _prophet_forecast(df)
    except ImportError:
        return _linear_forecast(df)
    except Exception as exc:
        print(f"  [forecast] Prophet failed ({exc}), falling back to linear.")
        return _linear_forecast(df)


def _prophet_forecast(df: pd.DataFrame) -> Tuple[pd.DataFrame, bool]:
    from prophet import Prophet  # noqa: PLC0415

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = Prophet(
            yearly_seasonality=False,
            weekly_seasonality=True,
            daily_seasonality=False,
            changepoint_prior_scale=0.1,
        )
        model.fit(df[["ds", "y"]])
        future   = model.make_future_dataframe(periods=config.FORECAST_DAYS)
        forecast = model.predict(future)

    current     = float(df["y"].iloc[-1])
    future_mean = float(forecast[forecast["ds"] > df["ds"].max()]["yhat"].mean())
    pct_change  = ((future_mean - current) / current) * 100 if current else 0

    spike_predicted = pct_change > _SPIKE_PCT_THRESHOLD
    return forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]], spike_predicted


def _linear_forecast(df: pd.DataFrame) -> Tuple[pd.DataFrame, bool]:
    df = df.sort_values("ds").copy()
    x  = np.arange(len(df), dtype=float)
    y  = df["y"].values.astype(float)

    coeffs = np.polyfit(x, y, 1)
    future_x     = len(df) + config.FORECAST_DAYS
    future_price = float(np.polyval(coeffs, future_x))
    current      = float(y[-1])
    pct_change   = ((future_price - current) / current) * 100 if current else 0

    spike_predicted = pct_change > _SPIKE_PCT_THRESHOLD
    forecast = pd.DataFrame({"ds": [df["ds"].max()], "yhat": [future_price],
                              "yhat_lower": [future_price], "yhat_upper": [future_price]})
    return forecast, spike_predicted
