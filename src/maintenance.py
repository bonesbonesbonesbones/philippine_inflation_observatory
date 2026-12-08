"""Read-only review signals; never automatically reselect a model."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def review_status(data, meta, today=None):
    policy = json.loads((ROOT/'config/model_maintenance.json').read_text())
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.now(tz='Asia/Manila').tz_localize(None).normalize()
    anchor = pd.Timestamp(meta.get('model_reviewed_on',policy['policy_started_on']))
    due = anchor + pd.DateOffset(months=policy['annual_review_months'])
    reasons = []
    if today >= due:
        reasons.append('The annual model review is due.')
    diagnostics=meta['production_diagnostics']
    if diagnostics.get('converged') is False:
        reasons.append('The latest model fit did not converge.')
    pvalue=diagnostics.get('ljung_box_p_lag12')
    if pvalue is not None and pvalue < policy['residual_check_threshold']:
        reasons.append('The residual check found a remaining time pattern.')
    # Compare only archived published forecasts with subsequently observed values.
    # Unpublished candidates and duplicate copies of an origin are excluded.
    folders=[ROOT/'artifacts/proposal_simple_experiment']
    report_paths=sorted((ROOT/'data/updates').glob('*/report.json'))
    if report_paths and json.loads(report_paths[-1].read_text(encoding='utf-8'))['status']=='model_failed':
        reasons.append('The latest forecast refresh failed its checks; the last successful results remain active.')
    for report_path in report_paths:
        report=json.loads(report_path.read_text(encoding='utf-8'))
        if report['status']=='published':
            folders.append(report_path.parent/'run')
    records=[]
    for folder in folders:
        historical=json.loads((folder/'model.json').read_text(encoding='utf-8'))
        forecasts=pd.read_csv(folder/'forecast.csv',parse_dates=['target'])
        origin=pd.Timestamp(historical['forecast_origin'])
        for row in forecasts.itertuples():
            actual=data.inflation.get(row.target,float('nan'))
            if row.target>origin and pd.notna(actual):
                records.append({'origin':origin,'target':row.target,'horizon':(row.target.year-origin.year)*12+row.target.month-origin.month,
                                'squared_error':(row.forecast-actual)**2})
    monitoring=[]
    baseline=pd.read_csv(ROOT/'artifacts/proposal_simple_experiment/metrics.csv')
    if records:
        scored=pd.DataFrame(records).drop_duplicates(['origin','target'],keep='last')
        for horizon, group in scored.groupby('horizon'):
            rmse=float(np.sqrt(group.squared_error.mean()))
            reference=baseline[(baseline.phase.str.lower()=='test')&(baseline.model==meta['selected_model'])&(baseline.horizon==horizon)]
            benchmark=float(reference.RMSE.iloc[0]) if len(reference) else None
            enough=len(group)>=policy['minimum_scored_forecasts_per_horizon']
            triggered=enough and benchmark is not None and rmse>benchmark*policy['error_review_multiplier']
            if triggered:
                reasons.append(f'Recent scored {horizon}-month forecast errors exceed the review threshold.')
            monitoring.append({'Horizon (months)':int(horizon),'Scored forecasts':len(group),'Recent RMSE (pp)':rmse,
                               'Original test RMSE (pp)':benchmark,'Review signal':'Review needed' if triggered else 'Below threshold' if enough else 'More observations needed'})
    return {'annual_due':str(due.date()),'policy_started':policy['policy_started_on'],
            'review_needed':bool(reasons),'reasons':reasons,'monitoring':monitoring}
