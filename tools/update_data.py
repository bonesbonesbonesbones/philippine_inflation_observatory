"""Check official sources; optionally publish explicitly reviewed changes."""
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.updates import check_sources, publish_update, active_folder, write_json, UPDATES
from src.maintenance import review_status
import pandas as pd

parser=argparse.ArgumentParser(description=__doc__)
mode=parser.add_mutually_exclusive_group()
mode.add_argument('--publish',metavar='UPDATE_ID',help='Publish a previously reviewed update ID; otherwise only check sources.')
mode.add_argument('--auto',action='store_true',help='Check sources and automatically refit/publish validated changes. Does not change model selection.')
args=parser.parse_args()
report=publish_update(args.publish) if args.publish else check_sources()
if args.auto and report['status']=='ready':
    report=publish_update(report['id'])
folder=active_folder()
review=review_status(pd.read_csv(folder/'prepared_data.csv',parse_dates=['date']).set_index('date'),json.loads((folder/'model.json').read_text()))
write_json(UPDATES/'maintenance_status.json',review)
report['model_review']=review
print(json.dumps(report,indent=2))
raise SystemExit(1 if report['status'] in ('failed','model_failed') else 0)
