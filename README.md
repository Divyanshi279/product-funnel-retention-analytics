# Product Funnel & Retention Analytics

Hi, I'm Divyanshi, a final-year B.Tech student interested in business and
data analytics. I built this project because I wanted to practise the
kind of analysis a product team actually asks for: where do new users
drop off, which channels bring users who stay, and what should be fixed
first?

I modelled it on a portfolio platform, where a user signs up, creates a
profile, makes a portfolio, publishes it, shares it, and hopefully gets
an enquiry or upgrades. One honest note: the data is **synthetic**. I
generated it with `generate_data.py` (seed 42), so it is not any real
company's data and I'm not claiming any business impact. The point of
the project is the metric definitions, the analysis, and the decisions
that come out of it. Since the seed is fixed, all numbers below can be
recomputed by running the code.

## Main numbers

| Metric | Result |
|---|---:|
| Users analysed | 14,000 sign-ups, 189,142 events |
| Activation rate (published within 7 days) | **32.2%** |
| Published a portfolio (ever) | 33.6% of sign-ups |
| Converted (first enquiry / paid upgrade) | 6.1% of sign-ups |
| Median time sign-up → publish | 38.8 hours |
| Retention W1 / W4 / W8 | 56.9% / 32.3% / 17.9% |
| W4 retention, activated vs not | **49.6% vs 24.1%** |

## The funnel

```
sign_up → profile_created → portfolio_created → portfolio_published
        → portfolio_shared → converted
```

"Converted" means the user got a first enquiry through their portfolio
or upgraded to a paid plan.

![Activation funnel](outputs/funnel.svg)

| Step | Users | % of sign-ups | Step conversion |
|---|---:|---:|---:|
| Signed up | 14,000 | 100.0% | — |
| Profile created | 11,021 | 78.7% | 78.7% |
| Portfolio created | 6,677 | 47.7% | **60.6%** |
| Portfolio published | 4,698 | 33.6% | 70.4% |
| Portfolio shared | 2,297 | 16.4% | 48.9% |
| Converted | 853 | 6.1% | 37.1% |

## KPI definitions

| KPI | Definition |
|---|---|
| Activation rate | % of sign-ups who publish a portfolio within 7 days |
| Step conversion | Users reaching step *n* ÷ users reaching step *n−1* |
| Cohort retention W*k* | % of a weekly sign-up cohort with ≥1 session in week *k* after their sign-up week (W0 = sign-up week) |
| Channel quality | Activation, publish and conversion rates **plus** W4/W8 retention per channel — never volume alone |
| WAU | Distinct users with ≥1 session in a calendar week |
| Time to publish | Median hours from sign-up to first publish (publishers only) |

## About the data and method

`generate_data.py` creates 14,000 users over 18 weekly cohorts
(1 Jun – 4 Oct 2026), each with a channel, campaign, device, segment and
country, plus 189,142 events (funnel steps, sessions, portfolio
edits/views). I made channels differ in volume, conversion and
retention, made mobile harder at the portfolio-building steps, and made
activity decay over time, slower for activated users. These are my
modelling assumptions, written openly in the generator — the analysis
then has to find them in the data.

I used Python/pandas in `analysis.py` for the funnel, cohort retention,
channel quality and weekly growth, and wrote the core metrics again in
SQL (`sql/metrics.sql`, SQLite, with `LAG`/`FIRST_VALUE` window
functions). The pipeline runs the SQL as a cross-check, so both methods
have to agree. Charts are made with matplotlib and saved in `outputs/`
with summary CSVs and `headline_metrics.json`.

## What I found

### 1. The biggest leak is profile → portfolio creation
Only **60.6%** of users who create a profile go on to create a
portfolio — that is **4,344 users lost**, the biggest loss of any step.
The next big leak is publish → share (48.9% step conversion, 2,401
users lost): half of published portfolios are never shared, so they can
never bring an enquiry.

Just to size it (simple arithmetic, not a claim): if profile→created
went from 60.6% to 70% and later steps stayed the same, that would be
about 1,040 more portfolios created and about 730 more published per
14,000 sign-ups.

### 2. Mobile is where users struggle
Step conversion, mobile vs desktop: profile→created **56.8% vs 67.1%**,
created→published **66.2% vs 76.5%**. So the problem is not sign-up, it
is the building steps — the ones that need typing, uploading and
arranging on a small screen.

