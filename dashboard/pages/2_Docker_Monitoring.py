
from datetime import datetime

import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

from components.common import (
    configure_page,
    apply_theme,
    theme_selector,
    page_header,
    get_api,
    format_number,
    make_chart,
    display_chart,
    COLORS,
)

# =========================================================
# PAGE CONFIGURATION
# =========================================================

configure_page("CyberSentinel | Processing Monitor")
apply_theme()
theme_selector()

page_header(
    "Distributed Processing & Database Monitor",
    "Monitor CyberSentinel API connectivity, Neon PostgreSQL, "
    "worker processing statistics and pipeline execution history.",
    "📊",
)

# =========================================================
# REFRESH CONTROLS
# =========================================================

control_col, interval_col, status_col = st.columns([1, 1, 2])

with control_col:
    if st.button("Refresh Now", type="primary", width="stretch"):
        st.rerun()

with interval_col:
    refresh_seconds = st.selectbox(
        "Auto refresh",
        options=[0, 10, 30, 60],
        format_func=lambda x: "Off" if x == 0 else f"Every {x} sec",
        index=1,
    )

if refresh_seconds:
    st_autorefresh(
        interval=refresh_seconds * 1000,
        key="processing_monitor_refresh",
    )

with status_col:
    st.caption(
        "Last refresh: "
        + datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
    )


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def as_list(data):
    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("items", "data", "results", "workers", "runs"):
            if isinstance(data.get(key), list):
                return data[key]

    return []


def safe_int(value, default=0):
    try:
        return int(value or 0)
    except (ValueError, TypeError, OverflowError):
        return default


def value_of(data, key, default=None):
    return data.get(key, default) if isinstance(data, dict) else default


def get_first(data, keys, default=0):
    if not isinstance(data, dict):
        return default

    for key in keys:
        if data.get(key) is not None:
            return data[key]

    return default


def show_metric(column, label, value):
    with column:
        st.metric(
            label=label,
            value=format_number(value),
        )


# =========================================================
# LOAD PRODUCTION DATA
# =========================================================

with st.spinner("Loading CyberSentinel production data..."):

    health, health_error = get_api("/health")
    statistics, stats_error = get_api("/statistics")
    workers, workers_error = get_api("/workers")
    pipeline_status, pipeline_error = get_api("/pipeline/status")
    pipeline_runs, runs_error = get_api("/pipeline/runs?limit=20")

worker_list = as_list(workers)
run_list = as_list(pipeline_runs)

# =========================================================
# SYSTEM CONNECTION STATUS
# =========================================================

st.divider()
st.subheader("System Connection Status")

api_connected = health_error is None and health is not None

database_connected = (
    stats_error is None and isinstance(statistics, dict)
)

workers_connected = workers_error is None

connection_columns = st.columns(3)

connection_items = [
    (
        "FastAPI Backend",
        api_connected,
        "Production API connection",
    ),
    (
        "Neon PostgreSQL",
        database_connected,
        "Database statistics returned by API",
    ),
    (
        "Worker Records",
        workers_connected,
        f"{len(worker_list)} worker record(s) returned",
    ),
]

for column, item in zip(connection_columns, connection_items):

    title, connected, description = item

    with column:
        with st.container(border=True):

            st.markdown(f"**{title}**")

            if connected:
                st.success("Connected")
            else:
                st.error("Unavailable")

            st.caption(description)

if not database_connected:
    st.error(
        "Database statistics are unavailable. "
        "Check the production FastAPI backend and Neon connection."
    )

# =========================================================
# DATABASE STATISTICS
# =========================================================

total_indicators = safe_int(
    value_of(statistics, "total_indicators", 0)
)

total_pulses = safe_int(
    value_of(statistics, "total_pulses", 0)
)

total_processed = safe_int(
    value_of(statistics, "total_processed", 0)
)

st.divider()
st.subheader("Neon PostgreSQL Statistics")

if database_connected:

    db1, db2, db3 = st.columns(3)

    show_metric(db1, "Threat Indicators", total_indicators)
    show_metric(db2, "OTX Pulses", total_pulses)
    show_metric(db3, "Total Processed", total_processed)

    st.success(
        "Neon PostgreSQL statistics are retrieved successfully "
        "through the production FastAPI backend."
    )

else:
    st.warning("Neon PostgreSQL statistics are unavailable.")

# =========================================================
# DISTRIBUTED WORKER PROCESSING STATISTICS
# =========================================================

st.divider()
st.subheader("Distributed Worker Processing Statistics")

st.caption(
    "These figures represent processing records stored in the database. "
    "They do not represent live worker heartbeats."
)

if workers_error:

    st.error(f"Worker endpoint unavailable: {workers_error}")

