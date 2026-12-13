-- Staging model: one cleaned, typed row per campaign per spend date.
-- Grain: one row per (spend_date, campaign_id).
with
import as (
    -- Raw seed read only; no business logic applied here.
    select * from {{ ref('raw_ad_spend') }}
),

logical as (
    -- Clean channel/campaign and derive click-through and cost-per-click.
    select
        spend_date,
        campaign_id,
        impressions,
        clicks,
        spend_eur,
        replace(trim(lower(channel)), ' ', '_') as channel,
        trim(campaign_name) as campaign_name,
        safe_divide(clicks, impressions) as ctr,
        round(safe_divide(spend_eur, clicks), 4) as cpc_eur
    from import
),

final as (
    -- Final shaping and explicit column ordering.
    select
        spend_date,
        channel,
        campaign_id,
        campaign_name,
        impressions,
        clicks,
        spend_eur,
        ctr,
        cpc_eur
    from logical
)

select * from final
