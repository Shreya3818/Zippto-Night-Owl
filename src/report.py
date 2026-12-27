"""Builds reports/*.pdf from the files in outputs/. Run last."""
import io, pandas as pd, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph as P, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics; from reportlab.pdfbase.ttfonts import TTFont
from data_cleaning import ROOT, OUT, DATA, LAUNCH

F = matplotlib.get_data_path()+'/fonts/ttf/'
pdfmetrics.registerFont(TTFont('R',F+'DejaVuSans.ttf')); pdfmetrics.registerFont(TTFont('B',F+'DejaVuSans-Bold.ttf'))
pdfmetrics.registerFontFamily('R',normal='R',bold='B',italic='R',boldItalic='B')
NAVY = colors.HexColor('#14284b')
ss = getSampleStyleSheet()
for n in ['Normal','Title','Heading1','Heading2']:
    ss[n].fontName = 'R' if n=='Normal' else 'B'; ss[n].textColor = NAVY if n!='Normal' else colors.black
ss['Normal'].fontSize=9; ss['Normal'].leading=13; ss['Normal'].spaceAfter=5
small = ParagraphStyle('s',parent=ss['Normal'],fontSize=7.5,leading=10,spaceAfter=0)
p = lambda t,s='Normal': P(t, ss[s])
def table(rows, widths):
    t = Table([[P(str(c),small) for c in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.4,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dbe4f3')),('VALIGN',(0,0),(-1,-1),'TOP')])); return t
def chart(draw, w=470, h=190):
    fig, ax = plt.subplots(figsize=(w/72,h/72)); draw(ax); fig.tight_layout(); b=io.BytesIO(); fig.savefig(b,dpi=170); plt.close(fig); b.seek(0); return Image(b,w,h)
lakh = lambda x: f'{"-" if x<0 else "+"}₹{abs(x)/1e5:,.1f} lakh'

d = pd.read_csv(DATA/'cleaned_orders.csv', parse_dates=['created_ist']); x = d[d.since_launch]
read = lambda n: pd.read_csv(OUT/f'{n}.csv')
ans, res, wk, sc, hab, fc, log, ov = map(read, ['answers','experiment_results','weekly_lift','scenarios','habit','forecast','cleaning_log','night_day_overlap'])
night = x[x.night]; full = (night.contribution-0.78*night.refund).mean(); noref=(night.contribution+0.22*night.refund).mean()

DECISION = '<b>Decision: continue night delivery with limited changes.</b> Charge the delivery fee at night now. Stop night delivery in Gurugram and Hyderabad. Keep Bengaluru (4 stores). Test 3 night stores instead of 4 in Mumbai. Review after 8 weeks, and stop altogether if night contribution is still negative.'
FIND = ['<b>Night loses money.</b> Contribution is ₹-24.36 per night order against ₹94.88 by day: ₹-7.1 lakh over 8 weeks (about ₹-47 lakh a year at this rate). Before the store-night cost night earns about ₹46 per order; the store cost is about ₹70.',
 '<b>Losses are concentrated.</b> Per night order: Bengaluru ₹-4.69, Mumbai ₹-12.34, Gurugram ₹-53.49, Hyderabad ₹-54.67.',
 '<b>The free-delivery lift faded.</b> Night orders per user were 14.9% higher over 8 weeks, but the weekly lift fell from 36.6% (week 1) to 0.0% (week 8). Activity in weeks 7–8 among early night users was no higher (53.1% v 54.3%).']
RISK = ['Scenario results are estimates, not measurements: they assume control-group behaviour once the fee applies, and unchanged demand in Bengaluru.',
 f'The margin of safety is thin. If a refund costs its full value rather than 22% of it, night contribution is ₹{full:.2f} per order, not ₹-24.36.',
 'Closing two cities may hurt brand and retention there. Night users\' day ordering did not rise after launch, but the effect of withdrawal has not been tested.']
NEXT = ['Week 0: end free delivery; give affected customers clear notice.','Weeks 1–2: close night shifts in Gurugram and Hyderabad; pick the Mumbai store to close using coverage and travel-time data.',
 'Weekly: track night contribution per order by store, orders per store-night, on-time % and day orders of former night users.','Week 8: continue only if night contribution is positive after store cost.']
bul = lambda l: [p('• '+t) for t in l]
sct = [['Scenario (8 weeks)','Contribution','Per year']]+[[r.scenario,lakh(r.contribution_8_weeks_inr),lakh(r.per_year_inr)] for r in sc.itertuples()]
def doc(name, story): SimpleDocTemplate(str(ROOT/'reports'/name),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=36,bottomMargin=36).build(story)

doc('CFO_Recommendation.pdf', [p('Zippto Night Owl: recommendation to the CFO','Title'), p('Night = 00:00–04:00 IST. Data: 28 Sep to 22 Nov 2026 (8 weeks), delivered orders.'), p(DECISION),
 p('Situation','Heading2'), p('Night delivery is 16.9% of orders since launch. Finance sees cash burn; Growth sees habit formation from free delivery.'),
 p('Three findings','Heading2'), *bul(FIND), p('Financial implications','Heading2'),
 table([sct[0]]+[sct[i] for i in (1,2,3,len(sct)-2)], [320,95,95]),
 p('The recommended plan turns a ₹47 lakh annual loss into a gain of about ₹6 lakh. That is close to break-even: stopping night delivery is the safer choice if the business will not act on the changes.'),
 p('Risks','Heading2'), *bul(RISK), p('Next steps','Heading2'), *bul(NEXT)])

def c_week(ax):
    g=x.groupby([(x.created_ist-LAUNCH).dt.days//7+1,'night']).size().unstack(); g.columns=['Day','Night']; g.plot.bar(ax=ax,title='Orders by week since launch'); ax.set_xlabel('week')
def c_city(ax): x.groupby(['city','night']).contribution.mean().unstack().rename(columns={False:'Day',True:'Night'}).plot.bar(ax=ax,title='Contribution per order (₹)'); ax.set_xlabel(''); ax.tick_params(axis='x',rotation=0); ax.axhline(0,color='k',lw=.6)
def c_hour(ax): x.groupby(x.created_ist.dt.hour).size().plot.bar(ax=ax,title='Orders by IST hour'); ax.set_xlabel('hour')
def c_lift(ax): ax.errorbar(wk.week,wk.lift_pct,yerr=[wk.lift_pct-wk.lo,wk.hi-wk.lift_pct],marker='o',capsize=3); ax.axhline(0,color='k',lw=.6); ax.set_title('Weekly night-order lift, free v control (%, 95% CI)')
def c_fc(ax):
    s=night.groupby(night.created_ist.dt.normalize()).size(); t=pd.to_datetime(fc.date); ax.plot(s.index,s.values,label='actual'); ax.plot(t,fc.forecast,label='forecast'); ax.fill_between(t,fc.low,fc.high,alpha=.25); ax.legend(); ax.set_title('Daily night orders: 4-week forecast'); ax.tick_params(axis='x',labelsize=7)

exp = [['Metric','Free','Control','Lift %','95% CI of difference','p']]
for r in res.itertuples():
    exp.append([r.metric, f'{r.free_delivery:,.4g}', f'{r.control:,.4g}', '' if pd.isna(r.lift_pct) else f'{r.lift_pct:+.1f}', '' if pd.isna(r.ci95_low) else f'{r.ci95_low:.3f} to {r.ci95_high:.3f}', f'{r.p_value:.3g}'])
econ = read('econ_night_day'); ec=[['Period','Orders','Net revenue','Rider cost','Packaging','Store cost','Contribution','CM/order']]+[[('Night' if v else 'Day') if i==0 else f'{v:,.0f}' if abs(v)>1000 else f'{v:,.2f}' for i,v in enumerate(r)] for r in econ.values.tolist()]
ov = dict(ov.values.tolist())
story = [Spacer(1,220), p('Zippto Night Owl','Title'), p('Midnight-to-4 AM delivery: business analysis and recommendation','Title'), p('India AI Open, Round 2, Data Analyst (Build) · December 2026'), PageBreak(),
 p('1. Executive summary','Heading1'), p(DECISION), *bul(FIND),
 p('2. Business problem','Heading1'), p('Zippto launched night delivery on 28 September 2026 in four cities through 16 of its 28 stores. Should it continue, change or stop?'),
 p('3. Data cleaning','Heading1'), p('Timestamps ending in Z (legacy_pos) are UTC and were shifted +5:30. City spellings were mapped to four names. Duplicates share order_id and status and differ only in spelling or time format. Test rows (is_test) and cancelled orders were removed. Refund rows (order_id ending -R) were linked to the original order and take its date and night/day class. Missing delivery minutes occur only on non-delivered rows; a missing promo code means no promo.'),
 table([['Check','Value']]+[[r.check, f'{r.value:,.0f}'] for r in log.itertuples()], [360,150]), PageBreak(),
 p('4. The 12 answers','Heading1'), p('Python expressions and SQL for each are in outputs/answers.csv and sql/all_12_queries.sql. SQL and pandas results match.'),
 table([['#','Question','Answer','Interpretation']]+[[r.q,r.question.replace('**',''),r.answer,r.interpretation] for r in ans.itertuples()], [24,173,150,163]), PageBreak(),
 p('5. Unit economics (since launch)','Heading1'), p('Net revenue = 22% × (GMV − discount − refunds) + delivery fee. Contribution = net revenue − rider cost − ₹7 packaging − store cost. Store cost: 16 stores × 56 nights × ₹2,300 = ₹20.6 lakh (no empty store-nights occurred). No enablement dates are given, so all 16 night-enabled stores are assumed live from launch.'),
 table(ec,[64]*len(ec[0])), Spacer(1,6), p(f'Sensitivity, night contribution per order: refunds ignored (cost sheet note) ₹{noref:.2f}; used here ₹-24.36; refunds lost in full ₹{full:.2f}. Hourly and store detail: outputs/econ_hour.csv and econ_store.csv.'),
 chart(c_city), chart(c_hour), chart(c_week), PageBreak(),
 p('6. Experiment analysis','Heading1'), p('42,000 customers were assigned on launch day. Night delivery fees confirm compliance: ₹0 for every free-delivery night order, ₹25 for every control one. Sample ratio, city mix, pre-launch orders and AOV are balanced. Days since signup differ by 3 days (p = 0.009), a very small gap. The method is an intention-to-treat comparison with Welch t-tests (binary rates included) and chi-square balance checks; users with no orders count as zero. The assignment procedure itself is not documented, so randomisation is supported by balance but not proven. p-values are not adjusted for multiple tests. Night orders per night customer, repeat rate and AOV are conditional on ordering and are descriptive only.'),
 table(exp,[180,55,55,42,118,60]), chart(c_lift),
 p(f'Habit: {hab.free_delivery[0]:.1%} of early free-delivery night users and {hab.control[0]:.1%} of control ones ordered at night in weeks 7–8. The data support a temporary demand lift, not a lasting habit. Night variable contribution per assigned user was 33% lower with free delivery.'),
 p('7. Recommendation and scenarios','Heading1'), p(DECISION), table(sct,[320,95,95]),
 p('Scenarios apply control-group behaviour to all 42,000 users. Those that trim stores assume the stated share of orders moves to remaining stores; capacity and travel time are not in the data. Annual figures are 8 weeks × 365/56.'),
 p('Risks','Heading2'), *bul(RISK), p('Next steps','Heading2'), *bul(NEXT),
 p('8. Bonus analysis','Heading1'), p(f'{ov["pct_also_day_since_launch"]:.1f}% of {ov["night_customers"]:,.0f} night customers also ordered by day since launch. Their weekly day orders per customer were {ov["day_orders_per_week_pre_night_users"]:.3f} before launch and {ov["day_orders_per_week_post_night_users"]:.3f} after (others: {ov["day_orders_per_week_pre_others"]:.3f} and {ov["day_orders_per_week_post_others"]:.3f}), so there is no sign of cannibalisation or a halo. This comparison is descriptive because night users selected themselves.'),
 chart(c_fc), p(f'Method: {fc.method[0]} of the last 28 days with a day-of-week pattern; 14-day holdout error (MAPE) {fc.holdout_mape_pct[0]}%. It beat a linear trend. Limits: only 8 weeks of history, no holidays or weather, the band is approximate, and it assumes current pricing and coverage, so it does not apply after the recommended changes.'),
 p('The dashboard includes a rule-based “Ask the data” box for simple questions.'),
 p('9. AI judgment','Heading1'), p('An AI assistant (Claude) profiled the data, wrote the code, ran it and drafted this report. Verification: all 12 answers were computed separately in pandas and in SQL from the raw files and compared by assertion; orphan refunds, unmapped cities and many-to-many joins are also asserted. Both routes follow the same definitions, so this does not test the definitions.'),
 p('A real error caught: the first refund-linkage check matched none of the refunds to an order because refund IDs carry an -R suffix. Joining on order_id as stored would have reported a 0% refund rate. Stripping the suffix linked all 10,005. A related trap: refund rows are stamped 6 hours after the order, so dating them by their own time would move night refunds into day.'),
 p('Still needs human judgment: the store enablement dates, how refunds hit margin, and whether closing cities is acceptable commercially. No independent human review is recorded here; the participant should complete one before submitting.'),
 p('10. References and assumptions','Heading1'), p('Sources: Zippto Night Owl dataset v1.1 (orders, customers, stores, experiment assignment, rider cost, cost_sheet.json, questions.md, README). No external data. Assumptions: night-enabled stores live on all 56 nights; refunds reduce goods margin at 22%; cancelled orders carry no cost; AOV is GMV before discount and refunds; net GMV is GMV less refunds.')]
doc('Final_Project_Report.pdf', story)
