"""12 questions (pandas, cross-checked in SQL) and unit economics. Run: python src/analysis.py"""
import json, re, sqlite3
import numpy as np, pandas as pd
from data_cleaning import clean, ROOT, RAW, OUT

QUESTIONS = [l.split('. ',1)[1].strip() for l in open(RAW/'questions.md', encoding='utf-8') if re.match(r'\d+\. ', l)]
S = "d[d.since_launch]"
PY = [
 "len(d)",
 f"(x:={S}).groupby('city').apply(lambda g:(g.gmv-g.refund).sum()).sort_values(ascending=False).round(2).to_dict()",
 f"round(100*{S}.night.mean(),2)",
 f"{S}.groupby('night').gmv.mean().round(2).to_dict()",
 f"(100*{S}.groupby('night').on_time.mean()).round(2).to_dict()",
 f"{S}.groupby('night').contribution.mean().round(2).to_dict()",
 f"{S}[{S}.night].groupby('city').contribution.mean().sort_values().round(2).to_dict()",
 f"round(100*{S}[{S}.night].customer_id.value_counts().ge(2).mean(),2)",
 f"{S}.groupby('night')[['refund','gmv']].sum().pipe(lambda g:(100*g.refund/g.gmv).round(2)).to_dict()",
 "log['duplicate_rows_removed']",
 "log['utc_rows']",
 f"({S}[{S}.night].experiment_group.value_counts()/users).round(4).to_dict()",
]
def nd(v, unit='', pre=''):
    return f"Night {pre}{v[True]:,.2f}{unit}; Day {pre}{v[False]:,.2f}{unit}"

def run():
    d, log = clean()
    users = pd.read_csv(RAW/'experiment_assignment.csv').experiment_group.value_counts()
    env = dict(d=d, log=log, users=users)
    v = [eval(e, env) for e in PY]
    lift = 100*(v[11]['free_delivery']/v[11]['control']-1)
    city = v[6]; worst = min(city, key=city.get)
    ans = [f"{v[0]:,}", '; '.join(f"{i}. {c} Rs {x:,.0f}" for i,(c,x) in enumerate(v[1].items(),1)),
      f"{v[2]}%", nd(v[3], pre='Rs '), nd(v[4],'%'), nd(v[5], pre='Rs '), f"{worst} (Rs {city[worst]:.2f} per night order)",
      f"{v[7]}%", nd(v[8],'%'), f"{v[9]:,}", f"{v[10]:,}",
      f"Free delivery {v[11]['free_delivery']:.4f}; control {v[11]['control']:.4f}; lift {lift:+.2f}%"]
    why = [
      "Clean base for all order metrics; refunds, cancellations, tests and duplicates are not counted as orders.",
      "Largest cities carry most of the value; size alone does not show night profitability.",
      "Night is a meaningful but minority share of demand.",
      "Night baskets are compared with day baskets; a smaller basket cannot absorb higher night costs.",
      "Shows whether the night service promise holds relative to day.",
      "Night loses money per order after fixed store cost, while day is profitable." if v[5][True]<0 else "Night covers its costs.",
      "First place to fix or withdraw coverage.",
      "Share of night users who came back. It does not by itself prove free delivery caused a habit.",
      "Compares quality/leakage between periods; refunds are dated by the original order.",
      "Would otherwise inflate orders and GMV.",
      "Without +5:30 conversion, night and day would be misclassified.",
      "Average lift over the whole window hides the weekly trend (see experiment analysis)."]
    # SQL cross-check on the raw files
    con = sqlite3.connect(':memory:')
    for t in ['orders','stores','experiment_assignment','cost_rider_by_hour']:
        pd.read_csv(RAW/f'{t}.csv').to_sql(t, con, index=False)
    sql = (ROOT/'sql'/'all_12_queries.sql').read_text()
    head, *parts = re.split(r'\n-- Q\d+\n', sql)
    con.executescript(head)
    res = [pd.read_sql(p, con) for p in parts]
    def close(a,b): assert np.allclose(a,b,atol=0.02), (a,b)
    close(res[0].iloc[0,0], v[0]); close(res[1].net_gmv, list(v[1].values())); close(res[2].iloc[0,0], v[2])
    for i in (3,4,5,8): close(res[i].iloc[:,1], [v[i][True], v[i][False]])
    close(res[6].iloc[:,1], list(v[6].values())); assert res[6].city[0]==worst
    close(res[7].iloc[0,0], v[7]); close(res[9].iloc[0,0], v[9]); close(res[10].iloc[0,0], v[10])
    s = res[11].set_index('g'); close(s.night_orders_per_user, [v[11][g] for g in s.index]); close(s.lift_pct['free_delivery'], lift)
    pd.DataFrame(dict(q=range(1,13), question=QUESTIONS, answer=ans, python=PY, sql=parts, interpretation=why)).to_csv(OUT/'answers.csv', index=False)
    # unit economics, since launch
    x = d[d.since_launch]
    def econ(keys):
        g = x.groupby(keys)
        t = g[['net_revenue','rider_cost','packaging_cost','store_cost','contribution']].sum()
        t.insert(0,'orders',g.size()); t['cm_per_order']=t.contribution/t.orders
        return t.round(2)
    for name, keys in [('econ_night_day','night'),('econ_city',['city','night']),('econ_hour',x.created_ist.dt.hour.rename('hour')),('econ_store',['city','store_id','night'])]:
        econ(keys).to_csv(OUT/f'{name}.csv')
    print(pd.DataFrame(dict(q=range(1,13),a=ans)).to_string(index=False, max_colwidth=200))
    print('SQL matches pandas on all 12'); print(econ('night').T); print(econ(['city','night']))
    print(econ(x.created_ist.dt.hour.rename('hour')).head(6))
    st = econ(['city','store_id','night']).xs(True,level='night'); print(st[['orders','cm_per_order','contribution']])
    base = d[(~d.night)&d.since_launch].contribution.sum(); print('without refunds deducted, night cm', (x[x.night].contribution+0.22*x[x.night].refund).mean())

if __name__ == '__main__':
    run()
