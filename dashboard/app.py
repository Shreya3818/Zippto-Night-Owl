import re
from pathlib import Path
import pandas as pd, plotly.express as px, streamlit as st

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = pd.Timestamp('2026-09-28')
st.set_page_config(page_title='Zippto Night Owl', layout='wide')

@st.cache_data
def load():
    d = pd.read_csv(ROOT/'data'/'cleaned_orders.zip', parse_dates=['created_ist'])
    d['period'] = d.night.map({True:'Night', False:'Day'})
    return d, pd.read_csv(ROOT/'data'/'experiment_users.csv')

d, users = load()
st.title('ZIPPTO NIGHT OWL – BUSINESS PERFORMANCE DASHBOARD')
s = st.sidebar
cities = s.multiselect('City', sorted(d.city.unique()), default=sorted(d.city.unique()))
lo, hi = d.created_ist.min().date(), d.created_ist.max().date()
dates = s.date_input('Date range (IST)', (LAUNCH.date(), hi), min_value=lo, max_value=hi)
periods = s.multiselect('Night / day', ['Night','Day'], default=['Night','Day'])
groups = s.multiselect('Experiment group', ['free_delivery','control'], default=['free_delivery','control'])
if len(dates) != 2: st.stop()
day = d.created_ist.dt.normalize()
f = d[d.city.isin(cities) & d.period.isin(periods) & d.experiment_group.isin(groups) & day.between(*map(pd.Timestamp, dates))]
if f.empty: st.warning('No orders match these filters.'); st.stop()

night, dayf = f[f.night], f[~f.night]
def money(x): return '–' if pd.isna(x) else f'₹{x:,.2f}'
rep = night.customer_id.value_counts()
kpi = [('Delivered orders', f'{len(f):,}'), ('Night orders', f'{len(night):,}'), ('Night share', f'{100*len(night)/len(f):.2f}%'),
       ('Night repeat rate', f'{100*rep.ge(2).mean():.2f}%' if len(rep) else '–'), ('Night AOV', money(night.gmv.mean())),
       ('Day AOV', money(dayf.gmv.mean())), ('Night CM / order', money(night.contribution.mean())), ('Day CM / order', money(dayf.contribution.mean()))]
for row in (kpi[:4], kpi[4:]):
    for c, (k, v) in zip(st.columns(4), row): c.metric(k, v)
st.caption('Night CM includes the ₹2,300 store-night cost. Default view starts at launch (28 Sep 2026).')

def show(col, fig): col.plotly_chart(fig, width='stretch')
a, b = st.columns(2)
show(a, px.bar(f.groupby([f.created_ist.dt.to_period('W').dt.start_time.rename('week'),'period']).size().rename('orders').reset_index(), x='week', y='orders', color='period', title='1. Night vs day orders by week'))
g = f.assign(net_gmv=f.gmv-f.refund).groupby('city')[['net_gmv','contribution']].sum().reset_index()
show(b, px.bar(g.sort_values('net_gmv', ascending=False), x='city', y='net_gmv', title='2. Net GMV by city'))
c = f.groupby(['city','period']).contribution.mean().reset_index()
show(a, px.bar(c, x='city', y='contribution', color='period', barmode='group', title='3. Contribution margin per order by city'))
show(b, px.line(f.groupby(f.created_ist.dt.hour.rename('hour')).size().rename('orders').reset_index(), x='hour', y='orders', markers=True, title='4. Orders by hour (IST)'))
show(a, px.bar((100*f.groupby('period').on_time.mean()).reset_index(), x='period', y='on_time', title='5. On-time delivery %'))

u = users[users.city.isin(cities) & users.experiment_group.isin(groups)].groupby('experiment_group').users.sum()
post = night[night.since_launch]
if len(u) and len(post):
    per = (post.experiment_group.value_counts()/u).dropna().rename('per_user').rename_axis('group').reset_index()
    show(b, px.bar(per, x='group', y='per_user', title='6. Night orders per assigned user'))
    w = post.groupby([((post.created_ist-LAUNCH).dt.days//7+1).rename('week'),'experiment_group']).size().unstack().div(u)
    if {'free_delivery','control'} <= set(w.columns):
        lift = (100*(w.free_delivery/w.control-1)).rename('lift_pct').reset_index()
        show(a, px.line(lift, x='week', y='lift_pct', markers=True, title='7. Weekly experiment lift % (partial weeks can mislead)'))
    else: a.info('Select both groups to see weekly lift.')
else: b.info('Experiment charts need night orders since launch.')
r = f.groupby('period')[['refund','gmv']].sum()
show(b, px.bar((100*r.refund/r.gmv).rename('refund_rate').reset_index(), x='period', y='refund_rate', title='8. Refund rate % of GMV'))

st.subheader('Ask the data')
st.caption('Rule-based (no AI model). Try: "night aov in Mumbai", "refund rate day Hyderabad", "orders before launch". Uses all data, since launch unless you say otherwise.')
q = st.text_input('Question').lower()
if q:
    x = d if 'all time' in q else d[~d.since_launch] if 'before launch' in q else d[d.since_launch]
    notes = ['all 16 weeks' if 'all time' in q else 'before launch' if 'before launch' in q else 'since launch']
    for city in d.city.unique():
        if city.lower() in q: x = x[x.city==city]; notes.append(city)
    if re.search(r'\bnight\b', q): x = x[x.night]; notes.append('night')
    elif re.search(r'\bday\b', q): x = x[~x.night]; notes.append('day')
    metrics = {'aov':lambda: money(x.gmv.mean()), 'average order':lambda: money(x.gmv.mean()),
      'refund':lambda: f'{100*x.refund.sum()/x.gmv.sum():.2f}%', 'on-time':lambda: f'{100*x.on_time.mean():.2f}%', 'on time':lambda: f'{100*x.on_time.mean():.2f}%',
      'margin':lambda: money(x.contribution.mean())+' per order', 'gmv':lambda: money((x.gmv-x.refund).sum())+' net GMV',
      'repeat':lambda: f'{100*x.customer_id.value_counts().ge(2).mean():.2f}% of customers placed 2+ orders', 'orders':lambda: f'{len(x):,} orders'}
    key = next((k for k in metrics if k in q), None)
    if key is None or x.empty: st.info('I can answer: orders, AOV, GMV, margin, on-time, refund, repeat (optionally with a city, night/day, before launch).')
    else: st.success(f'{metrics[key]()}  ({", ".join(notes)})')
