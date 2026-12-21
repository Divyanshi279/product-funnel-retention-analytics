-- Core product metrics for a portfolio platform (SQLite dialect).
-- Tables: users(user_id, signup_ts, cohort_week, channel, campaign, device,
--               segment, country, published_ts, activated)
--         events(user_id, event_ts, event_name)
-- Data is synthetic and reproducible: see generate_data.py.

-- 1) Overall activation funnel: users reaching each step, with step conversion
WITH reached AS (
    SELECT event_name, COUNT(DISTINCT user_id) AS users
    FROM events
    WHERE event_name IN ('sign_up', 'profile_created', 'portfolio_created',
                         'portfolio_published', 'portfolio_shared', 'converted')
    GROUP BY event_name
),
ordered AS (
    SELECT event_name, users,
           CASE event_name
               WHEN 'sign_up' THEN 1 WHEN 'profile_created' THEN 2
               WHEN 'portfolio_created' THEN 3 WHEN 'portfolio_published' THEN 4
               WHEN 'portfolio_shared' THEN 5 WHEN 'converted' THEN 6
           END AS step_no
    FROM reached
)
SELECT event_name,
       users,
       ROUND(100.0 * users / FIRST_VALUE(users) OVER (ORDER BY step_no), 1)
           AS pct_of_signups,
       ROUND(100.0 * users / LAG(users) OVER (ORDER BY step_no), 1)
           AS step_conversion_pct
FROM ordered
ORDER BY step_no;

-- 2) Funnel conversion by acquisition channel (quality, not just volume)
SELECT u.channel,
       COUNT(DISTINCT u.user_id) AS signups,
       ROUND(100.0 * AVG(u.activated), 1) AS activation_rate_pct,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN e.event_name = 'portfolio_published'
                                        THEN u.user_id END)
             / COUNT(DISTINCT u.user_id), 1) AS published_pct,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN e.event_name = 'converted'
                                        THEN u.user_id END)
             / COUNT(DISTINCT u.user_id), 1) AS converted_pct
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.channel
ORDER BY activation_rate_pct DESC;

-- 3) Weekly cohort retention: % of cohort active k weeks after sign-up week
WITH cohort_sizes AS (
    SELECT cohort_week, COUNT(DISTINCT user_id) AS cohort_users
    FROM users GROUP BY cohort_week
),
activity AS (
    SELECT u.cohort_week,
           CAST((julianday(date(e.event_ts)) - julianday(u.cohort_week)) / 7 AS INT)
               AS week_index,
           COUNT(DISTINCT e.user_id) AS active_users
    FROM events e
    JOIN users u ON u.user_id = e.user_id
    WHERE e.event_name = 'session'
    GROUP BY u.cohort_week, week_index
)
SELECT a.cohort_week,
       a.week_index,
       a.active_users,
       ROUND(100.0 * a.active_users / c.cohort_users, 1) AS retention_pct
FROM activity a
JOIN cohort_sizes c ON c.cohort_week = a.cohort_week
WHERE a.week_index BETWEEN 0 AND 8
ORDER BY a.cohort_week, a.week_index;

-- 4) Campaign quality: activation and conversion per campaign
SELECT u.campaign,
       u.channel,
       COUNT(DISTINCT u.user_id) AS signups,
       ROUND(100.0 * AVG(u.activated), 1) AS activation_rate_pct,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN e.event_name = 'converted'
                                        THEN u.user_id END)
             / COUNT(DISTINCT u.user_id), 1) AS converted_pct
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.campaign, u.channel
ORDER BY activation_rate_pct DESC;

-- 5) Weekly sign-ups and weekly active users (WAU)
SELECT date(signup_ts, 'weekday 0', '-6 days') AS week_start,
       COUNT(DISTINCT user_id) AS new_signups
FROM users
GROUP BY week_start
ORDER BY week_start;
