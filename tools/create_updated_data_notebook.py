"""Create a reproducible, separate notebook for the November 2026 snapshot."""
from pathlib import Path
import json
import shutil
import nbformat as nb
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
pointer_path=ROOT/'artifacts/active_update.json'
pointer=json.loads(pointer_path.read_text()) if pointer_path.exists() else {'folder':'artifacts/public_release'}
active=ROOT/pointer['folder']
snapshot=ROOT/'data/snapshots/2026-11-01'
snapshot.mkdir(parents=True,exist_ok=True)
frame=pd.read_csv(active/'prepared_data.csv')
frame[['date','inflation','exchange_rate','policy_rate','m3']].to_csv(snapshot/'monthly_source_observations.csv',index=False)
for source,destination in [(active.parent/'report.json',snapshot/'sources.json'),
                           (active.parent/'changes.csv',snapshot/'source_changes.csv'),
                           (ROOT/'artifacts/proposal_simple_experiment/metrics.csv',snapshot/'original_evaluation.csv')]:
    if source.exists():
        shutil.copy2(source,destination)
    elif not destination.exists():
        raise FileNotFoundError(f'Required snapshot provenance file is missing: {destination}')
original=nb.read(ROOT/'notebooks/05_refresh_forecast.ipynb',4)
cells=[]
def md(text):cells.append(nb.v4.new_markdown_cell(text))
def code(text):cells.append(nb.v4.new_code_cell(text.strip()))
md('''# Updated data: preparation and forecasting

This separate experiment uses the **8 December 2026 source snapshot**, with national inflation and exchange rate through **November 2026**, money supply through **September 2026**, and policy decisions carried forward through November. It keeps notebook 04 unchanged.

The input is a saved copy of the validated monthly source observations, not an automatic download. Source-file extraction happened in the update workflow. This notebook shows the monthly-data checks, new preparation, model fitting, results and plots. It runs without the update workflow's environment variables and does not publish to the app.

**Data sources:** Philippine Statistics Authority (PSA) and Bangko Sentral ng Pilipinas (BSP). Forecasts are academic research estimates, not official forecasts. Publication histories and policy effective dates remain research limitations.''')
md('## A. Data cleaning\n### A1. Load the saved monthly observations')
code('''from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display, Markdown
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.stats.diagnostic import acorr_ljungbox

ROOT = Path.cwd() if (Path.cwd() / "data/snapshots").exists() else Path.cwd().parent
SNAPSHOT = ROOT / "data/snapshots/2026-11-01"
OUT = ROOT / "artifacts/updated_data_experiment"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.figsize": (11, 4), "axes.grid": True, "grid.alpha": .2})
raw = pd.read_csv(SNAPSHOT / "monthly_source_observations.csv")
source_report = json.loads((SNAPSHOT / "sources.json").read_text())
display(raw.head(), raw.tail())
display(pd.DataFrame(source_report["sources"])[["indicator", "latest_month", "url", "sha256"]])
print("Source check:", source_report["checked_at"])
''')
md('### A2. Check dates, values, duplicates and missing observations\nOne row represents one national calendar month. Do not fill missing economic values with zero. The two trailing money supply blanks reflect its publication coverage.')
code('''data = raw.copy()
data["date"] = pd.to_datetime(data["date"], errors="raise")
assert data["date"].eq(data["date"].dt.to_period("M").dt.to_timestamp()).all()
assert not data["date"].duplicated().any(), "Review duplicate months"
fields = ["inflation", "exchange_rate", "policy_rate", "m3"]
for column in fields:
    data[column] = pd.to_numeric(data[column], errors="raise")
    assert np.isfinite(data[column].dropna()).all()
data = data.sort_values("date").set_index("date")
calendar = pd.date_range("2010-01-01", "2026-11-01", freq="MS", name="date")
assert data.index.equals(calendar), "Review missing calendar months"
assert data[["inflation", "exchange_rate", "policy_rate"]].notna().all().all()
assert data["exchange_rate"].gt(0).all() and data["m3"].dropna().gt(0).all()
assert data["m3"].loc[:"2026-09-01"].notna().all()
assert data["m3"].loc["2026-10-01":].isna().all()
display(data.isna().sum().rename("Missing observations").to_frame())
print("Passed:", len(data), "continuous monthly rows; money supply remains unavailable for October and November.")
''')
md('### A3. Review what changed from the July experiment\nThe update added August–November observations where released and revised the July money supply level. Source revisions are recorded rather than hidden.')
code('''changes = pd.read_csv(SNAPSHOT / "source_changes.csv")
display(changes)
print(changes["change"].value_counts())
''')
md('## B. Data preparation\n### B1. Calculate annual money supply growth and earlier-month inputs\nAnnual growth compares money supply with its value 12 months earlier. A five-month lag aligns each indicator with an earlier source month. This retains the proposal experiment’s assumed two-month publication delay for forecasts up to three months ahead.')
code('''data["m3_growth"] = data["m3"].pct_change(12, fill_method=None) * 100
inputs = ["exchange_rate", "policy_rate", "m3_growth"]
lag_columns = ["exchange_lag5", "policy_lag5", "m3_growth_lag5"]
data[lag_columns] = data[inputs].shift(5)
model_data = data.dropna(subset=["inflation"] + lag_columns).copy()
assert len(model_data) == 186
assert model_data.index.equals(pd.date_range("2011-06-01", "2026-11-01", freq="MS", name="date"))
display(model_data[["inflation"] + lag_columns].head(), model_data[["inflation"] + lag_columns].tail())
print("Prepared:", len(data), "source rows and", len(model_data), "usable model rows.")
print("Missing current money supply does not remove a row when its required older inputs are available.")
data.to_csv(OUT / "prepared_data.csv")
''')
md('### B2. Inspect the updated history\nEach indicator has its own units and vertical scale. Gaps remain visible.')
code('''labels = {"inflation": "Headline inflation (%)", "exchange_rate": "Exchange rate (PHP per US dollar)",
          "policy_rate": "Central bank policy interest rate (%)", "m3": "Money supply (million PHP)"}
fig, axes = plt.subplots(2, 2, figsize=(12, 7))
for axis, column in zip(axes.flat, labels):
    axis.plot(data.index, data[column], color="black", linewidth=1.5)
    axis.axvline(pd.Timestamp("2026-07-01"), color="gray", linestyle=":", label="Original forecast origin")
    axis.set_title(labels[column])
    axis.set_xlabel("Month")
    axis.legend(fontsize=8)
fig.tight_layout()
fig.savefig(OUT / "01_updated_history.png")
plt.show()
plt.close(fig)
''')
md('## C. Modeling\n### C1. Keep the earlier model selection\nNotebook 04 selected the combined SARIMAX using its original validation period. We refit that same model on the updated history. SARIMA is shown as a forecast comparison; this is not a new selection contest. Model settings remain (1,0,0) and seasonal (1,0,0,12).')
code(original.cells[3].source)
code('''selected_model = "SARIMAX combined"
display(pd.DataFrame({"Model": ["SARIMA", selected_model],
                      "Inputs": ["Historical inflation", "Historical inflation plus earlier exchange rate, policy rate and annual money supply growth"]}))
''')
md('### C2. Check which observations each forecast uses\nThe November 2026 origin produces December 2026–February 2027 targets. These use July, August and September indicator months. Source availability is checked before fitting.')
code('''origin = model_data.index[-1]
future_dates = pd.date_range(origin + pd.offsets.MonthBegin(), periods=3, freq="MS")
source_dates = future_dates - pd.DateOffset(months=5)
assert (source_dates <= origin - pd.DateOffset(months=2)).all()
future_x = pd.DataFrame(data.loc[source_dates, inputs].to_numpy(), index=future_dates, columns=lag_columns)
assert future_x.notna().all().all()
timing = future_x.copy()
timing.insert(0, "Indicator month", source_dates)
timing.index.name = "Forecast month"
display(timing)
''')
md('### C3. Fit the selected model, produce intervals and check residuals\nA fit that does not converge stops the notebook. A residual pattern is reported as a limitation rather than treated as a passed check.')
code(original.cells[5].source)
md('### C4. Compare the two model forecasts\nThe future actual observations are not available in this snapshot, so this table cannot establish which forecast is more accurate.')
code('''sarima_values, sarima_fit = make_forecast("SARIMA", model_data, future_x)
assert sarima_fit.mle_retvals["converged"], "SARIMA comparison fit did not converge"
comparison = forecast_table.rename(columns={"forecast": "SARIMAX combined"}).copy()
comparison["SARIMA"] = sarima_values
display(comparison)
comparison.to_csv(OUT / "forecast_comparison.csv", index=False)
fig, axis = plt.subplots(figsize=(11, 4))
axis.plot(data.index[-18:], data["inflation"].iloc[-18:], color="black", label="Observed inflation")
axis.plot([origin, *future_dates], [data.loc[origin, "inflation"], *values], "k--o", label="Selected SARIMAX")
axis.plot([origin, *future_dates], [data.loc[origin, "inflation"], *sarima_values], color="gray", linestyle=":", marker="s", label="SARIMA comparison")
axis.fill_between(future_dates, forecast_table["lower_95"], forecast_table["upper_95"], color="silver", alpha=.4, label="SARIMAX conditional 95% interval")
axis.axvline(origin, color="gray", linestyle=":")
axis.set_ylabel("Inflation (%)")
axis.set_xlabel("Month")
axis.set_title("Updated three-month forecast")
axis.legend()
fig.tight_layout()
fig.savefig(OUT / "02_updated_forecast.png")
plt.show()
plt.close(fig)
''')
md('## D. Results and interpretation\nThe table below reports the updated forecast, while the earlier experiment’s evaluation is retained separately as historical evidence. New forecast accuracy can only be measured once future actuals are supplied.')
code('''latest = data.loc[origin, "inflation"]
sentences = [f"The model uses observations through {origin:%B %Y}, when inflation was {latest:.1f}%."]
for row in forecast_table.itertuples():
    sentences.append(f"For {row.target:%B %Y}, the estimate is {row.forecast:.2f}% (conditional 95% interval {row.lower_95:.2f}% to {row.upper_95:.2f}%).")
sentences.append(f"The last forecast differs from the origin by {values[-1] - latest:+.2f} percentage points.")
pvalue = float(residual_check["lb_pvalue"].iloc[0])
sentences.append("The fit converged, but a remaining time pattern in its errors requires review." if pvalue < .05 else "The selected residual check found no pattern at lag 12; this does not establish full model adequacy.")
sentences.append("The intervals are model-based and do not cover all data revision or parameter uncertainty. These are research estimates, not official government forecasts.")
display(Markdown("\\n\\n".join(sentences)))
reference = pd.read_csv(SNAPSHOT / "original_evaluation.csv")
display(reference[(reference["phase"] == "Test") & reference["model"].isin(["Naive", "SARIMA", selected_model])])
print("Reference only: notebook 04 test period August 2024–July 2026, original data vintage. These are not new test scores.")
summary = {"snapshot": "2026-11-01", "source_checked_at": source_report["checked_at"],
           "forecast_origin": str(origin.date()), "selected_model": selected_model,
           "source_rows": len(data), "model_rows": len(model_data),
           "final_fit_converged": bool(final_fit.mle_retvals["converged"]),
           "ljung_box_p_lag12": pvalue}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
''')
notebook=nb.v4.new_notebook(cells=cells,metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'}})
nb.write(notebook,ROOT/'notebooks/06_updated_data_experiment.ipynb')
print('Created notebook 06 and its independent monthly snapshot.')
