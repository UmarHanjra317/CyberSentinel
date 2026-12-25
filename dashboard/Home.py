
import streamlit as st
import pandas as pd
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from components.common import (
    configure_page,
    apply_theme,
    theme_selector,
    page_header,
    get_api,
    post_api,
    make_chart,
    chart_colors,
    format_number,
    display_chart,
    show_api_status,
    platform_footer,
    COLORS,
)


# =========================================================

def format_timestamp(value):
    if value is None or value == "" or value == "Unknown":
        return "Unknown"

    try:
        if isinstance(value, datetime):
            parsed = value
        else:
            parsed = datetime.fromisoformat(
                str(value).strip().replace("Z", "+00:00")
            )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(
            ZoneInfo("Asia/Karachi")
        ).strftime("%d %b %Y, %I:%M:%S %p PKT")

    except (ValueError, TypeError, OverflowError):
        return str(value)


# PAGE CONFIGURATION
# =========================================================

configure_page("CyberSentinel | Security Operations Center")

# Refresh dashboard every 30 seconds.
st_autorefresh(
    interval=30_000,
    limit=None,
    key="cybersentinel_home_refresh"
)

colors = apply_theme()

theme_selector()

show_api_status()

page_header(
    "Security Operations Center",
    "Real-time cybersecurity threat intelligence, "
    "ETL analytics and distributed processing overview.",
    "\U0001F6E1",
)


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def as_list(data):

    if isinstance(data, list):
        return data

    if isinstance(data, dict):

        for key in (
            "items",
            "data",
            "results",
            "indicators",
            "pulses",
            "workers",
            "runs",
        ):

            if isinstance(data.get(key), list):
                return data[key]

    return []


def get_value(data, *keys, default=0):

    if not isinstance(data, dict):
        return default

    for key in keys:

        value = data.get(key)

        if value is not None:
            return value

    return default


def get_count(data, keys, fallback=0):

    value = get_value(data, *keys, default=None)

    if value is None:
        return fallback

    try:
        return int(value)

    except (ValueError, TypeError):
        return fallback


def make_distribution(data, columns):

    if not data:
        return pd.Series(dtype="int64")

    df = pd.DataFrame(data)

    selected_column = next(
        (column for column in columns if column in df.columns),
        None,
    )

    if selected_column is None:
        return pd.Series(dtype="int64")

    return (
        df[selected_column]
        .fillna("Unknown")
        .astype(str)
        .value_counts()
    )


# =========================================================
# PIPELINE REFRESH
# =========================================================

st.subheader("Platform Controls")

refresh_col, status_col = st.columns([1, 3])

with refresh_col:

    if st.button(
        " Run Pipeline",
        width="stretch",
        type="primary",
    ):

        with st.spinner("Starting threat intelligence pipeline..."):

            result, error = post_api(
                "/pipeline/refresh",
                timeout=30,
            )

        if error:

            st.error(f"Pipeline could not be started: {error}")

        else:

            st.success("Pipeline refresh request completed.")

            if isinstance(result, dict):
                st.json(result)

            st.rerun()


with status_col:

    st.caption(
        "Start a manual threat intelligence collection and "
        "processing run. The scheduler operates independently."
    )


st.divider()


# =========================================================
# LOAD PLATFORM DATA
# =========================================================

with st.spinner("Loading CyberSentinel platform data..."):

    statistics, stats_error = get_api("/statistics")

    indicators, indicators_error = get_api("/indicators")

    pulses, pulses_error = get_api("/pulses")

    workers, workers_error = get_api("/workers")

    pipeline_status, pipeline_error = get_api("/pipeline/status")

    pipeline_runs, runs_error = get_api("/pipeline/runs")


indicator_list = as_list(indicators)

pulse_list = as_list(pulses)

worker_list = as_list(workers)

run_list = as_list(pipeline_runs)


# =========================================================
# PLATFORM OVERVIEW
# =========================================================

st.subheader("Platform Overview")

stats = statistics if isinstance(statistics, dict) else {}

total_indicators = get_count(
    stats,
    (
        "total_indicators",
        "indicator_count",
        "indicators",
    ),
    fallback=len(indicator_list),
)

total_pulses = get_count(
    stats,
    (
        "total_pulses",
        "pulse_count",
        "pulses",
    ),
    fallback=len(pulse_list),
)

total_workers = get_count(
    stats,
    (
        "total_workers",
        "worker_count",
    ),
    fallback=len(worker_list),
)

