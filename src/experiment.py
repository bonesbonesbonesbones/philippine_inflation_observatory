"""Read notebook 04 exports without fitting models in the dashboard."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / 'artifacts/proposal_simple_experiment'
FILES = ('prepared_data.csv', 'predictions.csv', 'metrics.csv', 'forecast.csv',
         'policy_review.csv', 'model.json')


def load_experiment():
    from src.updates import active_folder
    active = active_folder()
    data = pd.read_csv(active / 'prepared_data.csv', parse_dates=['date']).set_index('date')
    meta = json.loads((active / 'model.json').read_text())
    forecast = pd.read_csv(active / 'forecast.csv', parse_dates=['target']).rename(columns={'forecast': 'estimate'})
    for column in ('lower_95', 'upper_95'):
        if column not in forecast:
            forecast[column] = float('nan')
    backtest = pd.read_csv(EXPERIMENT / 'predictions.csv', parse_dates=['origin', 'target']).rename(columns={'predicted': 'estimate'})
    metrics = pd.read_csv(EXPERIMENT / 'metrics.csv')
    for frame in (backtest, metrics):
        frame['phase'] = frame.phase.str.lower()
    origin = data.index[-1]
    assert origin == pd.Timestamp(meta['forecast_origin'])
    assert (forecast.target == pd.date_range(origin + pd.offsets.MonthBegin(), periods=3, freq='MS')).all()
    assert backtest.converged.isin([True, False]).all()
    assert (backtest.target == backtest.apply(lambda r: r.origin + pd.DateOffset(months=int(r.horizon)), axis=1)).all()
    validation = backtest[backtest.phase == 'validation']
    eligible = validation.groupby('model').converged.all()
    scores = metrics[metrics.phase == 'validation'].groupby('model').RMSE.mean()
    assert scores[eligible[eligible].index].sort_values().index[0] == meta['selected_model']
    return data, meta, forecast, backtest, metrics
