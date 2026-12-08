"""Verify dashboard results agree with notebook 04, including fit flags."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
from src.experiment import load_experiment
from streamlit.testing.v1 import AppTest

data, meta, forecast, predictions, metrics = load_experiment()
assert len(data) >= 199
assert data.index.equals(pd.date_range(data.index[0], data.index[-1],freq='MS',name='date'))
assert meta['selected_model'] == 'SARIMAX combined'
assert predictions.model.nunique() == 7
assert len(predictions) == 756
assert len(predictions[~predictions.converged]) == 9
for (phase, model, horizon), rows in predictions.groupby(['phase', 'model', 'horizon']):
    score = metrics[(metrics.phase == phase) & (metrics.model == model) & (metrics.horizon == horizon)].iloc[0]
    assert len(rows) == (12 if phase == 'validation' else 24)
    error = rows.estimate - rows.actual
    assert np.isclose(error.abs().mean(), score.MAE)
    assert np.isclose(np.sqrt((error**2).mean()), score.RMSE)
assert len(forecast)==3 and np.isfinite(forecast.estimate).all()
assert pd.Timestamp(meta['forecast_origin'])==data.index[-1]
if not meta.get('updated_at'):
    assert np.allclose(forecast.estimate, [5.944432252407703, 5.811656709475002, 5.82999790861893])

app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=60).run()
assert not app.exception, str(app.exception)
assert any(f'{forecast.estimate.iloc[0]:.2f}%' == m.value for m in app.metric)
for page in ['Historical analysis', 'Economic indicators', 'Relationship analysis', 'Model performance', 'Data explorer', 'Data status', 'Data architecture', 'Overview']:
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception, str(app.exception)
    print('PASS page:', page)
app.sidebar.radio[0].set_value('Model performance').run()
assert any('could not finish reliably' in w.value for w in app.warning)
app.select_slider[0].set_value(3).run()
app.selectbox[0].set_value('SARIMAX exchange').run()
assert not app.exception, str(app.exception)
assert any('could not finish reliably' in w.value for w in app.warning)
next(x for x in app.segmented_control if x.label == 'Evaluation period').set_value('validation').run()
assert not app.exception, str(app.exception)
assert not any('could not finish reliably' in w.value for w in app.warning)
app.sidebar.radio[0].set_value('Overview').run()
next(x for x in app.segmented_control if x.label == 'Quick period').set_value('All history').run()
assert not app.exception, str(app.exception)
assert any(f'{len(data)} observed months' in c.value for c in app.caption)
print('PASS: notebook agreement, metrics recomputation, all pages, horizon/model/phase controls and historical filters.')