total_processed = get_count(
    stats,
    (
        "total_processed",
        "processed_indicators",
        "total_messages_processed",
    ),
    fallback=sum(
        get_count(
            worker,
            ("total_processed",),
            fallback=0,
        )
        for worker in worker_list
    ),
)

total_failed = get_count(
    stats,
    (
        "total_failed",
        "failed",
        "failed_messages",
    ),
    fallback=sum(
        get_count(
            worker,
            ("failed",),
            fallback=0,
        )
        for worker in worker_list
    ),
)


m1, m2, m3, m4, m5 = st.columns(5)

with m1:
    st.metric(
        "Threat Indicators",
        format_number(total_indicators),
    )

with m2:
    st.metric(
        "Threat Pulses",
        format_number(total_pulses),
    )

with m3:
    st.metric(
        "Active Workers",
        format_number(total_workers),
    )

with m4:
    st.metric(
        "Messages Processed",
        format_number(total_processed),
    )

with m5:
    st.metric(
        "Processing Failures",
        format_number(total_failed),
    )


if stats_error:
    st.caption(f"Statistics API: {stats_error}")


# =========================================================
# THREAT INTELLIGENCE ANALYTICS
# =========================================================

st.divider()

st.subheader("Threat Intelligence Analytics")

chart_col1, chart_col2 = st.columns(2)


# ---------------------------------------------------------
# INDICATOR TYPE DISTRIBUTION
# ---------------------------------------------------------

with chart_col1:

    st.markdown("**Indicator Type Distribution**")

    if indicators_error:

        st.warning(f"Indicators unavailable: {indicators_error}")

    elif indicator_list:

        type_counts = make_distribution(
            indicator_list,
            (
                "indicator_type",
                "type",
                "ioc_type",
                "classification",
            ),
        )

        if not type_counts.empty:

            fig, ax = make_chart((7, 4))

            type_counts.plot(
                kind="bar",
                ax=ax,
                color=chart_colors()[:len(type_counts)],
                width=0.65,
            )

            ax.set_title("Indicators by Type")

            ax.set_xlabel("Indicator Type")

            ax.set_ylabel("Number of Indicators")

            ax.tick_params(axis="x", rotation=25)

            fig.tight_layout()

            display_chart(fig)

        else:

            st.info(
                "Indicator records do not contain a recognized type field."
            )

    else:

        st.info("No indicator records are available.")


# ---------------------------------------------------------
# SEVERITY DISTRIBUTION
# ---------------------------------------------------------

with chart_col2:

    st.markdown("**Threat Severity Distribution**")

    if indicators_error:

        st.warning(f"Indicators unavailable: {indicators_error}")

    elif indicator_list:

        severity_counts = make_distribution(
            indicator_list,
            (
                "severity",
                "threat_level",
                "risk_level",
                "priority",
            ),
        )

        if not severity_counts.empty:

            fig, ax = make_chart((7, 4))

            severity_counts.plot(
                kind="bar",
                ax=ax,
                color=chart_colors()[:len(severity_counts)],
                width=0.65,
            )

            ax.set_title("Indicators by Severity")

            ax.set_xlabel("Severity")

            ax.set_ylabel("Number of Indicators")

            ax.tick_params(axis="x", rotation=25)

            fig.tight_layout()

            display_chart(fig)

        else:

            st.info(
                "Indicator records do not contain a recognized severity field."
            )

    else:

        st.info("No severity information is available.")


# =========================================================
# DISTRIBUTED WORKER MONITORING
# =========================================================

st.divider()

st.subheader("Distributed Worker Monitoring")

if workers_error:

    st.warning(f"Worker information unavailable: {workers_error}")

