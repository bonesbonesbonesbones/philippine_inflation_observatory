"""Descriptive analysis only; model fitting remains in the notebooks."""
import numpy as np
import pandas as pd

LABELS={
    'inflation':'Headline inflation',
    'exchange_rate':'Exchange rate (Philippine peso per US dollar)',
    'policy_rate':'Central bank policy interest rate',
    'm3':'Money supply (M3)',
    'm3_growth':'Annual money supply growth (M3)',
    'exchange_lag5':'Exchange rate from five months earlier',
    'policy_lag5':'Policy interest rate from five months earlier',
    'm3_growth_lag5':'Annual money supply growth from five months earlier',
    'date':'Month', 'source_month':'Indicator month',
}
UNITS={'inflation':'%','exchange_rate':'PHP/USD','policy_rate':'%','m3':'million PHP','m3_growth':'%'}


def relative_change_text(first, last):
    """Signed change relative to the magnitude of the starting observation."""
    if pd.isna(first) or pd.isna(last) or first == 0:
        return 'Unavailable'
    return f'{100*(last-first)/abs(first):+.2f}%'


def presentation_table(frame, labels=None):
    """Label a display/export copy while preserving calculation field names."""
    names = {**LABELS, **(labels or {})}
    shown = frame.rename(columns=names).copy()
    for column in shown.columns:
        if pd.api.types.is_datetime64_any_dtype(shown[column]):
            shown[column] = shown[column].dt.strftime('%B %Y').fillna('Unavailable')
    if isinstance(shown.index, pd.DatetimeIndex):
        shown.index = shown.index.strftime('%B %Y')
    if not isinstance(shown.index, pd.MultiIndex):
        shown.index = shown.index.rename(names.get(shown.index.name, shown.index.name))
    return shown


def percentage_error_summary(predictions):
    """Average absolute percent error; zero actuals cannot be denominators."""
    errors=predictions[['model','actual','estimate']].copy()
    denominator=errors.actual.abs().replace(0,np.nan)
    errors['percentage_error']=(errors.estimate-errors.actual).abs()/denominator*100
    return errors.groupby('model').agg(MAPE=('percentage_error','mean'),
                                      Scored_months=('percentage_error','count')).reset_index()


def movement_insights(full, targets, indicator, lag=0, changes=False):
    """Count directions of genuine calendar-month changes, even in Levels view."""
    selected=relationship_pairs(full, targets, indicator, lag, changes=changes)
    timing = 'in the same month' if lag == 0 else f'{lag} months earlier'
    mode='Monthly changes' if changes else 'Levels'
    context=f'{mode} view of {LABELS[indicator].lower()}, {timing}. '
    if selected.empty:
        return context+'No complete paired observations match these filters. Choose another period, indicator or timing.'
    context+=(f'The comparison includes {len(selected)} of {len(targets)} selected inflation months, '
              f'from {selected.index[0]:%B %Y} to {selected.index[-1]:%B %Y}. ')
    if not changes:
        def formatted(value, field):
            if field=='exchange_rate': return f'PHP {value:,.2f} per USD 1'
            if field=='m3': return f'PHP {value:,.2f} million'
            return f'{value:,.2f}%'
        context+=(f'Across these paired observations, inflation went from {formatted(selected.inflation.iloc[0], "inflation")} '
                  f'to {formatted(selected.inflation.iloc[-1], "inflation")}; the paired indicator went from '
                  f'{formatted(selected.indicator.iloc[0], indicator)} to {formatted(selected.indicator.iloc[-1], indicator)}. ')
    pairs = relationship_pairs(full, targets, indicator, lag, changes=True)
    if pairs.empty:
        return context+'There are no complete month-to-month changes to compare for this selection.'
    y, x = pairs.inflation.round(10), pairs.indicator.round(10)
    together = int(((y * x) > 0).sum())
    opposite = int(((y * x) < 0).sum())
    unchanged = len(pairs) - together - opposite
    peak = y.abs().idxmax()
    previous=full.sort_index().asfreq('MS').shift(1)
    indicator_month=pd.Timestamp(pairs.loc[peak,'source_month'])
    def relative(change, before):
        return 'unavailable because the previous value is zero or missing' if pd.isna(before) or before==0 else f'{100*change/abs(before):+,.2f}%'
    inflation_change=relative(y.loc[peak],previous.inflation.get(peak,np.nan))
    indicator_change=relative(x.loc[peak],previous[indicator].get(indicator_month,np.nan))
    return (context+f'Across {len(pairs)} paired monthly changes, inflation and {LABELS[indicator].lower()} '
            f'moved in the same direction in {together} months ({together/len(pairs):.0%}), '
            f'in opposite directions in {opposite}, and at least one was unchanged in {unchanged}. '
            f'The largest absolute movement in the inflation rate occurred in {peak:%B %Y}. '
            f'In that month, the relative inflation change was {inflation_change}; '
            f'the paired indicator change for {indicator_month:%B %Y} was {indicator_change}. '
            'These percentages compare each change with the size of its previous-month value; they are not the inflation rate itself. '
            'The direction counts use consecutive calendar-month changes, including when the charts show levels. '
            'They describe this period and do not establish cause and effect or forecast accuracy.')

