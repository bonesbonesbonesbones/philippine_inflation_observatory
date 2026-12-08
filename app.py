from pathlib import Path

# Support the editor's Run Python File command as well as streamlit run.
if __name__ == '__main__':
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    if get_script_run_ctx(suppress_warning=True) is None:
        import sys
        from streamlit.web import cli
        sys.argv = ['streamlit', 'run', str(Path(__file__).resolve()), *sys.argv[1:]]
        raise SystemExit(cli.main())

import sqlite3
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
# An existing Streamlit session may still hold the pre-insights module after an update.
import importlib
import src.analysis as analysis_module
if not all(hasattr(analysis_module,name) for name in ['movement_insights','percentage_error_summary','relative_change_text']):
    importlib.reload(analysis_module)
from src.analysis import LABELS, UNITS, history_narrative, relationship_pairs, presentation_table, movement_insights, percentage_error_summary, relative_change_text
from src.filters import historical_filters
from src.experiment import EXPERIMENT, FILES, load_experiment
from src.ui import apply_theme, page_header, PAGES, ICONS
from src.updates import active_folder, POINTER
from src.update_page import render_update_page

ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='Inflation Observatory',page_icon='◉',layout='wide')
apply_theme()
st.sidebar.markdown('<div style="font-weight:600;font-size:16px;color:white"><span class="brand-mark">◈</span>Inflation Observatory</div>',unsafe_allow_html=True)
st.sidebar.caption('Philippines · Research workspace')
st.sidebar.divider()
st.sidebar.markdown('<div class="sidebar-section">Analytics workspace</div>',unsafe_allow_html=True)
page=st.sidebar.radio('Workspace',PAGES,format_func=lambda name:f'{ICONS[PAGES.index(name)]}  {name}',label_visibility='collapsed')
st.sidebar.divider()
with st.sidebar.expander('About this workspace',expanded=False):
    st.markdown('**Monthly national headline inflation**')
    st.caption('PSA and BSP source files supplied for the project. Experimental analytical estimates, not official government forecasts.')

missing = [name for name in FILES if not (EXPERIMENT / name).exists()]
if missing:
    st.title('Inflation Observatory')
    st.info('Run all cells in notebooks/04_proposal_simple_experiment.ipynb to generate the experiment results. Missing: ' + ', '.join(missing))
    st.stop()

@st.cache_data
def load_data(version):
    return load_experiment()

active=active_folder()
version=tuple((EXPERIMENT/name).stat().st_mtime_ns for name in FILES)+(str(active),)+tuple((active/name).stat().st_mtime_ns for name in ['prepared_data.csv','forecast.csv','model.json'])
data,meta,forecast,backtest,metrics=load_data(version)
origin=pd.Timestamp(meta['forecast_origin'])
st.sidebar.caption('Model selection · Notebook 04'+(' · refreshed forecast' if active!=EXPERIMENT else ''))
st.sidebar.markdown('**Data sources and disclaimer**')
st.sidebar.caption('Source data: Philippine Statistics Authority (PSA) and Bangko Sentral ng Pilipinas (BSP). Forecasts are academic research estimates, not official PSA or BSP forecasts. This prototype is not affiliated with or endorsed by either agency.')
page_header(page,origin,meta['selected_model'])

# Shared live period selection; model fitting stays in notebooks.
filtered=data
if page in ['Overview','Historical analysis','Economic indicators','Relationship analysis','Data explorer']:
    with st.expander('Historical filters · quick periods, years and custom dates',expanded=False):
        filtered,start_month,end_month=historical_filters(data)
    st.caption(f'Selected history: {start_month:%b %Y} – {end_month:%b %Y} · {len(filtered)} months')

def narrative(text,title='Interpretation'):
    from html import escape
    st.markdown(f'<div class="note"><strong>{escape(title)}</strong><br>{escape(text)}</div>',unsafe_allow_html=True)

def heading(title,subtitle):
    st.markdown(f'<div class="subtitle">{subtitle}</div>',unsafe_allow_html=True)