elif worker_list:

    worker_columns = st.columns(min(len(worker_list), 3))

    for index, worker in enumerate(worker_list):

        with worker_columns[index % len(worker_columns)]:

            worker_name = get_value(
                worker,
                "worker_id",
                "name",
                "id",
                default=f"Worker {index + 1}",
            )

            processed = get_count(
                worker,
                ("total_processed",),
                fallback=0,
            )

            successful = get_count(
                worker,
                ("successful",),
                fallback=0,
            )

            failed = get_count(
                worker,
                ("failed",),
                fallback=0,
            )

            with st.container(border=True):

                st.markdown(f"### \U00002699 {worker_name}")

                st.metric(
                    "Total Processed",
                    format_number(processed),
                )

                st.caption(f"Successful: {format_number(successful)}")

                st.caption(f"Failed: {format_number(failed)}")

                st.caption(
                    "Processing time: "
                    f"{format_number(get_value(worker, 'total_processing_ms', default=0))} ms"
                )


    worker_df = pd.DataFrame(worker_list)

    if (
        "worker_id" in worker_df.columns
        and "total_processed" in worker_df.columns
    ):

        st.markdown("**Worker Processing Distribution**")

        fig, ax = make_chart((9, 4))

        ax.bar(
            worker_df["worker_id"].astype(str),
            pd.to_numeric(
                worker_df["total_processed"],
                errors="coerce",
            ).fillna(0),
            color=COLORS["ORANGE"],
            width=0.6,
        )

        ax.set_title("Messages Processed by Worker")

        ax.set_xlabel("Worker")

        ax.set_ylabel("Messages Processed")

        fig.tight_layout()

        display_chart(fig)

else:

    st.info("No worker statistics are currently available.")


# =========================================================
# PIPELINE STATUS
# =========================================================

st.divider()

st.subheader("Pipeline Status")

if pipeline_error:

    st.warning(f"Pipeline status unavailable: {pipeline_error}")

elif isinstance(pipeline_status, dict):

    status_value = get_value(
        pipeline_status,
        "status",
        "state",
        default="Unknown",
    )

    status_value = str(status_value).upper()

    if status_value in ("SUCCESS", "COMPLETED", "RUNNING", "ACTIVE"):
        st.success(f"Pipeline status: {status_value}")

    elif status_value in ("FAILED", "ERROR"):
        st.error(f"Pipeline status: {status_value}")

    else:
        st.info(f"Pipeline status: {status_value}")

    status_col1, status_col2 = st.columns(2)

    with status_col1:

        st.markdown("**Current Pipeline Information**")

        st.json(pipeline_status)

    with status_col2:

        st.markdown("**Latest Execution**")

        if run_list:

            latest_run = run_list[0]

            st.write(
                "Run ID:",
                get_value(latest_run, "id", default="Unknown"),
            )

            st.write(
                "Status:",
                get_value(latest_run, "status", default="Unknown"),
            )

            st.write(
                "Started:",
                format_timestamp(get_value(latest_run, "started_at", default="Unknown")),
            )

            st.write(
                "Finished:",
                format_timestamp(get_value(latest_run, "finished_at", default="Unknown")),
            )

        else:

            st.info("No pipeline execution history found.")

else:

    st.info("No pipeline status information is available.")


# =========================================================
# RECENT PIPELINE EXECUTIONS
# =========================================================

st.divider()

st.subheader("Recent Pipeline Executions")

if runs_error:

    st.warning(f"Pipeline history unavailable: {runs_error}")

elif run_list:

    runs_df = pd.DataFrame(run_list)

    preferred_columns = [
        "id",
        "trigger_type",
        "status",
        "pulses_fetched",
        "extracted",
        "valid",
        "invalid",
        "new_indicators",
        "published_count",
        "started_at",
        "finished_at",
        "error_message",
    ]

    visible_columns = [
        column
        for column in preferred_columns
        if column in runs_df.columns
    ]

    if visible_columns:

        st.dataframe(
            runs_df[visible_columns].head(10),
            width="stretch",
            hide_index=True,
        )

    else:

        st.dataframe(
            runs_df.head(10),
            width="stretch",
            hide_index=True,
        )

else:

    st.info("No pipeline executions have been recorded.")


# =========================================================
# RECENT THREAT INDICATORS
# =========================================================

st.divider()

st.subheader("Recent Threat Indicators")

if indicators_error:

    st.warning(f"Indicator information unavailable: {indicators_error}")

elif indicator_list:

    indicator_df = pd.DataFrame(indicator_list)

    preferred_columns = [
        "id",
        "indicator",
        "indicator_type",
        "type",
        "value",
        "severity",
        "created_at",
        "updated_at",
    ]

    visible_columns = [
        column
        for column in preferred_columns
        if column in indicator_df.columns
    ]

    if visible_columns:

        st.dataframe(
            indicator_df[visible_columns].head(10),
            width="stretch",
            hide_index=True,
        )

    else:

        st.dataframe(
            indicator_df.head(10),
            width="stretch",
            hide_index=True,
        )

else:

    st.info("No threat indicators have been collected yet.")


# =========================================================
# FOOTER
# =========================================================

platform_footer()




