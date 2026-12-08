"""Read-only public data coverage and forecast readiness."""
import pandas as pd
import streamlit as st
from src.analysis import LABELS, UNITS, presentation_table
from src.updates import latest_report


def render_update_page(data, meta):
    st.subheader('Data status')
    st.write('See the observations currently held by the system and the indicator months used for its published forecast.')
    origin = pd.Timestamp(meta['forecast_origin'])
    cards = st.columns(3)
    cards[0].metric('Latest inflation month', data.inflation.last_valid_index().strftime('%b %Y'))
    cards[1].metric('Forecast origin', origin.strftime('%b %Y'), help='The last observation month used to fit the published forecast. This is different from the date the system was updated.')
    cards[2].metric('Last successful update', pd.Timestamp(meta['updated_at']).tz_convert('Asia/Manila').strftime('%d %b %Y') if meta.get('updated_at') else 'Original experiment')
    st.subheader('Available observations')
    fields = ['inflation', 'exchange_rate', 'policy_rate', 'm3', 'm3_growth']
    rows = []
    for column in fields:
        values = data[column].dropna()
        rows.append({'Indicator': LABELS[column], 'Source': 'PSA' if column == 'inflation' else 'BSP (calculated growth)' if column == 'm3_growth' else 'BSP',
                     'First available month': values.index.min() if len(values) else pd.NaT,
                     'Latest available month': values.index.max() if len(values) else pd.NaT,
                     'Available months': len(values), 'Unit': UNITS[column]})
    st.dataframe(presentation_table(pd.DataFrame(rows)), hide_index=True, width='stretch')
    st.caption('Coverage describes the active published dataset. It does not claim that every source has released data for the current month. Policy rates carry forward between recorded decisions; money supply growth is calculated from published levels.')
    st.subheader('Indicators available for the forecast')
    features = meta['specifications'][meta['selected_model']]['features']
    st.write(f'Published model: **{meta["selected_model"]}**. Historical inflation is available through {origin:%B %Y}.')
    targets = pd.date_range(origin + pd.offsets.MonthBegin(), periods=3, freq='MS')
    lag = meta['specifications'][meta['selected_model']].get('target_relative_lag_months', 5)
    readiness = []
    for target in targets:
        source_month = target - pd.DateOffset(months=lag)
        for feature in features:
            value = data[feature].get(source_month, float('nan'))
            readiness.append({'Forecast month': target, 'Indicator': LABELS[feature],
                              'Indicator month used': source_month, 'Value': value,
                              'Unit': UNITS[feature], 'Availability': 'Available' if pd.notna(value) else 'Unavailable'})
    if readiness:
        table = pd.DataFrame(readiness)
        if table.Availability.eq('Available').all():
            st.success('All required indicator values are available for the published three-month forecast.')
        else:
            st.warning('Some required indicator values are unavailable. The published forecast needs review.')
        st.dataframe(presentation_table(table), hide_index=True, width='stretch')
        st.caption(f'The model uses indicators from {lag} months before each forecast month. A missing recent money supply observation does not block a forecast when the required earlier observation is available.')
    else:
        st.info('This model uses historical inflation without external economic indicators.')
    report = latest_report()
    if report:
        st.subheader('Update status')
        st.caption('Last source check: ' + pd.Timestamp(report['checked_at']).tz_convert('Asia/Manila').strftime('%d %b %Y, %I:%M %p'))
        messages = {
            'published': 'The latest validated update was published successfully.',
            'unchanged': 'The latest check found no changed observations.',
            'ready': 'New observations are awaiting review. The last published dataset remains active.',
            'running': 'A forecast refresh is in progress. The last published results remain active.',
            'failed': 'The latest source check did not complete successfully. The last published results remain active.',
            'model_failed': 'The latest forecast refresh did not pass its checks. The last published results remain active.'}
        st.info(messages.get(report['status'], 'A source check is in progress. Published results remain available.'))
    st.caption('Forecasts use the latest successfully published dataset. If a source update cannot be validated, the previously published results remain available. Data publication dates differ between indicators.')
