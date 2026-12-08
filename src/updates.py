"""PSA/BSP retrieval, staged validation and atomic publication of notebook runs."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
UPDATES = ROOT / 'data/updates'
BASE = ROOT / 'artifacts/proposal_simple_experiment'
POINTER = ROOT / 'artifacts/active_update.json'
SERIES = ['inflation', 'exchange_rate', 'policy_rate', 'm3']
SOURCES = {
    'inflation': 'https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/2M/PI/CPI/2018NEW/0012M4ACP23.px',
    'exchange_rate': 'https://www.bsp.gov.ph/statistics/external/pesodollar.xlsx',
    'm3': 'https://www.bsp.gov.ph/Statistics/Financial%20System%20Accounts/dcs_srf.xlsx',
    'policy_rate': "https://www.bsp.gov.ph/_api/web/lists/getByTitle('Monetary%20Policy%20Decisions')/items?$select=Date,Desc&$orderby=Date%20desc&$top=5000",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temporary, path)


def fetch(url, payload=None):
    host = urlparse(url).hostname
    if host not in ('www.bsp.gov.ph', 'openstat.psa.gov.ph'):
        raise ValueError('Only the configured official PSA and BSP hosts are allowed.')
    headers = {'Accept': 'application/json;odata=nometadata'}
    method = requests.post if payload is not None else requests.get
    kwargs = {'json': payload} if payload is not None else {}
    with method(url, headers=headers, timeout=30, stream=True, **kwargs) as response:
        response.raise_for_status()
        if urlparse(response.url).hostname not in ('www.bsp.gov.ph', 'openstat.psa.gov.ph'):
            raise ValueError('Unexpected source redirect.')
        chunks = []
        size = 0
        for chunk in response.iter_content(65536):
            size += len(chunk)
            if size > 20_000_000:
                raise ValueError('Source exceeds the 20 MB download limit.')
            chunks.append(chunk)
        content = b''.join(chunks)
    if len(content) > 20_000_000:
        raise ValueError('Source exceeds the 20 MB download limit.')
    return content


def json_bytes(content):
    return json.loads(content.decode('utf-8-sig'))


def psa_query(metadata):
    if 'year-on-year' not in metadata['title'].lower() or '2018=100' not in metadata['title']:
        raise ValueError('PSA inflation definition or base year changed; review the table.')
    query = []
    for variable in metadata['variables']:
        code = variable['code']
        choices = dict(zip(variable['valueTexts'], variable['values']))
        if code == 'Geolocation':
            selected = [choices['PHILIPPINES']]
        elif code == 'Commodity Description':
            selected = [choices['0 - ALL ITEMS']]
        elif code in ('Year', 'Period'):
            selected = [v for t, v in choices.items() if t != 'Ave']
        else:
            raise ValueError(f'Unexpected PSA dimension: {code}')
        query.append({'code': code, 'selection': {'filter': 'item', 'values': selected}})
    return {'query': query, 'response': {'format': 'json'}}


def parse_inflation(content, metadata):
    result = json_bytes(content)
    codes = [column['code'] for column in result['columns'] if column['type'] != 'c']
    variables = {v['code']: dict(zip(v['values'], v['valueTexts'])) for v in metadata['variables']}
    values = []
    for row in result['data']:
        key = dict(zip(codes, row['key']))
        year = variables['Year'][key['Year']]
        month = variables['Period'][key['Period']]
        date = pd.to_datetime(f'{year} {month}', format='%Y %b')
        value = pd.to_numeric(row['values'][0], errors='coerce')
        if pd.notna(value):
            values.append((date, value))
    return pd.Series([v for _, v in values], index=[d for d, _ in values], name='inflation')


def parse_exchange(content):
    import calendar
    sheet = pd.read_excel(BytesIO(content), sheet_name='monthly', header=None)
    # Refuse changed semantics instead of silently switching to end-of-period.
    if 'Average' not in sheet.iloc[:10, 3].astype(str).tolist():
        raise ValueError('Exchange-rate Average column changed.')
    frame = sheet.iloc[:, [1, 2, 3]].copy()
    frame.columns = ['year', 'month', 'value']
    frame['year'] = pd.to_numeric(frame.year, errors='coerce').ffill()
    frame['month'] = frame.month.astype(str).str.strip().map({m: i for i, m in enumerate(calendar.month_name) if m})
    frame['value'] = pd.to_numeric(frame.value, errors='coerce')
    frame = frame.dropna()
    dates = pd.to_datetime(dict(year=frame.year.astype(int), month=frame.month.astype(int), day=1))
    return pd.Series(frame.value.to_numpy(), index=dates, name='exchange_rate')


def parse_money(content):
    sheet = pd.read_excel(BytesIO(content), header=None)
    if 'M3 (M2' not in str(sheet.iloc[24, 2]):
        raise ValueError('Money supply M3 row changed; review the workbook.')
    values = []
    for label, value in zip(sheet.iloc[4], sheet.iloc[24]):
        number = pd.to_numeric(value, errors='coerce')
        if pd.isna(number):
            continue
        if isinstance(label, (datetime, pd.Timestamp)):
            date = pd.Timestamp(label)
        elif re.match(r'^[A-Za-z]{3}-\d{2}', str(label)):
            date = pd.to_datetime(str(label)[:6], format='%b-%y')
        else:
            continue
        values.append((date, number))
    return pd.Series([v for _, v in values], index=[d for d, _ in values], name='m3')


def parse_policy(content, completed_month):
    import html
    payload = json_bytes(content)
    if payload.get('odata.nextLink') or payload.get('@odata.nextLink'):
        raise ValueError('Policy response is paginated; review adapter before using it.')
    rows, review = [], []
    for row in payload['value']:
        # SharePoint dates are UTC; convert to the actual Philippine calendar date.
        date = pd.Timestamp(row['Date']).tz_convert('Asia/Manila').tz_localize(None)
        text = html.unescape(re.sub('<[^>]+>', ' ', row.get('Desc') or ''))
        head = text.split('percent')[0]
        match = re.search(r'(?:at|to)\s+(\d+(?:\.\d+)?)\s*$', head)
        if match:
            rows.append((date, float(match.group(1))))
        else:
            review.append({'date': str(date.date()), 'description': text})
    # A missed new decision could invalidate carrying forward an earlier rate.
    if any(pd.Timestamp(r['date']) >= pd.Timestamp('2026-07-01') for r in review):
        raise ValueError('Recent policy decisions could not be parsed; review required.')
    frame = pd.DataFrame(rows, columns=['date', 'policy_rate']).sort_values('date')
    frame['date'] = frame.date.dt.to_period('M').dt.to_timestamp()
    decisions = frame.groupby('date').policy_rate.last()
    calendar = pd.date_range(decisions.index.min(), completed_month, freq='MS')
    # Only decision rates carry forward, following a successful full feed retrieval.
    series = decisions.reindex(decisions.index.union(calendar)).sort_index().ffill().reindex(calendar)
    return series.rename('policy_rate'), review


def validate_series(series, column, completed_month):
    series = series.sort_index()
    series.index = pd.DatetimeIndex(series.index).to_period('M').to_timestamp()
    if series.empty or not series.index.is_unique or not np.isfinite(series).all():
        raise ValueError(f'Empty, duplicate or invalid {column} values.')
    series = series.loc['2010-01-01':completed_month]
    if series.empty:
        raise ValueError(f'No usable {column} observations.')
    if column in ('exchange_rate', 'm3') and not series.gt(0).all():
        raise ValueError(f'{column} must be positive.')
    return series


@contextmanager
def update_lock():
    UPDATES.mkdir(parents=True, exist_ok=True)
    path = UPDATES / 'update.lock'
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError('Another update is running. Try again when it finishes.') from None
    os.close(descriptor)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def active_folder():
    if not POINTER.exists():
        release = ROOT / 'artifacts/public_release'
        return release if (release / 'model.json').exists() else BASE
    pointer = json.loads(POINTER.read_text(encoding='utf-8'))
    folder = (ROOT / pointer['folder']).resolve()
    if not folder.is_relative_to(UPDATES.resolve()) or not folder.is_dir():
        raise ValueError('Invalid active update pointer.')
    return folder


def check_sources(fetcher=fetch):
    with update_lock():
        return _check_sources(fetcher)


def _check_sources(fetcher):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder = UPDATES / stamp
    folder.mkdir(parents=True)
    baseline = pd.read_csv(active_folder() / 'prepared_data.csv', parse_dates=['date']).set_index('date')[SERIES]
    completed = pd.Timestamp(datetime.now(ZoneInfo('Asia/Manila')).date()).to_period('M').to_timestamp() - pd.offsets.MonthBegin()
    report = {'id': stamp, 'checked_at': now(), 'status': 'checking', 'sources': [],
              'base_hash': sha256((active_folder() / 'prepared_data.csv').read_bytes()).hexdigest()}
    series, changes, reviews = {}, [], []
    for column, url in SOURCES.items():
        info = {'indicator': column, 'url': url}
        try:
            if column == 'inflation':
                metadata = json_bytes(fetcher(url))
                write_json(folder / 'inflation_metadata.json', metadata)
                content = fetcher(url, psa_query(metadata))
                value = parse_inflation(content, metadata)
            else:
                content = fetcher(url)
                if column == 'policy_rate':
                    value, reviews = parse_policy(content, completed)
                else:
                    value = (parse_exchange if column == 'exchange_rate' else parse_money)(content)
            (folder / f'{column}.download').write_bytes(content)
            value = validate_series(value, column, completed)
            info.update(status='ok', latest_month=str(value.index.max().date()), sha256=sha256(content).hexdigest())
            if value.index.max() < baseline[column].last_valid_index():
                info['status'] = 'older source — retained existing series'
                series[column] = baseline[column].dropna()
            else:
                old = baseline[column]
                for date, number in value.items():
                    previous = old.get(date, float('nan'))
                    if pd.isna(previous) or not np.isclose(previous, number, rtol=0, atol=1e-8):
                        changes.append({'date': str(date.date()), 'indicator': column,
                                        'old': None if pd.isna(previous) else float(previous), 'new': float(number),
                                        'change': 'added' if pd.isna(previous) else 'revised'})
                # No silent hole filling within the fetched source's coverage.
                calendar = pd.date_range(value.index.min(), value.index.max(), freq='MS')
                if value.reindex(calendar).isna().any():
                    raise ValueError('Missing months inside the published series.')
                series[column] = value.combine_first(old)
        except Exception as exc:
            info.update(status='failed', error=str(exc))
        report['sources'].append(info)
    pd.DataFrame(changes, columns=['date','indicator','old','new','change']).to_csv(folder / 'changes.csv', index=False)
    pd.DataFrame(reviews, columns=['date','description']).to_csv(folder / 'policy_review.csv', index=False)
    if any(s['status'] == 'failed' for s in report['sources']):
        report.update(status='failed', message='At least one source failed. Existing dashboard results were retained.')
    else:
        candidate = pd.concat(series.values(), axis=1).sort_index().asfreq('MS')
        end = candidate.inflation.last_valid_index()
        candidate = candidate.loc['2010-01-01':end]
        candidate.index.name = 'date'
        if candidate.empty or candidate.inflation.isna().any():
            report.update(status='failed', message='Incomplete calendar; existing results were retained.')
        else:
            candidate['m3_growth'] = candidate.m3.pct_change(12, fill_method=None) * 100
            candidate[['exchange_lag5','policy_lag5','m3_growth_lag5']] = candidate[['exchange_rate','policy_rate','m3_growth']].shift(5)
            required = ['inflation','exchange_lag5','policy_lag5','m3_growth_lag5']
            model = candidate[required].dropna()
            targets = pd.date_range(end + pd.offsets.MonthBegin(), periods=3, freq='MS')
            future_inputs = candidate.reindex(targets - pd.DateOffset(months=5))[['exchange_rate','policy_rate','m3_growth']]
            if model.empty or model.index[-1] != end or not model.index.equals(pd.date_range(model.index[0], end, freq='MS',name='date')) or future_inputs.isna().any().any():
                report.update(status='failed', message='Required lagged inputs are incomplete for the latest inflation month. Existing results retained.')
                write_json(folder / 'report.json', report)
                return report
            candidate.to_csv(folder / 'prepared_data.csv')
            report.update(status='ready' if changes else 'unchanged', origin=str(end.date()), changes=len(changes),
                          message='Review the proposed changes before running and publishing the forecast.' if changes else 'No changed observations. Existing results retained.')
    write_json(folder / 'report.json', report)
    return report


def latest_report():
    reports = sorted(UPDATES.glob('*/report.json'))
    return json.loads(reports[-1].read_text(encoding='utf-8')) if reports else None


def publish_update(update_id):
    with update_lock():
        folder = UPDATES / update_id
        if not re.fullmatch(r'\d{8}T\d{12}Z', update_id):
            raise ValueError('Invalid update identifier.')
        report = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
        if report['status'] not in ('ready', 'model_failed'):
            raise ValueError('No validated changes ready for publication.')
        if sha256((active_folder() / 'prepared_data.csv').read_bytes()).hexdigest() != report['base_hash']:
            raise ValueError('Active data changed after this preview. Check sources again.')
        output = folder / 'run'
        output.mkdir(exist_ok=True)
        for name in ['prepared_data.csv', 'policy_review.csv']:
            shutil.copy2(folder / name, output / name)
        environment = os.environ.copy()
        environment['INFLATION_UPDATE_DIR'] = str(output.resolve())
        environment['PYTHONIOENCODING'] = 'utf-8'
        python = ROOT / '.venv/Scripts/python.exe'
        python = str(python if python.exists() else sys.executable)
        report['status'] = 'running'
        write_json(folder / 'report.json', report)
        try:
            with (folder / 'run.log').open('w', encoding='utf-8') as log:
                subprocess.run([python, str(ROOT/'tools/run_notebooks.py'), '05_refresh_forecast.ipynb'],
                               cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=600, check=True)
            forecast = pd.read_csv(output / 'forecast.csv')
            meta = json.loads((output / 'model.json').read_text())
            if len(forecast) != 3 or not np.isfinite(forecast[['forecast','lower_95','upper_95']]).all().all():
                raise ValueError('Forecast validation failed.')
            expected = pd.date_range(pd.Timestamp(report['origin']) + pd.offsets.MonthBegin(), periods=3, freq='MS')
            if not pd.DatetimeIndex(pd.to_datetime(forecast.target)).equals(expected):
                raise ValueError('Forecast target dates do not match the validated origin.')
            if meta['forecast_origin'] != report['origin']:
                raise ValueError('Forecast metadata origin mismatch.')
            if not ((forecast.lower_95 <= forecast['forecast']) & (forecast['forecast'] <= forecast.upper_95)).all():
                raise ValueError('Forecast interval ordering is invalid.')
            if meta['production_diagnostics']['converged'] is not True:
                raise ValueError('Final fit did not converge.')
            meta['updated_at'] = now()
            write_json(output / 'model.json', meta)
            report.update(status='published', published_at=now(), message='Validated data and new forecast published. Original evaluation results retained.')
            write_json(folder / 'report.json', report)
            # One small atomic pointer switches the app to the complete immutable run.
            write_json(POINTER, {'folder': output.relative_to(ROOT).as_posix(), 'updated_at': report['published_at']})
        except Exception as exc:
            report.update(status='model_failed', message=f'Forecast failed; previous dashboard results retained. {exc}')
            write_json(folder / 'report.json', report)
        return report
