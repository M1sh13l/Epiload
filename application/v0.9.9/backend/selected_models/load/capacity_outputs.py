"""Research-only Model 2 output adapter; no model training or clinical decisions.
All seven-day forecasts start after the latest observed end-of-day snapshot.
Pass only predictions validated for the SAME hospital and department.
Admissions/departures are optional separate forecasts, not inferred from occupancy.
"""
from datetime import date, timedelta
from math import isfinite


def _number(value, name, positive=False):
    if isinstance(value, bool):
        raise ValueError(f'{name}: expected numeric count')
    value = float(value)
    if not isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(f'{name}: invalid value')
    return value


def _series(values, name, positive=False):
    if values is None:
        return None
    if len(values) != 7:
        raise ValueError(f'{name}: exactly seven days required')
    return [_number(v, name, positive) for v in values]


def capacity_forecast(*, as_of, occupied_now, staffed_now, occupancy_forecast=None,
                      admissions=None, discharges=None, other_net_flow=None,
                      future_staffed=None, pressure_threshold=0.90,
                      occupancy_kind='occupied', hospital_id=None, department=None):
    """Format a direct forecast, or explicitly supplied, reconciled flow forecast.
    occupancy_kind='occupied' means census, not unmet demand; 'demand' means
    an unconstrained bed-demand estimate. Direct occupancy is preferred.
    Flow mode requires discharges plus other_net_flow explicitly (including net
    transfers/deaths/other movements not already included). Do not double count.
    Threshold is a configurable example, not a clinical standard.
    """
    day = date.fromisoformat(as_of)
    occ0 = _number(occupied_now, 'occupied_now')
    cap0 = _number(staffed_now, 'staffed_now', True)
    threshold = float(pressure_threshold)
    if not 0 < threshold <= 1:
        raise ValueError('pressure_threshold must be in (0,1]')
    if occupancy_kind not in ('occupied', 'demand'):
        raise ValueError('occupancy_kind must be occupied or demand')
    direct = _series(occupancy_forecast, 'occupancy_forecast')
    a = _series(admissions, 'admissions')
    d = _series(discharges, 'discharges')
    cap = _series(future_staffed, 'future_staffed', True) or [cap0]*7
    if other_net_flow is not None:
        if len(other_net_flow) != 7 or not all(isfinite(float(v)) for v in other_net_flow):
            raise ValueError('other_net_flow: seven finite signed counts required')
        other_net_flow = list(map(float, other_net_flow))
    if direct is None:
        if a is None or d is None or other_net_flow is None:
            raise ValueError('Need direct occupancy or all reconciled flow forecasts; missing is not zero')
        direct = []
        v = occ0
        for i in range(7):
            v += a[i] - d[i] + other_net_flow[i]
            if v < 0:
                raise ValueError('inconsistent flow forecast: negative census')
            direct.append(v)
        mode = 'patient_flow'
    else:
        mode = 'direct'
    rows=[]
    for i,(v,c) in enumerate(zip(direct,cap)):
        rate=v/c
        rows.append(dict(date=(day+timedelta(days=i+1)).isoformat(), horizon=i+1,
                         admissions=None if a is None else a[i],
                         discharges=None if d is None else d[i],
                         forecast_bed_count=v, operational_beds=c,
                         available_beds=max(0,c-v), occupancy_or_demand_pct=100*rate,
                         projected_unmet_demand=max(0,v-c) if occupancy_kind=='demand' else None,
                         pressure_warning=rate>=threshold, capacity_reached=rate>=1))
    peak=max(rows,key=lambda x:x['occupancy_or_demand_pct'])
    bed_peak=max(rows,key=lambda x:x['forecast_bed_count'])
    return dict(hospital_id=hospital_id, department=department, as_of=as_of,
                occupied_now=occ0, operational_beds_now=cap0,
                available_now=max(0,cap0-occ0), mode=mode, forecast_kind=occupancy_kind,
                capacity_assumed_constant=future_staffed is None,
                pressure_threshold=threshold, research_only=True,
                peak_pressure_day=peak['date'], peak_pressure_pct=peak['occupancy_or_demand_pct'],
                peak_bed_day=bed_peak['date'], peak_bed_count=bed_peak['forecast_bed_count'],
                first_pressure_day=next((x['date'] for x in rows if x['pressure_warning']),None),
                first_capacity_day=next((x['date'] for x in rows if x['capacity_reached']),None),
                days=rows, limitations=['Expected daily snapshots, not within-day peaks.',
                    'Actual staffed capacity and bed readiness must be verified.',
                    'Missing admissions or discharges are null, not zero.',
                    'Direct census forecasts cannot establish unconstrained unmet demand.'])