def style(fig,title=None,height=340):
    has_legend=any(trace.name and trace.showlegend is not False for trace in fig.data)
    fig.update_layout(template='plotly_white',height=height,
        title=dict(text=title,x=.02,y=.98,xanchor='left',yanchor='top',font=dict(size=15),automargin=True),
        paper_bgcolor='white',plot_bgcolor='white',margin=dict(l=72,r=24,t=65,b=100 if has_legend else 62,autoexpand=True),
        font=dict(family='Inter, Segoe UI, sans-serif',size=13,color='#64748b'),
        legend=dict(orientation='h',y=-.22,x=0,yanchor='top',xanchor='left',
            entrywidth=150,entrywidthmode='pixels',font=dict(size=12)),hovermode='x unified')
    fig.add_shape(type='line',xref='paper',yref='paper',x0=0,x1=1,y0=1.075,y1=1.075,line=dict(color='#dce2ec',width=1))
    fig.update_xaxes(showgrid=False,automargin=True,title_standoff=18)
    fig.update_yaxes(gridcolor='#edf1f5',zeroline=False,automargin=True,title_standoff=20)
    if any(trace.x is not None and pd.api.types.is_datetime64_any_dtype(pd.Series(trace.x).dtype) for trace in fig.data):
        fig.update_xaxes(hoverformat='%B %Y')
    return fig

if page=='Overview':
    heading('A clearer view of inflation','Explore the historical record and a transparent, one-to-three-month outlook for Philippine headline inflation.')
    latest=filtered.inflation.dropna()
    c=st.columns(4)
    change=latest.iloc[-1]-latest.iloc[0]
    c[0].metric('Period-end inflation',f'{latest.iloc[-1]:.1f}%')
    c[0].caption(f'{latest.index[-1]:%B %Y} · selected period')
    c[1].metric('Average monthly rate',f'{latest.mean():.2f}%')
    c[1].caption(f'{len(latest)} observed months · not cumulative')
    c[2].metric('Peak inflation',f'{latest.max():.1f}%')
    c[2].caption(f'{latest.idxmax():%B %Y}')
    c[3].metric('Change in inflation rate',relative_change_text(latest.iloc[0],latest.iloc[-1]),help='Percentage change relative to the size of the first selected inflation rate. For example, a rate moving from 5% to 6% is a 20% relative increase. Unavailable if the starting rate is zero.')
    c[3].caption('Relative % change · first to last selected month')
    st.markdown(f'<div class="note">Forecast origin: {origin:%B %Y}. Notebook 04 model selection. Forecast targets: {forecast.target.iloc[0]:%B %Y}–{forecast.target.iloc[-1]:%B %Y}. Estimates use observations through the stated origin. Evaluation is retrospective; original release dates were not supplied.</div>',unsafe_allow_html=True)
    left,right=st.columns([1.6,1])
    with left:
        st.subheader('Historical trend and forecast')
        history=filtered.loc[:origin].reindex(pd.date_range(start_month,min(end_month,origin),freq='MS'))
        # Keep historical windows on their own time axis; the fixed-origin
        # forecast must not stretch an earlier selection into 2026.
        include_forecast=False
        if origin in filtered.index:
            include_forecast=st.toggle(f'Overlay the {origin:%B %Y} forecast',value=True)
        else:
            st.caption(f'Your selected history is shown on its own time axis. The {origin:%B %Y} forecast is presented separately on the right.')
        fig=go.Figure()
        fig.add_scatter(x=history.index,y=history.inflation,name='Historical inflation',line=dict(color='#167c78',width=3))
        if include_forecast and forecast.lower_95.notna().all():
            fig.add_scatter(x=forecast.target,y=forecast.upper_95,mode='lines',line=dict(width=0),showlegend=False,hoverinfo='skip')
            fig.add_scatter(x=forecast.target,y=forecast.lower_95,mode='lines',fill='tonexty',fillcolor='rgba(28,136,126,.14)',line=dict(width=0),name='Conditional 95% interval')
        if include_forecast:
            fig.add_scatter(x=[origin,*forecast.target],y=[data.loc[origin,'inflation'],*forecast.estimate],name='Model forecast',line=dict(color='#d4943b',width=3,dash='dot'),mode='lines+markers')
        after=filtered.loc[filtered.index>origin,'inflation'].dropna()
        fig.add_scatter(x=after.index,y=after,name='Later supplied actual',mode='markers',marker=dict(color='#213d6e',size=10,symbol='diamond'))
        fig.update_yaxes(title='Inflation (%)')
        st.plotly_chart(style(fig,'Historical trend and short-term outlook',430),width='stretch',config={'displayModeBar':False})
        narrative(history_narrative(filtered),'Historical interpretation')
    with right:
        st.subheader('Three months after the origin')
        st.caption(f'Fixed origin: {origin:%B %Y} · {meta["selected_model"]}')
        for r in forecast.itertuples():
            st.metric(r.target.strftime('%B %Y'),f'{r.estimate:.2f}%')
            change=r.estimate-data.loc[origin,'inflation']
            direction='Unchanged at the displayed precision' if round(change,2)==0 else ('Higher' if change>0 else 'Lower')
            st.caption(f'{direction} · {relative_change_text(data.loc[origin,"inflation"],r.estimate)} relative to {origin:%b %Y}')
            st.caption('95% interval unavailable' if pd.isna(r.lower_95) else f'95% interval: {r.lower_95:.2f}% to {r.upper_95:.2f}%')
        st.download_button('Download forecast',forecast.to_csv(index=False),'inflation_forecast.csv','text/csv',width='stretch')
    end_change=forecast.estimate.iloc[-1]-data.loc[origin,'inflation']
    outlook='remain unchanged at the displayed precision' if round(end_change,2)==0 else ('rise' if end_change>0 else 'fall')
    narrative(f'From the {origin:%B %Y} observation of {data.loc[origin,"inflation"]:.1f}%, the selected {meta["selected_model"]} estimates {forecast.estimate.iloc[0]:.2f}%, {forecast.estimate.iloc[1]:.2f}% and {forecast.estimate.iloc[2]:.2f}% for the next three months. By {forecast.target.iloc[-1]:%B %Y}, inflation is projected to {outlook} ({relative_change_text(data.loc[origin,"inflation"],forecast.estimate.iloc[-1])} relative to the origin). Remaining residual autocorrelation and unavailable release histories limit reliability.','Forecast interpretation')
    st.caption('Inflation rates are year-on-year percentages. Relative changes compare rates with the size of their starting value; they are not the inflation rate itself. Relative changes are unavailable when the starting rate is zero. Model intervals do not include all parameter or data-revision uncertainty.')

