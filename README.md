# Zippto Night Owl: midnight-to-4 AM delivery analysis

**Recommendation: continue with limited changes.** Charge the night delivery fee, stop night delivery in Gurugram and Hyderabad, keep Bengaluru, test 3 stores in Mumbai, and stop altogether if night contribution is still negative after 8 weeks.

| Since 28 Sep 2026 | Night | Day |
|---|---|---|
| Average order value | ₹475.08 | ₹575.30 |
| On-time | 80.31% | 66.58% |
| Contribution per order | ₹-24.36 | ₹94.88 |

Free delivery: +14.9% night orders per user over 8 weeks, falling to 0.0% in week 8.

## Run
Put the competition files in `data/raw/` (not committed), then from the project root:

    pip install -r requirements.txt
    python src/data_cleaning.py
    python src/analysis.py
    python src/experiment_analysis.py
    python src/report.py
    streamlit run dashboard/app.py

The dashboard needs only `data/cleaned_orders.csv` and `data/experiment_users.csv`.

## Assumptions
All 16 night-enabled stores are live for all 56 nights; refunds are deducted before the 22% margin; scenario figures are estimates based on control-group behaviour.

## Publish on GitHub
Check first that the competition allows the data to be public. If not, add `data/*.csv` to `.gitignore` (the hosted dashboard then needs another data source).

1. Create an empty public repository on github.com, for example `zippto-night-owl`.
2. Use git, not the web uploader: `cleaned_orders.csv` is about 62 MB (web limit 25 MB; GitHub warns above 50 MB and rejects above 100 MB).

       cd Zippto_Night_Owl
       git init
       git add .
       git commit -m "Zippto Night Owl analysis"
       git branch -M main
       git remote add origin https://github.com/YOUR_USERNAME/zippto-night-owl.git
       git push -u origin main

## Deploy the dashboard (Streamlit Community Cloud)
1. Sign in at share.streamlit.io with GitHub.
2. Create an app, choose the repository, branch `main`, main file `dashboard/app.py`.
3. Deploy, then add the app link to this README.