def history_narrative(frame):
    s=frame.inflation.dropna().sort_index()
    if s.empty:
        return 'No inflation observations match the selected historical filters.'
    if len(s)==1:
        return f'The selected period contains one observation: {s.iloc[0]:.1f}% in {s.index[0]:%B %Y}. Select more months to describe a trend.'
    delta=s.iloc[-1]-s.iloc[0]
    direction='rose' if delta>0 else 'fell' if delta<0 else 'was unchanged'
    return (f'Across {len(s)} selected months, headline inflation {direction} from {s.iloc[0]:.1f}% '
            f'in {s.index[0]:%B %Y} to {s.iloc[-1]:.1f}% in {s.index[-1]:%B %Y} '
            f'(relative change: {relative_change_text(s.iloc[0],s.iloc[-1])}). The unweighted average monthly year-on-year rate was {s.mean():.2f}%. '
            f'The highest selected rate was {s.max():.1f}% in {s.idxmax():%B %Y}; '
            f'the lowest was {s.min():.1f}% in {s.idxmin():%B %Y}. '
            'These are summaries of the selected observations, not cumulative inflation or an official annual rate.')

def relationship_pairs(full,targets,indicator,lag=0,changes=False):
    values=full[['inflation',indicator]].copy().sort_index().asfreq('MS')
    if changes:
        values=values.diff()
    # Shift on complete calendar before filtering: lag is in calendar months.
    pairs=pd.DataFrame({'inflation':values.inflation,'indicator':values[indicator].shift(lag)},index=values.index)
    pairs['source_month']=pairs.index-pd.DateOffset(months=lag)
    return pairs.loc[pairs.index.isin(targets)].dropna()

def correlation(pairs,method='pearson'):
    if len(pairs)<3 or pairs.inflation.nunique()<2 or pairs.indicator.nunique()<2:
        return None
    result=pairs.inflation.corr(pairs.indicator,method=method)
    return float(result) if np.isfinite(result) else None

def relationship_narrative(pairs,indicator,lag,method,changes):
    r=correlation(pairs,method)
    if r is None:
        return 'A relationship cannot be estimated for this selection: at least three paired months and variation in both series are required. Widen the history window or select another indicator.'
    direction='positive' if r>0 else 'negative' if r<0 else 'zero'
    subject='monthly changes' if changes else 'observed levels'
    timing='in the same month' if lag==0 else f'{lag} calendar month(s) earlier'
    movement=('Higher indicator values tended to accompany higher inflation values.' if r>0 else
              'Higher indicator values tended to accompany lower inflation values.' if r<0 else
              'No directional association is visible in this correlation.')
    return (f'For {len(pairs)} complete paired months, {method.title()} correlation between inflation {subject} '
            f'and {LABELS[indicator]} {subject} {timing} is {r:+.3f}. '
            f'The association is {direction}. {movement} '
            'It does not show that the indicator causes inflation or improves a forecast. '
            'Time trends, autocorrelation, revisions and other factors can affect the result. '
            'This exploratory view does not change the notebook-selected model.')