elif page=='Historical analysis':
    heading('Historical inflation analysis','Filter the historical record, compare years, and inspect the monthly observations behind each summary.')
    s=filtered.inflation.dropna()
    k=st.columns(4)
    k[0].metric('Selected months',len(s))
    k[1].metric('Average monthly rate',f'{s.mean():.2f}%')
    k[2].metric('Peak rate',f'{s.max():.1f}%')
    k[3].metric('Relative change',relative_change_text(s.iloc[0],s.iloc[-1]),help='First-to-last change as a percentage of the size of the first selected inflation rate. Unavailable when the starting rate is zero.')
    narrative(history_narrative(filtered))
    tabs=st.tabs(['Monthly history','Compare years','Historical records'])
    with tabs[0]:
        plot=filtered.reindex(pd.date_range(start_month,end_month,freq='MS')).rename_axis('date').reset_index()
        st.plotly_chart(style(px.line(plot,x='date',y='inflation',labels={'inflation':'Inflation (%)'},color_discrete_sequence=['#00875a']),'Selected monthly inflation',420),width='stretch',config={'displayModeBar':False})
    with tabs[1]:
        comparison=filtered.reset_index()
        comparison['Year']=comparison.date.dt.year.astype(str)
        comparison['Month']=comparison.date.dt.month
        # Complete each year's calendar to avoid connecting across excluded months.
        comparison=comparison.set_index(['Year','Month']).reindex(pd.MultiIndex.from_product([comparison.Year.unique(),range(1,13)],names=['Year','Month'])).reset_index()
        fig=px.line(comparison,x='Month',y='inflation',color='Year',labels={'inflation':'Inflation (%)'})
        fig.update_xaxes(tickmode='array',tickvals=list(range(1,13)),ticktext=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'])
        st.plotly_chart(style(fig,'Monthly rates by year',480),width='stretch',config={'displayModeBar':False})
        st.caption('Each line is a year-on-year inflation rate for that month. Months are not added together. Missing months remain gaps.')
    with tabs[2]:
        st.dataframe(presentation_table(filtered),width='stretch')
        st.download_button('Download filtered history',presentation_table(filtered).to_csv(),'filtered_history.csv','text/csv')

elif page=='Economic indicators':
    heading('Economic indicators','Inspect the candidate predictors and their source coverage. Relationships shown here are descriptive.')
    selected_features=meta['specifications'][meta['selected_model']]['features']
    feature_labels=LABELS
    st.subheader('Predictors used by the selected model')
    st.write(', '.join(feature_labels[f] for f in selected_features) if selected_features else 'The selected model uses historical inflation only.')
    st.caption('Selection uses validation forecasting error. Economic predictors use a five-month lag relative to the target month. Inclusion indicates predictive use, not a causal effect or completed stability assessment.')
    labels={col:f'{LABELS[col]} ({UNITS[col]})' for col in ['exchange_rate','policy_rate','m3','m3_growth']}
    st.divider()
    indicator_cards=st.columns(4)
    card_titles={'exchange_rate':'Exchange rate','policy_rate':'Policy interest rate','m3':'Money supply (M3)','m3_growth':'Annual money supply growth'}
    for card,col in zip(indicator_cards,labels):
        observed=filtered[col].dropna()
        amount=None if observed.empty else observed.iloc[-1]
        formatted=('Unavailable' if amount is None else
                   f'₱{amount:,.2f}' if col=='exchange_rate' else
                   f'₱{amount/1_000_000:,.2f} trillion' if col=='m3' else f'{amount:,.2f}%')
        help_text={
            'exchange_rate':'Monthly average Philippine pesos needed to buy one US dollar.',
            'policy_rate':'Central bank policy interest rate, expressed as a percentage.',
            'm3':'Money supply is shown in trillions of Philippine pesos. The BSP source reports million PHP; divide that value by 1,000,000 to convert to trillions. One trillion pesos is 1,000,000,000,000 pesos. The full source value remains available in Data explorer.',
            'm3_growth':'Money supply growth compared with the same month one year earlier, expressed as a percentage.'}
        card.metric(card_titles[col],formatted,help=help_text[col])
        detail={'exchange_rate':'per US$1','policy_rate':'Annual policy rate','m3':'Trillion Philippine pesos','m3_growth':'Year-on-year growth'}[col]
        card.caption(detail+(' · no selected observations' if observed.empty else f' · {observed.index[-1]:%B %Y}'))
    st.divider()
    for cols in [('exchange_rate','policy_rate'),('m3','m3_growth')]:
        for panel,col in zip(st.columns(2),cols):
            with panel:
                valid=filtered[col].dropna()
                if valid.empty:
                    st.info(f'No {LABELS[col]} observations in the selected period.')
                    continue
                st.caption(f'{valid.index[0]:%b %Y} – {valid.index[-1]:%b %Y}')
                plot=filtered.reindex(pd.date_range(start_month,end_month,freq='MS')).rename_axis('date').reset_index()
                fig=px.line(plot,x='date',y=col,labels={'date':'Month',col:LABELS[col]},color_discrete_sequence=['#00875a'])
                fig.update_yaxes(title={'exchange_rate':'PHP per USD','policy_rate':'Percent (%)','m3':'Million PHP','m3_growth':'Annual growth (%)'}[col])
                st.plotly_chart(style(fig,labels[col],350),width='stretch',config={'displayModeBar':False})
                narrative(f'{LABELS[col]} moved from {valid.iloc[0]:,.2f} to {valid.iloc[-1]:,.2f} {UNITS[col]} across {len(valid)} available selected months. This is an observed first-to-last change; it does not establish its effect on inflation.')
    st.info(f'Unemployment was not supplied. Money supply (M3) is available in the active dataset through {data.m3.last_valid_index():%B %Y}. Policy-rate history includes carried-forward decisions and requires review of regime/effective-date changes.')

elif page=='Relationship analysis':
    heading('Relationship analysis','Compare inflation and economic indicators over time. These charts show observed patterns, not cause and effect.')
    opts=st.columns(3)
    indicator=opts[0].selectbox('Economic indicator',['exchange_rate','policy_rate','m3_growth','m3'],format_func=lambda c:LABELS[c],key='relationship_indicator')
    transform=opts[1].selectbox('Show',['Monthly changes','Levels'],key='relationship_transform')
    lag=opts[2].number_input('Compare with indicator from earlier months',min_value=0,max_value=12,value=0,step=1,key='relationship_lag',help='For example, 2 pairs each inflation month with the indicator value from two calendar months earlier.')
    changes=transform=='Monthly changes'
    pairs=relationship_pairs(data,filtered.index,indicator,int(lag),changes)
    k=st.columns(3)
    k[0].metric('Months compared',len(pairs),help='Months with both an inflation value and the selected indicator value at the chosen timing.')
    k[1].metric('Indicator timing','Same month' if lag==0 else f'{lag} months earlier')
    k[2].metric('Available comparisons',f'{100*len(pairs)/len(filtered):.0f}%',help='Months with both values divided by the number of selected inflation months.')
    inflation_label='Inflation change (percentage points)' if changes else 'Headline inflation (%)'
    indicator_label=LABELS[indicator]+(' — monthly change' if changes else f' ({UNITS[indicator]})')
    st.caption('Monthly changes compare each month with the previous month, in the original units. Earlier indicator months can fall before your selected history window.')
    if pairs.empty:
        st.info('No matching observations for this selection. Choose a longer period or another indicator.')
    else:
        plot=pairs.reindex(pd.date_range(start_month,end_month,freq='MS')).rename_axis('date').reset_index()
        shared_units=indicator in ['policy_rate','m3_growth']
        indicator_unit=('percentage points' if shared_units else UNITS[indicator]) if changes else UNITS[indicator]
        short_names={'exchange_rate':'Exchange rate','policy_rate':'Policy interest rate','m3_growth':'Money supply growth','m3':'Money supply'}
        fig=make_subplots(specs=[[{'secondary_y':not shared_units}]])
        fig.add_trace(go.Scatter(x=plot.date,y=plot.inflation,name='Inflation',mode='lines',connectgaps=False,
            line=dict(color='#00875a',width=3),hovertemplate='%{x|%B %Y}<br>Inflation: %{y:.2f}<extra></extra>'),secondary_y=False)
        fig.add_trace(go.Scatter(x=plot.date,y=plot.indicator,name=short_names[indicator],mode='lines',connectgaps=False,
            customdata=plot.source_month.dt.strftime('%B %Y'),line=dict(color='#4263a8',width=3,dash='dash'),
            hovertemplate='%{x|%B %Y}<br>Indicator: %{y:,.2f}<br>Indicator month: %{customdata}<extra></extra>'),secondary_y=not shared_units)
        fig=style(fig,'Inflation and selected indicator',430)
        fig.update_xaxes(title='Inflation month')
        fig.update_yaxes(title=('Change in rate' if changes else 'Rate (%)') if shared_units else ('Inflation change' if changes else 'Inflation (%)'),secondary_y=False)
        if not shared_units:
            fig.update_yaxes(title=indicator_unit,showgrid=False,secondary_y=True)
            fig.update_layout(margin=dict(r=90))
        st.plotly_chart(fig,width='stretch',config={'displayModeBar':False})
        st.caption('Both lines share the same scale.' if shared_units else 'Inflation uses the left scale; the selected indicator uses the right scale. The scales differ, so line crossings and similar heights do not indicate equal values.')
        if changes:
            st.caption('Changes in inflation, policy interest rates and annual growth rates are differences between percentage rates, measured in percentage points. Other indicator changes retain their original units.')
        st.caption(f'The indicator line represents {LABELS[indicator].lower()} '+('in the same month.' if lag==0 else f'{lag} months before each inflation month.'))
        narrative(movement_insights(data,filtered.index,indicator,int(lag),changes=changes),'What the data shows')
        st.info('Causation disclaimer: moving together or in opposite directions does not show that one indicator causes the other. Other economic factors, timing and data revisions can affect the patterns. This chart does not establish an indicator’s effect on inflation or its ability to improve forecasts.')
        display_pairs=pairs.reset_index().rename(columns={'index':'date'})
        fig=px.scatter(display_pairs,x='indicator',y='inflation',hover_data={'date':'|%B %Y','source_month':'|%B %Y'},labels={'date':'Inflation month','source_month':'Indicator month','indicator':indicator_label,'inflation':inflation_label},color_discrete_sequence=['#00875a'])
        fig.update_xaxes(title=('Indicator monthly change' if changes else LABELS[indicator].split(' (')[0])+f' ({UNITS[indicator]})')
        fig.update_yaxes(title='Inflation change' if changes else 'Inflation (%)')
        st.plotly_chart(style(fig,'How the paired values compare',400),width='stretch',config={'displayModeBar':False})
        narrative(f'These charts compare {len(pairs)} complete paired months. Each dot represents one inflation month paired with the selected indicator '+('in the same month.' if lag==0 else f'{lag} months earlier.')+' Hover over a dot to see the dates and values. Clusters and unusual points describe this selection; they do not establish that the indicator causes inflation or improves the forecasting model.')
    with st.expander('View and download compared records'):
        pair_labels={'inflation':inflation_label,'indicator':indicator_label,'date':'Inflation month'}
        shown_pairs=presentation_table(pairs,pair_labels)
        st.dataframe(shown_pairs,width='stretch')
        st.download_button('Download paired observations',shown_pairs.to_csv(),'relationship_pairs.csv','text/csv')

elif page=='Model performance':
    heading('How the models performed','How close were the predictions to the inflation rates that actually happened? Smaller misses mean closer predictions.')
    model_names={'Naive':'Repeat last month','Seasonal naive':'Repeat the same month last year',
                 'SARIMA':'Seasonal inflation model','SARIMAX exchange':'Seasonal model + exchange rate',
                 'SARIMAX policy':'Seasonal model + interest rate','SARIMAX M3':'Seasonal model + money supply growth',
                 'SARIMAX combined':'Seasonal model + all three indicators'}
    phase=st.segmented_control('Evaluation period',['validation','test'],default='test',
        format_func=lambda value:'Earlier comparison' if value=='validation' else 'Later check') or 'test'
    h=st.select_slider('How far ahead was the prediction?',[1,2,3],value=1,format_func=lambda x:f'{x} month'+('s' if x>1 else ''))
    selected_predictions=backtest[(backtest.phase==phase)&(backtest.horizon==h)]
    relative_scores=percentage_error_summary(selected_predictions)
    subset=metrics[(metrics.phase==phase)&(metrics.horizon==h)].merge(relative_scores,on='model').sort_values('MAPE',ascending=False)
    score=subset.loc[subset.model==meta['selected_model']].iloc[0]
    baseline=subset.loc[subset.model=='Naive'].iloc[0]
    improvement=100*(baseline.MAPE-score.MAPE)/baseline.MAPE if pd.notna(baseline.MAPE) and baseline.MAPE>0 and pd.notna(score.MAPE) else None
    flagged=backtest[(backtest.phase==phase)&(backtest.model==meta['selected_model'])&(~backtest.converged)]
    if len(flagged):
        st.warning(f'Some model fits could not finish reliably. The selected model has {len(flagged)} affected predictions across the three prediction lengths in this period. They remain in the comparison so every model uses the same months; treat these results as provisional.')
    period='August 2023–July 2024' if phase=='validation' else 'August 2024–July 2026'
    st.caption(f'{period} · {int(score.N)} months compared. These are saved historical checks using the original July 2026 data. The latest forecast has not yet been evaluated here, and these periods have already been inspected during development.')
    cards=st.columns(3)
    cards[0].metric('Average forecast error','Unavailable' if pd.isna(score.MAPE) else f'{score.MAPE:.1f}%',help='Each prediction’s absolute error is divided by the absolute observed inflation rate, multiplied by 100, then averaged. Smaller is better. Zero observed rates cannot be included.')
    cards[1].metric('Compared with repeating last month','No comparison' if improvement is None else f'{abs(improvement):.1f}% '+('smaller miss' if improvement>=0 else 'larger miss'),help='Compares the selected model’s average percentage error with a simple forecast that repeats the last known inflation rate. This is an error comparison, not an accuracy percentage.')
    cards[2].metric('Months checked',int(score.Scored_months),help='The number of months used to calculate percentage error. A month with zero observed inflation is excluded because division by zero is undefined.')
    if pd.notna(score.MAPE):
        narrative(f'The selected model’s average percentage error was {score.MAPE:.1f}% when predicting {h} month(s) ahead. Repeating the last known rate had an average percentage error of {baseline.MAPE:.1f}%. For example, predicting 4% when observed inflation is 5% gives a 20% error relative to that observed rate. This measures prediction error; it is not the inflation rate or an accuracy percentage.','What these numbers mean')
    else:
        st.info('Percentage error is unavailable because there are no nonzero observed inflation rates in this comparison.')
    if int(score.Scored_months)<int(score.N):
        st.caption(f'{int(score.N-score.Scored_months)} months with zero observed inflation are excluded from percentage errors for every model. Predictions for those months remain in the observed-versus-predicted chart and original technical scores.')
    chart=subset.assign(Model=subset.model.map(model_names)).rename(columns={'MAPE':'Average forecast error (%)'})
    fig=px.bar(chart,x='Average forecast error (%)',y='Model',orientation='h',color_discrete_sequence=['#00875a'])
    st.plotly_chart(style(fig,'Which approach had lower percentage errors?',470),width='stretch',config={'displayModeBar':False})
    st.caption('Shorter bars mean closer historical predictions. This chart ranks average percentage errors; the original model selection used a separate error score that gives more weight to large misses, averaged over all three prediction lengths.')
    name=st.selectbox('Compare predicted and observed inflation',list(meta['specifications']),index=list(meta['specifications']).index(meta['selected_model']),format_func=lambda value:model_names.get(value,value))
    comparison=backtest[(backtest.phase==phase)&(backtest.horizon==h)&(backtest.model==name)].sort_values('target')
    fig=go.Figure()
    fig.add_scatter(x=comparison.target,y=comparison.actual,name='What actually happened',line=dict(color='#167c78',width=3))
    fig.add_scatter(x=comparison.target,y=comparison.estimate,name='What the model predicted',line=dict(color='#d4943b',dash='dot',width=3))
    fig.update_yaxes(title='Headline inflation (%)')
    fig.update_xaxes(title='Month being predicted')
    st.plotly_chart(style(fig,'Predicted inflation compared with observed inflation'),width='stretch',config={'displayModeBar':False})
    miss=comparison.estimate-comparison.actual
    st.caption(f'The lines are closer when predictions are closer. For this selection, {int((miss>1e-8).sum())} predictions were higher than observed inflation, {int((miss < -1e-8).sum())} were lower, and {int((miss.abs()<=1e-8).sum())} matched at the stored precision.')
    failed=comparison.loc[~comparison.converged,['origin','target','horizon','estimate']]
    if len(failed):
        st.warning(f'{model_names.get(name,name)}: {len(failed)} predictions at this prediction length came from model fits that could not finish reliably.')
        st.dataframe(presentation_table(failed,{'origin':'Last month used','target':'Predicted month','horizon':'Months ahead','estimate':'Predicted inflation (%)'}),hide_index=True,width='stretch')
    with st.expander('Technical scores and model details'):
        st.write('The public cards show MAPE: average absolute error relative to observed inflation, expressed as a percentage. It can be large when observed inflation is close to zero. The original MAE and RMSE below retain their percentage-point units; RMSE gives extra weight to large misses. Lower values are better.')
        st.dataframe(subset.assign(Model=subset.model.map(model_names))[['Model','MAPE','Scored_months','MAE','RMSE','N']].rename(columns={'N':'Months checked'}),hide_index=True,width='stretch')
        st.caption(f'The selected model remains {meta["selected_model"]}, chosen using the earlier comparison period. The later check does not change that selection.')
        st.write(f'Technical name of the inspected model: {name}')
        spec=meta['specifications'][name]
        shown_spec={key.replace('_',' ').capitalize():([LABELS.get(f,f) for f in value] if key=='features' else value) for key,value in spec.items()}
        st.json(shown_spec)
        st.caption('Historical scores include flagged predictions to keep the same target months. Only models with all validation fits converged were eligible for original selection. These results do not establish future or real-time accuracy.')
    st.download_button('Download historical comparison',backtest.to_csv(index=False),'model_evaluation.csv','text/csv')

elif page=='Data explorer':
    heading('Explore the monthly dataset','Review the prepared observations, source coverage, and missing values before modeling.')
    columns=st.multiselect('Indicators',list(data.columns),default=list(data.columns),format_func=lambda col:LABELS.get(col,col))
    if not columns:
        st.info('Choose at least one indicator to view or download observations.')
        st.stop()
    view=filtered[columns]
    table_cards=st.columns(3)
    table_cards[0].metric('Selected records',len(view),help='One record is one calendar month in your current historical selection. Changing the indicators does not change this count.')
    table_cards[1].metric('Complete records',int(view.notna().all(axis=1).sum()),help='Months with a value for every selected indicator. This count changes when you select different indicators. Missing starting growth or lag values make a month incomplete.')
    table_cards[2].metric('Missing values',int(view.isna().sum().sum()),help='The number of blank cells across the selected months and indicators, not the number of months. A blank is unavailable, not zero.')
    chart_indicator=st.selectbox('Chart indicator',columns,format_func=lambda col:LABELS.get(col,col))
    chart_data=view.reindex(pd.date_range(start_month,end_month,freq='MS')).rename_axis('date').reset_index()
    unit=UNITS.get(chart_indicator,UNITS.get({'exchange_lag5':'exchange_rate','policy_lag5':'policy_rate','m3_growth_lag5':'m3_growth'}.get(chart_indicator,''),''))
    fig=px.line(chart_data,x='date',y=chart_indicator,labels={'date':'Month',chart_indicator:f'{LABELS[chart_indicator]} ({unit})'},color_discrete_sequence=['#00875a'])
    fig.update_yaxes(title=unit)
    fig.update_traces(connectgaps=False)
    st.plotly_chart(style(fig,LABELS[chart_indicator],360),width='stretch',config={'displayModeBar':False})
    quality=pd.DataFrame({'Indicator':[LABELS[c] for c in columns],'Available':[int(view[c].notna().sum()) for c in columns],'Missing':[int(view[c].isna().sum()) for c in columns]}).melt(id_vars='Indicator',var_name='Status',value_name='Months')
    fig=px.bar(quality,x='Months',y='Indicator',color='Status',orientation='h',barmode='stack',color_discrete_map={'Available':'#00875a','Missing':'#d5a13c'})
    st.plotly_chart(style(fig,'Data availability in the selected period',max(320,70*len(columns)+100)),width='stretch',config={'displayModeBar':False})
    st.caption('The trend follows your selected months; unavailable or excluded months remain gaps. Each availability bar totals the selected records KPI and counts only the selected period.')
    st.dataframe(presentation_table(view),width='stretch')
    st.download_button('Download selected observations',presentation_table(view).to_csv(),'monthly_observations.csv','text/csv')
    st.subheader('Coverage and quality')
    coverage=pd.DataFrame({'Available months':data.notna().sum(),'Missing months':data.isna().sum(),
                           'First available':[data[c].first_valid_index() for c in data],
                           'Last available':[data[c].last_valid_index() for c in data]})
    st.dataframe(presentation_table(coverage.rename(index=LABELS).rename_axis('Indicator')),width='stretch')
    st.caption(f'The active dataset contains {len(data)} monthly rows from {data.index[0]:%B %Y} to {data.index[-1]:%B %Y}. Blank means unavailable, not zero. Annual money supply growth needs 12 prior months; five-month lags create additional starting blanks. There are {len(data.dropna())} complete rows. No source values are filled with zero.')
    with st.expander('Policy descriptions requiring review'):
        st.dataframe(pd.read_csv(active/'policy_review.csv'),hide_index=True)

elif page=='Data status':
    render_update_page(data,meta)

else:
    heading('Data architecture','A traceable path from source observations to model runs, predictions, and measured errors.')
    st.info('This diagram shows the data structure used in the experiments. The records below describe earlier experiments and may differ from the current results.')
    st.markdown((ROOT/'docs/data-model.md').read_text(encoding='utf-8').split('```mermaid')[0])
    st.graphviz_chart('''digraph {rankdir=LR; node [shape=box style="rounded,filled" fillcolor="#e8f3f2" fontname="Arial" color="#16857c"];
        source_vintage -> observation; indicator -> observation; geography -> observation;
        observation -> snapshot_observation; dataset_snapshot -> snapshot_observation;
        dataset_snapshot -> model_run; model_spec -> model_run; model_run -> forecast;
        indicator -> forecast; geography -> forecast; forecast -> forecast_evaluation; observation -> forecast_evaluation;
    }''')
    st.markdown((ROOT/'docs/data-model.md').read_text(encoding='utf-8').split('```')[-1])
    if (ROOT/'database/inflation.db').exists():
        with sqlite3.connect(f"file:{(ROOT/'database/inflation.db').as_posix()}?mode=ro",uri=True) as db:
            counts={t:db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ['observation','model_run','forecast','forecast_evaluation']}
        st.caption('Earlier experiment records')
        for col,(name,n) in zip(st.columns(4),counts.items()):
            col.metric(name.replace('_',' ').title(),f'{n:,}')
    st.download_button('Download SQL schema',(ROOT/'database/schema.sql').read_text(),'schema.sql')