### 3. Users who publish early stay much longer
Users who publish within 7 days retain at **86.0% / 49.6% / 27.5%** in
weeks 1/4/8, compared to **43.0% / 24.1% / 13.4%** for everyone else.
Getting a user to publish quickly looks like the strongest lever in
this data, so onboarding should be judged on activation rate, not just
sign-ups.

![Cohort retention](outputs/cohort_retention.svg)

Retention is fairly stable across the 18 cohorts (W1 ≈ 55–62%,
W4 ≈ 28–35%, W8 ≈ 15–21%), so growth is not coming from worse users —
but retention is not improving either.

### 4. More sign-ups does not mean better users
![Channel quality](outputs/channel_quality.svg)

| Channel | Sign-ups | Activation | Published | Converted | W4 retention |
|---|---:|---:|---:|---:|---:|
| Referral | 1,412 | **48.2%** | 50.6% | **11.0%** | **40.4%** |
| LinkedIn | 2,571 | 41.3% | 42.8% | 9.1% | 38.8% |
| Organic Search | 3,374 | 34.8% | 36.2% | 6.6% | 34.6% |
| Campus Community | 1,127 | 29.4% | 31.4% | 5.9% | 29.3% |
| Instagram | 3,070 | 24.3% | 25.4% | 3.5% | 28.3% |
| Paid Ads | 2,446 | **20.9%** | 21.6% | **2.7%** | **24.2%** |

Instagram + Paid Ads bring **39% of sign-ups but only 20% of
conversions**. Referral + LinkedIn bring **28% of sign-ups and 46% of
conversions**. If I only looked at sign-up volume, I would spend money
on exactly the wrong channels.

### 5. Growth is good, but activation is the limit
![Weekly growth](outputs/weekly_growth.svg)

Weekly sign-ups grew from 470 to about 1,000 and WAU from 440 to 3,727,
but activation stayed near 32%, so two of every three new users still
never publish. Getting users in is working better than helping them
reach the value moment.

## What I would suggest

1. **Fix profile → portfolio creation first.** Start from a template,
   pre-fill from the profile, add a progress checklist, and remind users
   on day 1 and day 3 if they made a profile but no portfolio. I would
   test it and aim for step conversion 60.6% → 70%.
2. **Improve the mobile builder.** The roughly 10-point mobile gap at
   creation/publish steps is the clearest product problem here. Auto-save
   and photo-first upload are worth testing.
3. **Make sharing part of publishing.** Show a share screen right after
   publishing, with a ready link/QR, for the 51% who publish but never
   share.
4. **Spend by quality, not volume.** Move budget from generic Paid Ads
   towards referral and LinkedIn, and judge campaigns on activation and
   W4 retention per rupee, not cost per sign-up.
5. **Track activation every week.** Report activation rate by channel,
   device and cohort, with W4 retention as a check, since activated
   users retain at about 2× the rate.

## How to run

```bash
pip install -r requirements.txt
python generate_data.py   # writes data/users.csv, data/events.csv
python analysis.py        # writes outputs/ CSVs, charts, headline JSON
```

## Files

```
generate_data.py    # creates the synthetic data (assumptions in the code)
analysis.py         # funnel, cohort and channel analysis + charts
sql/metrics.sql     # core metrics in SQL, run as a cross-check
outputs/            # summary CSVs, headline metrics, charts
```

## What I learned

- A funnel is only useful if each step is defined clearly first. Most of
  my time went into definitions, not charts.
- Cohort retention taught me to compare users by when they joined,
  instead of mixing everyone together.
- Channel quality changed how I think about marketing numbers — volume
  alone can point in the wrong direction.
- Writing the same metric in pandas and SQL and checking they match
  caught mistakes early. I will keep doing that.

## Limitations

The data is synthetic, so channel and device effects are assumptions I
put into the generator — the findings show my method, not real market
truth. With real data I would first check event tracking (duplicates,
session definition, bots) before trusting any rate. There is also no
cost data here, so I could not calculate CAC or cost per activated user.
And activation vs retention is a correlation, not proof of cause — the
honest next step is an onboarding A/B test. Later I would like to add
time-to-activate by segment, template-level publish rates, and a weekly
Power BI dashboard using these same definitions.
