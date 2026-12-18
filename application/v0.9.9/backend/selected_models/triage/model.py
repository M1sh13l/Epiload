"""Frozen EpiLoad Model 1 research prototype, not for clinical use.
Returns a single estimated triage level (1–5). No new product features.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib
from catboost import CatBoostClassifier

ROOT = Path(__file__).resolve().parent
NUM = ['age','pain_score','temp','heart_rate','resp_rate','sys_bp','dias_bp','spo2']
CAT = ['sex','ems_arrival','seen_last_72h','complaint_group']
INPUTS = NUM + ['sex','ems_arrival','seen_last_72h','chief_complaint_text']
LEVELS = np.arange(1,6)

def prepare(frame):
    """Exactly the preprocessing used in the selected experiment; temp input is Fahrenheit."""
    missing = set(INPUTS) - set(frame.columns)
    if missing:
        raise ValueError(f'Missing input fields: {sorted(missing)}')
    d = frame.copy()
    for c in NUM + ['seen_last_72h']:
        d[c] = pd.to_numeric(d[c], errors='raise').astype(float)
    d['temp'] = (d['temp'] - 32) * 5/9
    for c in ['heart_rate','dias_bp','sys_bp','resp_rate','spo2']:
        d.loc[d[c] >= 998,c] = np.nan
    d['complaint_group'] = d.chief_complaint_text.fillna('Unknown').str.split('. ',regex=False).str[0]
    x = d[NUM + CAT].copy()
    x[CAT] = x[CAT].astype('string').fillna('missing').astype(str)
    return x, d.chief_complaint_text.fillna('')

class TriageModel:
    def __init__(self, model_dir=None):
        folder = Path(model_dir) if model_dir else ROOT/'models'
        self.config = json.loads((folder/'config.json').read_text())
        self.cat = CatBoostClassifier().load_model(str(folder/'catboost.cbm'))
        # Load only the trusted, locally supplied artifact; never a user-provided pickle.
        bundle = joblib.load(folder/'text_components.joblib')
        self.vec, self.lr = bundle['vectorizer'], bundle['model']
        if list(self.cat.classes_) != list(LEVELS) or list(self.lr.classes_) != list(LEVELS):
            raise ValueError('Unexpected class ordering')
    def scores(self, frame):
        x, text = prepare(frame)
        q = self.cat.predict_proba(x)
        r = self.lr.predict_proba(self.vec.transform(text))
        w = self.config['text_weight']
        return (1-w)*q+w*r
    def predict_frame(self, frame):
        q = self.scores(frame)
        # The selected five-class decision policy; not a separate alert or risk output.
        return np.where(q[:,:2].sum(1)>=self.config['threshold'],
                        q[:,:2].argmax(1)+1, q[:,2:].argmax(1)+3)
    def predict(self, patient):
        """A single dict in the documented NHAMCS input format; returns an integer 1–5."""
        if not isinstance(patient,dict):
            raise TypeError('patient must be a dictionary')
        return int(self.predict_frame(pd.DataFrame([patient]))[0])
