-- Staging model: one cleaned, typed row per raw session.
-- Grain: one row per session_id.
with
import as (
    -- Raw seed read only; no business logic applied here.
    select * from {{ ref('raw_sessions') }}
),

logical as (
    -- Clean fields, normalise channel/country and derive session metrics.
    select
        session_id,
        user_id,
        session_started_at,
        session_ended_at,
        is_bounced,
        replace(trim(lower(channel)), ' ', '_') as channel,
        nullif(trim(campaign_id), '') as campaign_id,
        trim(lower(device_type)) as device_type,
        trim(upper(country_code)) as country_code,
        trim(landing_page) as landing_page,
        timestamp_diff(session_ended_at, session_started_at, second) as session_duration_seconds,
        date(session_started_at) as session_date
    from import
),

final as (
    -- Final shaping and explicit column ordering.
    select
        session_id,
        user_id,
        session_started_at,
        session_ended_at,
        session_duration_seconds,
        session_date,
        channel,
        campaign_id,
        device_type,
        country_code,
        landing_page,
        is_bounced
    from logical
)

select * from final
