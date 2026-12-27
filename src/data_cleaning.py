"""Clean raw orders. Run from the project root: python src/data_cleaning.py"""
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, DATA, OUT = ROOT/'data'/'raw', ROOT/'data', ROOT/'outputs'
LAUNCH = pd.Timestamp('2026-09-28')
CITY = {'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','mumbai':'Mumbai','bombay':'Mumbai',
        'gurugram':'Gurugram','gurgaon':'Gurugram','hyderabad':'Hyderabad','hyd':'Hyderabad'}

def clean():
    o = pd.read_csv(RAW/'orders.csv')
    stores, exp = pd.read_csv(RAW/'stores.csv'), pd.read_csv(RAW/'experiment_assignment.csv')
    cost = json.load(open(RAW/'cost_sheet.json'))
    rider = pd.read_csv(RAW/'cost_rider_by_hour.csv').set_index('hour').rider_cost_per_order
    log = {'raw_rows': len(o), 'missing_delivered_minutes': int(o.delivered_minutes.isna().sum()),
           'missing_promo_code (means no promo)': int(o.promo_code.isna().sum())}
    utc = o.created_at.str.endswith('Z'); log['utc_rows'] = int(utc.sum())
    t = pd.to_datetime(o.created_at.str.rstrip('Z').str.replace('T',' '))
    o['created_ist'] = t + pd.to_timedelta(np.where(utc, 330, 0), unit='m')
    o['city'] = o.city.str.strip().str.lower().map(CITY)
    assert o.city.notna().all(), 'unmapped city spelling'
    # duplicates share order_id and status; they differ only in city spelling / timestamp encoding
    n = len(o); o = o.drop_duplicates(['order_id','status']); log['duplicate_rows_removed'] = n-len(o)
    log['test_rows_removed'] = int(o.is_test.sum()); o = o[~o.is_test]
    log['cancelled_rows_excluded'] = int((o.status=='CANCELLED').sum())
    ref = o[o.status=='REFUNDED'].assign(order_id=lambda x: x.order_id.str.removesuffix('-R'))
    log['refund_rows_linked'] = len(ref)
    d = o[o.status=='DELIVERED'].copy()
    assert ref.order_id.isin(d.order_id).all(), 'orphan refund'
    d['refund'] = d.order_id.map(-ref.groupby('order_id').gmv.sum()).fillna(0)
    log['final_delivered_orders'] = len(d)
    log['invalid_delivered_rows (gmv<=0 or no delivery time)'] = int(((d.gmv<=0)|d.delivered_minutes.isna()).sum())
    d['night'] = d.created_ist.dt.hour < 4
    d['since_launch'] = d.created_ist >= LAUNCH
    d['on_time'] = d.delivered_minutes <= d.promised_minutes
    d = d.merge(stores[['store_id','night_enabled']], on='store_id', how='left', validate='m:1')
    d = d.merge(exp[['customer_id','experiment_group']], on='customer_id', how='left', validate='m:1')
    assert d.night_enabled.notna().all()
    d['net_revenue'] = cost['gross_margin_on_goods']*(d.gmv-d.discount-d.refund) + d.delivery_fee
    d['rider_cost'] = d.created_ist.dt.hour.map(rider)
    d['packaging_cost'] = cost['packaging_cost_per_order']
    # Night store cost: every night-enabled store x every night since launch (zero-order nights included).
    # Assumption: all night_enabled stores were enabled from launch (no enablement dates in the data).
    nights = d.loc[d.night&d.since_launch,'created_ist'].dt.date.nunique()
    assert nights == (d.loc[d.night&d.since_launch,'created_ist'].max().normalize()-LAUNCH).days+1
    n_stores = int(stores.night_enabled.sum())
    pool = n_stores*nights*cost['night_store_cost_per_store_per_night_inr']
    mask = d.night & d.since_launch
    used = len(d[mask].groupby(['store_id', d.created_ist.dt.date]))
    log.update(night_enabled_stores=n_stores, nights_since_launch=nights, empty_store_nights=n_stores*nights-used,
               night_store_cost_total=pool)
    # per-order allocation by store-night; cost of empty store-nights is spread over all night orders
    key = d.created_ist.dt.strftime('%Y-%m-%d')+d.store_id
    per = cost['night_store_cost_per_store_per_night_inr']
    d['store_cost'] = np.where(mask, per/key.map(key[mask].value_counts()), 0.0)
    d.loc[mask,'store_cost'] += (pool-used*per)/mask.sum()
    d['contribution'] = d.net_revenue-d.rider_cost-d.packaging_cost-d.store_cost
    d.to_csv(DATA/'cleaned_orders.csv', index=False)
    pd.Series(log, name='value').rename_axis('check').to_csv(OUT/'cleaning_log.csv')
    return d, log

if __name__ == '__main__':
    print(pd.Series(clean()[1]).to_string())
