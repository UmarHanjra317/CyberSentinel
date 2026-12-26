
import json
import shutil
import subprocess
from pathlib import Path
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

ROOT_DIR = Path(__file__).resolve().parents[2]

configure_page("CyberSentinel | Distributed Monitoring")
apply_theme()
theme_selector()

page_header(
    "Docker & Distributed Monitoring",
    "Monitor threat intelligence movement from publisher "
    "through RabbitMQ, distributed workers and Neon PostgreSQL.",
    "🖥️",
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
        key="docker_monitor_refresh",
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
        for key in ("items", "data", "results", "workers", "events", "runs"):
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


def docker_command(command):
    if not shutil.which("docker"):
        return None, "Docker CLI is unavailable in this environment."

    try:
        result = subprocess.run(
            command,
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

        if result.returncode != 0:
            return None, (
                result.stderr.strip()
                or result.stdout.strip()
                or "Docker command failed."
            )

        return result.stdout.strip(), None

    except subprocess.TimeoutExpired:
        return None, "Docker command timed out."

    except OSError as error:
        return None, str(error)


def parse_docker_json(output):
    if not output:
        return []

    try:
        result = json.loads(output)

        if isinstance(result, list):
            return result

        if isinstance(result, dict):
            return [result]

    except json.JSONDecodeError:
        pass

    rows = []

    for line in output.splitlines():
        try:
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
        except json.JSONDecodeError:
            continue

    return rows


def count_event_types(events):
    counts = {
        "PUBLISHED": 0,
        "RECEIVED": 0,
        "ACKNOWLEDGED": 0,
        "FAILED": 0,
    }

    for event in events:
        event_type = str(event.get("event_type", "")).upper()

        if event_type in counts:
            counts[event_type] += 1

    return counts


def render_stage(title, description, metric_label, metric_value, active):
    with st.container(border=True):
        st.markdown(f"#### {title}")

        if active:
            st.success("Activity recorded")
        else:
            st.warning("No activity verified")

        # Streamlit requires label, not title.
        st.metric(
            label=metric_label,
            value=metric_value,
        )

        st.caption(description)


def show_metric(column, label, value):
    with column:
        st.metric(label=label, value=format_number(value))


# =========================================================
# LOAD PRODUCTION DATA
# =========================================================

with st.spinner("Loading distributed processing data..."):

    health, health_error = get_api("/health")
    statistics, stats_error = get_api("/statistics")
    workers, workers_error = get_api("/workers")
    events, events_error = get_api("/message-events?limit=500")
    pipeline_status, pipeline_error = get_api("/pipeline/status")
    pipeline_runs, runs_error = get_api("/pipeline/runs?limit=20")

worker_list = as_list(workers)
event_list = as_list(events)
run_list = as_list(pipeline_runs)

event_counts = count_event_types(event_list)

# =========================================================
# CONNECTION STATUS
# =========================================================

st.divider()
st.subheader("System Connection Status")

api_connected = health_error is None and health is not None

database_connected = (
    stats_error is None and isinstance(statistics, dict)
)

events_connected = events_error is None

registered_workers = len(worker_list)

connection_columns = st.columns(4)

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
        workers_error is None,
        f"{registered_workers} worker record(s) returned",
    ),
    (
        "Message Event Tracking",
        events_connected,
        f"{len(event_list)} event record(s) returned",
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
# EXTRACT DATABASE STATISTICS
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

published = event_counts["PUBLISHED"]
received = event_counts["RECEIVED"]
acknowledged = event_counts["ACKNOWLEDGED"]
failed = event_counts["FAILED"]

pipeline_published = safe_int(
    value_of(pipeline_status, "published_count", 0)
)

# =========================================================
# LIVE DATA MOVEMENT
# =========================================================

st.divider()
st.subheader("Live Data Movement")

st.caption(
    "Message counts are calculated from the latest 500 event records "
    "returned by the production API. They are event counts, not "
    "necessarily unique message counts."
)

st.markdown("### Pipeline Architecture")

publisher_active = published > 0 or pipeline_published > 0
rabbitmq_active = published > 0 or received > 0
worker_activity = received > 0 or total_processed > 0
database_active = database_connected
ack_active = acknowledged > 0

stage_columns = st.columns(5)

stages = [
    (
        "1. Publisher",
        "OTX intelligence is collected and messages are published.",
        "Published",
        published,
        publisher_active,
    ),
    (
        "2. RabbitMQ",
        "The message broker receives and distributes messages.",
        "Received",
        received,
        rabbitmq_active,
    ),
    (
        "3. Workers",
        "Distributed workers consume and process messages.",
        "Processed",
        total_processed,
        worker_activity,
    ),
    (
        "4. Neon PostgreSQL",
        "Processed indicators and event history are stored.",
        "Indicators stored",
        total_indicators,
        database_active,
    ),
    (
        "5. Acknowledgement",
        "Workers confirm successful message processing.",
        "Acknowledged",
        acknowledged,
        ack_active,
    ),
]

for column, stage in zip(stage_columns, stages):
    with column:
        render_stage(*stage)

st.info(
    "Data flow: OTX Publisher → RabbitMQ → Worker 1 / Worker 2 / "
    "Worker 3 → Neon PostgreSQL. Message acknowledgement and failure "
    "events are tracked separately."
)

# =========================================================
# MESSAGE PROCESSING SUMMARY
# =========================================================

st.divider()
st.subheader("Message Processing Summary")

m1, m2, m3, m4 = st.columns(4)

show_metric(m1, "Published", published)
show_metric(m2, "Received", received)
show_metric(m3, "Acknowledged", acknowledged)
show_metric(m4, "Failed", failed)

if received > 0:
    acknowledgement_rate = min(
        (acknowledged / received) * 100,
        100,
    )

    st.progress(
        acknowledgement_rate / 100,
        text=f"Acknowledgement rate: {acknowledgement_rate:.1f}%",
    )
else:
    st.caption(
        "Acknowledgement rate will be calculated after messages are received."
    )

# =========================================================
# NEON POSTGRESQL STORAGE
# =========================================================

st.divider()
st.subheader("Neon PostgreSQL Storage")

if database_connected:

    db1, db2, db3 = st.columns(3)

    show_metric(db1, "Threat Indicators", total_indicators)
    show_metric(db2, "OTX Pulses", total_pulses)
    show_metric(db3, "Total Processed", total_processed)

    st.success(
        "Neon database statistics are being retrieved successfully "
        "through the production FastAPI backend."
    )

else:
    st.warning("Neon database statistics are unavailable.")

# =========================================================
# DISTRIBUTED WORKER MONITORING
# =========================================================

st.divider()
st.subheader("Distributed Worker Monitoring")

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
            get_first(worker, ["successful", "success_count"], 0)
        )

        worker_failed = safe_int(
            get_first(worker, ["failed", "failed_count"], 0)
        )

        processed = safe_int(
            get_first(
                worker,
                ["total_processed", "processed", "messages_processed"],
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

                st.metric("Total Processed", format_number(processed))
                st.metric("Successful", format_number(successful))
                st.metric("Failed", format_number(worker_failed))

                st.caption(
                    f"Processing time: {format_number(processing_ms)} ms"
                )

                st.caption(
                    f"Last processed: {last_processed or 'No timestamp'}"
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

        ax.set_title("Successful and Failed Messages by Worker")
        ax.set_xlabel("Worker")
        ax.set_ylabel("Messages")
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

st.caption(
    "Worker statistics show recorded processing activity. "
    "A worker record does not prove that its process is currently online. "
    "Live heartbeat information requires a dedicated heartbeat endpoint."
)

# =========================================================
# RABBITMQ MESSAGE LIFECYCLE
# =========================================================

st.divider()
st.subheader("RabbitMQ Message Lifecycle")

if events_error:

    st.error(f"Message event history unavailable: {events_error}")

elif event_list:

    event_df = pd.DataFrame(event_list)

    if "event_type" in event_df.columns:

        event_summary = (
            event_df["event_type"]
            .fillna("UNKNOWN")
            .astype(str)
            .str.upper()
            .value_counts()
        )

        fig, ax = make_chart((10, 4))

        event_summary.plot(
            kind="bar",
            ax=ax,
            color=COLORS["BLUE"],
            width=0.65,
        )

        ax.set_title("Recorded Message Events")
        ax.set_xlabel("Event Type")
        ax.set_ylabel("Number of Events")
        ax.tick_params(axis="x", rotation=20)

        fig.tight_layout()
        display_chart(fig)

    preferred_columns = [
        "id",
        "message_id",
        "pipeline_run_id",
        "indicator_id",
        "worker_id",
        "event_type",
        "created_at",
        "details",
    ]

    visible_columns = [
        column for column in preferred_columns
        if column in event_df.columns
    ]

    st.markdown("#### Latest Message Events")

    if visible_columns:
        st.dataframe(
            event_df[visible_columns].head(50),
            width="stretch",
            hide_index=True,
        )
    else:
        st.dataframe(event_df.head(50), width="stretch", hide_index=True)

    # Individual message journey
    st.markdown("#### Individual Message Journey")

    if "message_id" in event_df.columns:

        message_ids = (
            event_df["message_id"]
            .dropna()
            .astype(str)
            .drop_duplicates()
            .tolist()
        )

        if message_ids:

            selected_message = st.selectbox(
                "Select a message ID",
                options=message_ids[:100],
            )

            selected_events = event_df[
                event_df["message_id"].astype(str) == selected_message
            ].copy()

            if "created_at" in selected_events.columns:
                selected_events = selected_events.sort_values(
                    "created_at"
                )

            st.write(f"Message ID: `{selected_message}`")

            journey_columns = [
                column for column in (
                    "event_type",
                    "worker_id",
                    "created_at",
                    "details",
                )
                if column in selected_events.columns
            ]

            st.dataframe(
                selected_events[journey_columns],
                width="stretch",
                hide_index=True,
            )

            journey_types = (
                selected_events["event_type"]
                .fillna("")
                .astype(str)
                .str.upper()
                .tolist()
                if "event_type" in selected_events.columns
                else []
            )

            if "ACKNOWLEDGED" in journey_types:
                st.success("This message was successfully acknowledged.")

            elif "FAILED" in journey_types:
                st.error("This message has a recorded failure.")

            elif "PUBLISHED" in journey_types:
                st.info(
                    "This message was published. Check for a RECEIVED "
                    "or ACKNOWLEDGED event."
                )

        else:
            st.info("No message IDs are available in these event records.")

    else:
        st.info("Message IDs are not included in the event response.")

else:
    st.info("No RabbitMQ message lifecycle events have been recorded.")

# =========================================================
# LOCAL DOCKER CONTAINER MONITORING
# =========================================================

st.divider()
st.subheader("Docker Container Monitoring")

docker_output, docker_error = docker_command([
    "docker",
    "compose",
    "ps",
    "--format",
    "json",
])

containers = parse_docker_json(docker_output)

if docker_error:

    st.warning(
        "Local Docker information is unavailable. Streamlit Community "
        "Cloud cannot inspect Docker Desktop on your Windows computer."
    )

    st.caption(
        "Production API and Neon monitoring above work independently "
        "of your local Docker installation."
    )

elif containers:

    container_rows = []

    for container in containers:

        ports = container.get(
            "Publishers",
            container.get("Ports", ""),
        )

        if isinstance(ports, list):
            ports = ", ".join(str(port) for port in ports)

        container_rows.append({
            "Container": container.get(
                "Name",
                container.get("Service", "Unknown"),
            ),
            "Image": container.get("Image", "Unknown"),
            "State": container.get("State", "Unknown"),
            "Status": container.get("Status", "Unknown"),
            "Ports": ports,
        })

    container_df = pd.DataFrame(container_rows)

    running_count = sum(
        str(row["State"]).lower() == "running"
        for row in container_rows
    )

    c1, c2, c3 = st.columns(3)

    show_metric(c1, "Total Containers", len(container_rows))
    show_metric(c2, "Running", running_count)
    show_metric(c3, "Not Running", len(container_rows) - running_count)

    st.dataframe(
        container_df,
        width="stretch",
        hide_index=True,
    )

else:
    st.info("Docker returned no Compose containers.")

# =========================================================
# LOCAL RABBITMQ QUEUE MONITORING
# =========================================================

st.divider()
st.subheader("RabbitMQ Queue Monitoring")

queue_output, queue_error = docker_command([
    "docker",
    "compose",
    "exec",
    "-T",
    "rabbitmq",
    "rabbitmqctl",
    "list_queues",
    "name",
    "messages_ready",
    "messages_unacknowledged",
    "consumers",
])

if queue_error:

    st.warning(
        "Live RabbitMQ queue depth is unavailable in this environment. "
        "Recorded message lifecycle events are shown above."
    )

elif queue_output:

    queue_rows = []

    for line in queue_output.splitlines():

        parts = line.split()

        if len(parts) < 4:
            continue

        try:
            ready = int(parts[-3])
            unacknowledged = int(parts[-2])
            consumers = int(parts[-1])
        except ValueError:
            continue

        queue_rows.append({
            "Queue": " ".join(parts[:-3]),
            "Messages Ready": ready,
            "Unacknowledged": unacknowledged,
            "Consumers": consumers,
        })

    if queue_rows:

        queue_df = pd.DataFrame(queue_rows)

        q1, q2, q3 = st.columns(3)

        show_metric(q1, "Messages Ready", queue_df["Messages Ready"].sum())
        show_metric(q2, "Unacknowledged", queue_df["Unacknowledged"].sum())
        show_metric(q3, "Active Consumers", queue_df["Consumers"].sum())

        st.dataframe(
            queue_df,
            width="stretch",
            hide_index=True,
        )

    else:
        st.info("No RabbitMQ queues were returned.")

else:
    st.info("RabbitMQ returned an empty queue response.")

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

    show_metric(p1, "Pulses Fetched", pipeline_status.get("pulses_fetched", 0))
    show_metric(p2, "Extracted", pipeline_status.get("extracted", 0))
    show_metric(p3, "Valid Indicators", pipeline_status.get("valid", 0))
    show_metric(p4, "Published", pipeline_status.get("published_count", 0))

    if pipeline_status.get("error_message"):
        st.error(f"Pipeline error: {pipeline_status['error_message']}")

    with st.expander("View complete pipeline status"):
        st.json(pipeline_status)

else:
    st.info("No pipeline status is available.")

# =========================================================
# PIPELINE HISTORY
# =========================================================

st.divider()
st.subheader("Pipeline Execution History")

if runs_error:

    st.warning(f"Pipeline history unavailable: {runs_error}")

elif run_list:

    runs_df = pd.DataFrame(run_list)

    preferred = [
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

    visible = [column for column in preferred if column in runs_df.columns]

    if visible:
        st.dataframe(
            runs_df[visible],
            width="stretch",
            hide_index=True,
        )
    else:
        st.dataframe(runs_df, width="stretch", hide_index=True)

else:
    st.info("No pipeline runs have been recorded.")

# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption("CYBERSENTINEL | DISTRIBUTED PROCESSING MONITOR")

st.caption(
    "OTX Publisher | RabbitMQ | Worker 1 | Worker 2 | Worker 3 | "
    "Neon PostgreSQL | FastAPI"
)
