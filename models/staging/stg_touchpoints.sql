-- Staging model: one cleaned, typed, de-duplicated row per raw touchpoint.
-- Grain: one row per touchpoint_id after deterministic de-duplication.
with
import as (
    -- Raw seed read only; no business logic applied here.
    select * from {{ ref('raw_touchpoints') }}
),

logical as (
    -- Clean fields and normalise the intentionally messy channel values.
    select
        touchpoint_id,
        session_id,
        user_id,
        event_timestamp,
        replace(trim(lower(channel)), ' ', '_') as channel,
        nullif(trim(campaign_id), '') as campaign_id,
        trim(campaign_name) as campaign_name,
        trim(lower(utm_source)) as utm_source,
        trim(lower(utm_medium)) as utm_medium,
        trim(lower(touchpoint_type)) as touchpoint_type,
        date(event_timestamp) as event_date
    from import
),

final as (
    -- Deterministic de-duplication of exact duplicate touchpoint rows.
    select
        touchpoint_id,
        session_id,
        user_id,
        event_timestamp,
        event_date,
        channel,
        campaign_id,
        campaign_name,
        utm_source,
        utm_medium,
        touchpoint_type
    from logical
    qualify row_number() over (partition by touchpoint_id order by event_timestamp asc, session_id asc) = 1
)

select * from final
