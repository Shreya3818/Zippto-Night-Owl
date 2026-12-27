"""Experiment, habit check, scenarios, bonus and forecast. Run after data_cleaning.py."""
import numpy as np, pandas as pd
from scipy import stats
from data_cleaning import ROOT, RAW, OUT, DATA, LAUNCH

G = ['free_delivery','control']

def compare(name, frame, col):
    a, b = (frame.loc[frame.experiment_group==g, col].dropna() for g in G)
    r = stats.ttest_ind(a, b, equal_var=False); ci = r.confidence_interval(.95)
    return dict(metric=name, free_delivery=a.mean(), control=b.mean(), difference=a.mean()-b.mean(),
                lift_pct=100*(a.mean()/b.mean()-1) if b.mean() else np.nan, ci95_low=ci.low, ci95_high=ci.high, p_value=r.pvalue)

def run():
    d = pd.read_csv(DATA/'cleaned_orders.csv', parse_dates=['created_ist'])
    cu = pd.read_csv(RAW/'customers.csv', parse_dates=['signup_date']); ex = pd.read_csv(RAW/'experiment_assignment.csv')
    u = ex.merge(cu, on='customer_id', validate='1:1').set_index('customer_id')
    d['var_cm'] = d.net_revenue-d.rider_cost-d.packaging_cost
    post, pre = d[d.since_launch], d[~d.since_launch]; night = post[post.night]
    add = lambda name, s, fill=0: u.__setitem__(name, s.reindex(u.index).fillna(fill) if fill is not None else s.reindex(u.index))
    add('pre_orders', pre.groupby('customer_id').size()); add('pre_aov', pre.groupby('customer_id').gmv.mean(), None)
    add('night_orders', night.groupby('customer_id').size())
    add('night_aov', night.groupby('customer_id').gmv.mean(), None)
    add('night_cm', night.groupby('customer_id').var_cm.sum())
    add('day_orders', post[~post.night].groupby('customer_id').size())
    add('total_cm', post.groupby('customer_id').var_cm.sum())
    u['converted'] = (u.night_orders>0).astype(float)
    u['frequency'] = u.night_orders.where(u.night_orders>0)
    u['repeat'] = (u.night_orders>=2).astype(float).where(u.night_orders>0)
    u['signup_days'] = (LAUNCH-u.signup_date).dt.days
    rows = [compare(*x) for x in [
        ('BALANCE pre-launch orders per user',u,'pre_orders'), ('BALANCE pre-launch AOV',u,'pre_aov'), ('BALANCE days since signup',u,'signup_days'),
        ('Night orders per assigned user',u,'night_orders'), ('Night conversion rate',u,'converted'),
        ('Night orders per night customer',u,'frequency'), ('Night repeat rate',u,'repeat'), ('Night AOV (user mean)',u,'night_aov'),
        ('Night variable CM per assigned user, excl. store cost',u,'night_cm'), ('Day orders per assigned user',u,'day_orders'),
        ('Total variable CM per assigned user since launch',u,'total_cm')]]
    n = u.experiment_group.value_counts()
    for name, p in [('BALANCE sample ratio (chi-square vs 50/50)', stats.chisquare(n[G]).pvalue),
                    ('BALANCE city mix (chi-square)', stats.chi2_contingency(pd.crosstab(u.experiment_group,u.city)).pvalue)]:
        rows.append(dict(metric=name, free_delivery=n[G[0]], control=n[G[1]], p_value=p))
    res = pd.DataFrame(rows); res.to_csv(OUT/'experiment_results.csv', index=False)
    # weekly lift (novelty)
    wk = ((d.created_ist-LAUNCH).dt.days//7+1); d['week']=wk
    weekly=[]
    for w in range(1,9):
        t = d[d.night&(d.week==w)].groupby('customer_id').size()
        f = u[['experiment_group']].assign(k=t.reindex(u.index).fillna(0))
        r = compare(w,f,'k'); base=r['control']
        weekly.append(dict(week=w, free=r['free_delivery'], control=base, lift_pct=r['lift_pct'], lo=100*r['ci95_low']/base, hi=100*r['ci95_high']/base, p_value=r['p_value']))
    weekly = pd.DataFrame(weekly); weekly.to_csv(OUT/'weekly_lift.csv', index=False)
    # habit: users with a night order in weeks 1-2 still ordering at night in weeks 7-8
    early = set(d[d.night&d.week.isin([1,2])].customer_id); late = set(d[d.night&d.week.isin([7,8])].customer_id)
    u['retained'] = pd.Series(u.index.isin(late).astype(float), index=u.index).where(u.index.isin(early))
    habit = pd.DataFrame([compare('Week 1-2 night users active at night in weeks 7-8',u,'retained')]); habit.to_csv(OUT/'habit.csv', index=False)
    # scenarios: 8-week night contribution
    pool = 16*56*2300; city_pool = 4*56*2300
    ctl = night[night.experiment_group=='control']; scale = len(ex)/n['control']
    v = night.groupby('city').var_cm.sum(); vc = ctl.groupby('city').var_cm.sum()*scale   # everyone behaves like control, pays fee
    S = [('Current (as observed)', v.sum()-pool), ('Stop night delivery', 0.0),
         ('A. Charge delivery fee to all', vc.sum()-pool)]
    weak = ['Gurugram','Hyderabad']
    for r in [1.0,0.8,0.6]:
        S.append((f'B. A + 2 night stores each in Gurugram and Hyderabad, {r:.0%} of their orders kept', vc.drop(weak).sum()+r*vc[weak].sum()-pool+city_pool))
    S.append(('C. A + night only in Bengaluru and Mumbai', vc[['Bengaluru','Mumbai']].sum()-2*city_pool))
    for r in [1.0,0.8]:
        S.append((f'D. A + 3 night stores in every city, {r:.0%} of orders kept', r*vc.sum()-.75*pool))
    big = vc['Bengaluru']-city_pool
    for r in [1.0,0.9,0.8]:
        S.append((f'E. A + Bengaluru 4 stores, Mumbai 3, no Gurugram/Hyderabad ({r:.0%} of Mumbai orders kept)', big+r*vc['Mumbai']-.75*city_pool))
    sc = pd.DataFrame(S, columns=['scenario','contribution_8_weeks_inr']); sc['per_year_inr']=sc.contribution_8_weeks_inr*365/56
    sc.round(0).to_csv(OUT/'scenarios.csv', index=False)
    ex.merge(cu,on='customer_id').groupby(['city','experiment_group']).size().rename('users').to_csv(DATA/'experiment_users.csv')
    # bonus 1: day ordering by night customers
    nc = u.night_orders>0; ids = u.index[nc]
    overlap = dict(night_customers=int(nc.sum()), pct_also_day_since_launch=100*u[nc].day_orders.gt(0).mean(),
        day_orders_per_week_pre_night_users=u[nc].pre_orders.mean()/8, day_orders_per_week_post_night_users=u[nc].day_orders.mean()/8,
        day_orders_per_week_pre_others=u[~nc].pre_orders.mean()/8, day_orders_per_week_post_others=u[~nc].day_orders.mean()/8)
    pd.Series(overlap).to_csv(OUT/'night_day_overlap.csv', header=['value'])
    # bonus 2: forecast
    s = night.groupby(night.created_ist.dt.normalize()).size().asfreq('D', fill_value=0)
    def fit(train, idx, method):
        base = train.iloc[-28:]; dow = base.groupby(base.index.dayofweek).mean()/base.mean()
        level = np.repeat(base.mean(), len(idx))
        if method=='linear trend':
            y = train/train.index.dayofweek.map(dow); m,c = np.polyfit(np.arange(len(y)), y, 1); level = c+m*np.arange(len(train),len(train)+len(idx))
        return pd.Series(level*idx.dayofweek.map(dow).values, idx)
    mape = {m: float((abs(fit(s[:-14], s.index[-14:], m)-s[-14:])/s[-14:]).mean()*100) for m in ['flat level','linear trend']}
    best = min(mape, key=mape.get)
    idx = pd.date_range(s.index[-1]+pd.Timedelta(days=1), periods=28)
    f = fit(s, idx, best); e = (s[-14:]-fit(s[:-14], s.index[-14:], best)); sd = float(np.sqrt((e**2).mean()))
    pd.DataFrame(dict(date=idx.date, forecast=f.round(0).values, low=(f-1.96*sd).round(0).values, high=(f+1.96*sd).round(0).values,
                      method=best, holdout_mape_pct=round(mape[best],1))).to_csv(OUT/'forecast.csv', index=False)
    for t in (res, weekly, habit, sc): print(t.round(4).to_string(index=False))
    print(overlap, mape, best, f.resample('7D').sum().round().tolist())
    wcm = d[d.night&d.since_launch].groupby('week').contribution.sum(); print(wcm.round())

if __name__ == '__main__':
    run()
