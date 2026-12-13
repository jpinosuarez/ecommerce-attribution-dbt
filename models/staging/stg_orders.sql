-- Staging model: one cleaned, typed row per raw order.
-- Grain: one row per order_id.
with
import as (
    -- Raw seed read only; no business logic applied here.
    select * from {{ ref('raw_orders') }}
),

logical as (
    -- Clean status/country and derive margin and boolean flags.
    select
        order_id,
        user_id,
        order_timestamp,
        gross_revenue_eur,
        discount_eur,
        shipping_eur,
        net_revenue_eur,
        cogs_eur,
        is_first_order,
        trim(lower(order_status)) as order_status,
        round(net_revenue_eur - cogs_eur, 2) as contribution_margin_eur,
        trim(upper(country_code)) as country_code,
        (trim(lower(order_status)) = 'completed') as is_completed,
        (trim(lower(order_status)) = 'completed' and net_revenue_eur > 0) as is_attributable,
        date(order_timestamp) as order_date
    from import
),

final as (
    -- Final shaping and explicit column ordering.
    select
        order_id,
        user_id,
        order_timestamp,
        order_date,
        order_status,
        gross_revenue_eur,
        discount_eur,
        shipping_eur,
        net_revenue_eur,
        cogs_eur,
        contribution_margin_eur,
        is_completed,
        is_attributable,
        is_first_order,
        country_code
    from logical
)

select * from final
