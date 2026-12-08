# Philippine Inflation Observatory

A local academic prototype based on the supplied project proposal. The Streamlit dashboard uses the proposal-aligned simple experiment in notebook 04. Earlier notebooks and the normalized SQL database remain available for reference.

The repository includes the November 2026 public data snapshot, source downloads and attribution in `data/snapshots/2026-11-01/`, executed notebook 06 and its results. A fresh checkout uses `artifacts/public_release/` for updated history and forecasts; a newer successful local update takes precedence. Original model evaluation remains fixed to notebook 04.

Model performance presents average percentage error (MAPE) for public readers: average absolute prediction error divided by absolute observed inflation, multiplied by 100. Zero observed inflation months are excluded from this percentage calculation and explicitly counted; original MAE/RMSE scores retain all evaluation targets and their original units in technical details. The baseline comparison uses the same MAPE measure. Percentage error is not an accuracy percentage and does not change notebook 04's original model selection.

## Run

Use Python 3.12. Create a virtual environment and install `requirements.txt`. Open `notebooks/04_proposal_simple_experiment.ipynb` and run all cells. Cleaning, preparation, SARIMA/SARIMAX fitting, validation, testing, plots and app exports are in this notebook.

Launch the dashboard with `python -m streamlit run app.py`. It reads `artifacts/proposal_simple_experiment/`: prepared data, predictions, metrics, forecast, policy review and model metadata. It never trains models during page navigation. Run `python tools/run_notebooks.py 04_proposal_simple_experiment.ipynb` to regenerate the active experiment and retain executed outputs. The data architecture page labels the old database counts as legacy records.

`start.ps1` uses the project's `.venv` environment. Launch with PowerShell: `./start.ps1`. To regenerate notebook 04 outputs: `./start.ps1 -Train`.

On a new checkout, run `python -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Start the dashboard with `.\.venv\Scripts\python.exe -m streamlit run app.py`. Running `python app.py` directly does not start the Streamlit dashboard. In VS Code, select `.venv` as the interpreter and use the **Run dashboard** debug configuration.

## Data and modeling contract

The dashboard also includes DengueAware-inspired historical filters, year comparisons, and a Relationship analysis page with Pearson/Spearman correlations, 0–12 month indicator lags, scatter plots, pair counts, and filtered downloads. History, forecasts, indicators, relationships and performance include narrative interpretation. See [relationship-analysis.md](docs/relationship-analysis.md) for the descriptive analysis definitions and limitations. Historical filters do not retrain models or alter fixed evaluation periods.

Read [data-model.md](docs/data-model.md) for the ERD, grain, keys, relationships, feature timing and validation design. The schema in `database/schema.sql` is executable SQLite. SQLite supports this local prototype; migration to the proposal's MySQL environment is not yet implemented.

Primary sample: January 2010–July 2026, 199 monthly rows before growth transforms and lags; the common modeling sample contains 182 rows starting June 2011. The app uses this same history without mixing in later observations from older exports. DCS M3 is the primary money-supply source. `ms.xls` covers December 1986–December 2005 and is excluded from the primary period. No unemployment dataset was supplied.

The source files were supplied by the user; their content has not been independently authenticated. Original publication dates and historical data vintages are absent. Backtests are retrospective with a documented assumed two-month availability delay and five-month target-relative predictor lag. Do not describe them as verified real-time accuracy. Policy text extraction, policy-regime changes, effective dates, M3 revisions, full predictor stability analysis, and SUS user testing still require research review.

Validation (August 2023–July 2024) selects among seven simple models using mean RMSE over horizons 1–3, allowing only models whose validation fits all converged. The selected model is SARIMAX combined. Test results cover August 2024–July 2026; these periods have already been inspected during development. Each horizon/model shares target months; expanding refits use only inflation observed through each origin. Test scores include flagged nonconverged predictions for matched dates and are provisional. The July 2026 final fit converged but residual autocorrelation remains. Saved August–October 2026 forecasts are fixed-origin estimates, not current forecasts. Model-generated conditional intervals are not guarantees. Outputs are experimental analytical estimates, not official PSA/BSP forecasts.

## Updating PSA and BSP data

The public **Data status** page is read-only. It shows active observation coverage, forecast origin, last successful publication, and the exact older indicator months needed for each forecast target. It exposes no source-check, retrain or publish controls. Maintainers use `tools/update_data.py` to check and publish updates. The script downloads national all-items year-on-year inflation from PSA OpenSTAT's current 2018-based table (`2018NEW/0012M4ACP23.px`), BSP monthly-average peso/dollar rates, BSP M3 levels, and BSP policy decisions. The user's PSA `0012M4ACP22.px` link contains CPI levels; the adjoining `0012M4ACP23.px` table supplies the required inflation rates.

Maintainers review the staged change report and publish its update ID through the command line. Notebook `05_refresh_forecast.ipynb` refits notebook 04's selected model with the validated history; it does not redo model selection or rewrite the original validation/test scores. Both notebooks retain plots and executed outputs. Current incomplete-month observations are excluded. Missing current money supply remains blank; publication requires continuous inflation history, complete training lags and all three forecast input months.

Downloads, SHA-256 hashes, timestamps, change reports, failed checks, notebook logs and successful runs remain under `data/updates/`. A small atomic pointer in `artifacts/active_update.json` selects a complete successful run. Failed downloads, invalid source formats or a failed/nonconverged final fit leave the previous run active. These machine-local update files are excluded from Git. Older source coverage retains the existing series and is explicitly flagged. Residual autocorrelation is reported as a limitation even when the fit converges. Policy decisions carry forward only after retrieving the full feed successfully; source dates are converted to Philippine time.

For a command-line check: `.\.venv\Scripts\python.exe tools/update_data.py`. It stages a preview without publication. After reviewing the report, run `.\.venv\Scripts\python.exe tools/update_data.py --publish UPDATE_ID`. Publication uses a local process lock; simultaneous updates are rejected. No recurring task is installed, and opening the app does not download or fit anything.

For automatic validation, refitting and publication in one maintenance run: `.\.venv\Scripts\python.exe tools/update_data.py --auto`. Unchanged data skips refitting. Failed validation or fitting retains the current published run. The script writes `data/updates/maintenance_status.json` with annual review and diagnostic/error signals. This command runs once; no background schedule is installed.

The maintenance policy in `config/model_maintenance.json` starts its annual review cycle on 8 December 2026 (first annual deadline: 8 December 2027). This is the policy adoption date, not a completed statistical review. Residual autocorrelation or a failed refresh triggers earlier review. Once at least six archived forecasts at a given horizon can be scored, RMSE above 1.5 times the frozen original test RMSE also flags review. These are operational thresholds, not significance tests. A review signal never silently changes model selection. Original saved forecasts are retrospective research outputs; monitoring does not establish audited real-time accuracy.

`python tools/check_updates.py` checks source definitions, duplicate months, policy date handling, unknown policy decisions, download/model failure retention, and relationship insights without network access.

## Prototype checks

`python tools/check_app_experiment.py` checks agreement with the active forecast and notebook 04 evaluation, recomputes all MAE/RMSE scores, checks fit flags and forecast dates, and tests all eight dashboard pages plus model, horizon, phase and history controls. `tools/check_project.py` checks the earlier database experiment; its assertions describe those older exports. Notebooks retain executed outputs for review.