elif worker_list:

    worker_columns = st.columns(min(len(worker_list), 3))
    worker_chart_rows = []

    for index, worker in enumerate(worker_list):

        worker_name = worker.get(
            "worker_id",
            worker.get("name", f"Worker {index + 1}"),
        )

        successful = safe_int(
            get_first(
                worker,
                ["successful", "success_count"],
                0,
            )
        )

        worker_failed = safe_int(
            get_first(
                worker,
                ["failed", "failed_count"],
                0,
            )
        )

        processed = safe_int(
            get_first(
                worker,
                [
                    "total_processed",
                    "processed",
                    "messages_processed",
                ],
                successful + worker_failed,
            )
        )

        processing_ms = safe_int(
            get_first(
                worker,
                ["total_processing_ms", "processing_time_ms"],
                0,
            )
        )

        last_processed = worker.get(
            "last_processed_at",
            worker.get("updated_at"),
        )

        with worker_columns[index % len(worker_columns)]:

            with st.container(border=True):

                st.markdown(f"### ⚙️ {worker_name}")

                st.metric(
                    "Total Processed",
                    format_number(processed),
                )

                st.metric(
                    "Successful",
                    format_number(successful),
                )

                st.metric(
                    "Failed",
                    format_number(worker_failed),
                )

                st.caption(
                    f"Processing time: "
                    f"{format_number(processing_ms)} ms"
                )

                st.caption(
                    f"Last processed: "
                    f"{last_processed or 'No timestamp'}"
                )

        worker_chart_rows.append({
            "Worker": worker_name,
            "Processed": processed,
            "Successful": successful,
            "Failed": worker_failed,
        })

    worker_df = pd.DataFrame(worker_chart_rows)

    st.markdown("#### Worker Processing Distribution")

    if not worker_df.empty:

        fig, ax = make_chart((10, 4))

        worker_df.plot(
            x="Worker",
            y=["Successful", "Failed"],
            kind="bar",
            ax=ax,
            color=[COLORS["GREEN"], COLORS["RED"]],
            width=0.7,
        )

        ax.set_title("Successful and Failed Processing by Worker")
        ax.set_xlabel("Worker")
        ax.set_ylabel("Records")
        ax.legend(title="Result")

        fig.tight_layout()
        display_chart(fig)

        st.markdown("#### Worker Statistics Table")

        st.dataframe(
            worker_df,
            width="stretch",
            hide_index=True,
        )

else:
    st.info("No worker statistics have been returned by the API.")

# =========================================================
# PIPELINE EXECUTION STATUS
# =========================================================

st.divider()
st.subheader("Pipeline Execution Status")

if pipeline_error:

    st.error(f"Pipeline status unavailable: {pipeline_error}")

elif isinstance(pipeline_status, dict):

    current_status = str(
        pipeline_status.get("status", "UNKNOWN")
    ).upper()

    if current_status in ("SUCCESS", "COMPLETED"):

        st.success(f"Latest pipeline status: {current_status}")

    elif current_status in ("RUNNING", "QUEUED"):

        st.info(f"Latest pipeline status: {current_status}")

    elif current_status in ("FAILED", "ERROR"):

        st.error(f"Latest pipeline status: {current_status}")

    else:

        st.warning(f"Latest pipeline status: {current_status}")

    p1, p2, p3, p4 = st.columns(4)

    show_metric(
        p1,
        "Pulses Fetched",
        pipeline_status.get("pulses_fetched", 0),
    )

    show_metric(
        p2,
        "Extracted",
        pipeline_status.get("extracted", 0),
    )

    show_metric(
        p3,
        "Valid Indicators",
        pipeline_status.get("valid", 0),
    )

    show_metric(
        p4,
        "Published",
        pipeline_status.get("published_count", 0),
    )

    if pipeline_status.get("error_message"):
        st.error(
            f"Pipeline error: {pipeline_status['error_message']}"
        )

    with st.expander("View complete pipeline status"):
        st.json(pipeline_status)

else:
    st.info("No pipeline status is available.")

# =========================================================
# PIPELINE EXECUTION HISTORY
# =========================================================

st.divider()
st.subheader("Pipeline Execution History")

if runs_error:

    st.warning(f"Pipeline history unavailable: {runs_error}")

elif run_list:

    runs_df = pd.DataFrame(run_list)

    preferred_columns = [
        "run_id",
        "trigger_type",
        "status",
        "pulses_fetched",
        "extracted",
        "valid",
        "invalid",
        "duplicates_removed",
        "new_indicators",
        "updated_indicators",
        "published_count",
        "created_at",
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
            runs_df[visible_columns],
            width="stretch",
            hide_index=True,
        )

    else:

        st.dataframe(
            runs_df,
            width="stretch",
            hide_index=True,
        )

else:
    st.info("No pipeline runs have been recorded.")

# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "CYBERSENTINEL | APPLICATION & DATABASE MONITORING"
)

st.caption(
    "FastAPI | Neon PostgreSQL | Distributed Worker Statistics "
    "| Pipeline Execution History"
)
