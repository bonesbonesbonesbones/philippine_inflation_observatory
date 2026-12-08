"""Offline checks for source semantics, gaps, failed downloads and insights."""
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from src import updates
from src.analysis import movement_insights, percentage_error_summary

metadata={'title':'Year-on-Year Changes of the Consumer Price Index (2018=100)', 'variables':[
    {'code':'Geolocation','values':['0'],'valueTexts':['PHILIPPINES']},
    {'code':'Commodity Description','values':['0'],'valueTexts':['0 - ALL ITEMS']},
    {'code':'Year','values':['0'],'valueTexts':['2026']},
    {'code':'Period','values':['0','1'],'valueTexts':['Jan','Ave']}]}
query=updates.psa_query(metadata)
assert query['query'][-1]['selection']['values']==['0']
try:
    updates.psa_query({**metadata,'title':'Consumer Price Index (2018=100)'})
    raise AssertionError('CPI levels accepted as inflation')
except ValueError:
    pass
try:
    updates.validate_series(pd.Series([1,2],index=pd.to_datetime(['2026-01-01','2026-01-01'])),'inflation',pd.Timestamp('2026-11-01'))
    raise AssertionError('Duplicate month accepted')
except ValueError:
    pass
payload={'value':[{'Date':'2026-08-31T16:00:00Z','Desc':'The Board raised the Target RRP rate to 5.0 percent.'}]}
series,review=updates.parse_policy(json.dumps(payload).encode(),pd.Timestamp('2026-11-01'))
assert series.index[0]==pd.Timestamp('2026-09-01') and series.iloc[-1]==5
assert not review
payload['value'][0]['Desc']='Unrecognized new policy decision'
try:
    updates.parse_policy(json.dumps(payload).encode(),pd.Timestamp('2026-11-01'))
    raise AssertionError('Unparsed recent policy decision accepted')
except ValueError:
    pass
with tempfile.TemporaryDirectory() as temp:
    temp=Path(temp)
    pointer=temp/'active.json'
    with patch.object(updates,'UPDATES',temp/'updates'),patch.object(updates,'POINTER',pointer):
        def fail(*args):raise OSError('Test download failure')
        report=updates.check_sources(fail)
        assert report['status']=='failed'
        assert not pointer.exists()
        assert not (temp/'updates/update.lock').exists()
        assert all(s['status']=='failed' for s in report['sources'])
        # Failed notebook runs must never create the active-data pointer.
        from hashlib import sha256
        import shutil
        stage=temp/'updates'/'20260101T000000000000Z'
        stage.mkdir()
        shutil.copy2(updates.BASE/'prepared_data.csv',stage/'prepared_data.csv')
        shutil.copy2(updates.BASE/'policy_review.csv',stage/'policy_review.csv')
        updates.write_json(stage/'report.json',{'id':stage.name,'status':'ready',
            'base_hash':sha256((updates.active_folder()/'prepared_data.csv').read_bytes()).hexdigest()})
        with patch.object(updates.subprocess,'run',side_effect=RuntimeError('Test model failure')):
            result=updates.publish_update(stage.name)
        assert result['status']=='model_failed' and not pointer.exists()
idx=pd.date_range('2020-01-01',periods=4,freq='MS')
frame=pd.DataFrame({'inflation':[1,2,1,1],'m3':[10,11,12,12]},index=idx)
text=movement_insights(frame,idx,'m3')
assert 'same direction in 1 months' in text and 'opposite directions in 1' in text
assert 'unchanged in 1' in text
assert 'no complete' in movement_insights(frame,idx[:1],'m3')
example=pd.DataFrame({'model':['Example']*3,'actual':[0,5,-5],'estimate':[4,4,-4]})
relative=percentage_error_summary(example).iloc[0]
assert abs(relative.MAPE-20)<1e-10 and relative.Scored_months==2
assert pd.isna(percentage_error_summary(example.iloc[:1]).iloc[0].MAPE)
print('PASS: official series definition, duplicates, Philippine policy dates, unknown decisions, download rollback and data-derived insights.')
