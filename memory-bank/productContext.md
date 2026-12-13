# Product Context — ecommerce-attribution-dbt

## The business

**SpreeGoods Berlin** is a synthetic direct-to-consumer brand selling curated
home-and-lifestyle goods in the DACH region (Germany, Austria, Switzerland).
Everything is priced in **EUR** and the store sells to `DE` (72%), `AT` (16%)
and `CH` (12%) customers.

## Why attribution matters

Marketing runs paid campaigns across Meta, Google, email and organic search.
Without attribution the team cannot tell which channel deserves credit for a
sale. SpreeGoods wants to answer four practical questions:

1. **Which channels and campaigns actually drive revenue?**
2. **What does it cost to acquire a customer (CAC), and what is the blended
   return on ad spend (Blended ROAS) and profit on ad spend (POAS)?**
3. **What is the marginal return of the next euro of spend (SQL log-log
   Marginal ROAS)?**
4. **How should the weekly budget be reallocated between channels, within a
   safety guardrail?**

## Business metrics

| Metric | Definition | Why it matters |
|---|---|---|
| **CAC** | Marketing spend / new customers acquired | Unit economics of growth |
| **Blended ROAS** | Total net revenue / total marketing spend | Headline efficiency |
| **POAS** | Gross profit (after COGS) / marketing spend | Profit-aware efficiency |
| **Marginal ROAS** | Slope of log(orders) vs log(spend) | How saturated each channel is |

## Attribution model

Journeys are reconstructed from sessions and touchpoints. The primary model is
**time-decay multi-touch attribution**, parameterised by
`attribution_lookback_days` (30) and `time_decay_half_life_days` (7). A
touchpoint's weight halves every seven days of age relative to the order, and
only touchpoints inside the 30-day lookback window are eligible.

## Budget guardrail

The weekly reallocation mart may move at most
`budget_reallocation_guardrail_pct` (30%) of a channel's budget in one cycle,
protecting the business from over-correcting on noisy weekly data.

## User persona

The consumer of the marts is a growth/marketing analyst who wants trustworthy,
tested BigQuery tables and a small set of clearly named dimensions, facts and
marts — not a fragile pile of ad-hoc SQL.
