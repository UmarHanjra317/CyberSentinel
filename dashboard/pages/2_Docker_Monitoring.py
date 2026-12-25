
import json
import subprocess
from pathlib import Path

import pandas as pd
import streamlit as st

from components.common import (
    configure_page,
    apply_theme,
    theme_selector,
    page_header,
    get_api,
    make_chart,
    chart_colors,
    format_number,
    display_chart,
    COLORS,
)


# =========================================================
# PROJECT CONFIGURATION
# =========================================================

ROOT_DIR = Path(__file__).resolve().parents[2]


# =========================================================
# PAGE CONFIGURATION
# =========================================================

configure_page("CyberSentinel | Docker Monitoring")

colors = apply_theme()

theme_selector()

page_header(
    "Docker & Distributed Monitoring",
    "Monitor container health, RabbitMQ message processing, "
    "worker distribution and pipeline execution.",
    "Material/developer_board:🖥️ ",
)


# =========================================================
# REFRESH CONTROLS
# =========================================================

refresh_col, info_col = st.columns([1, 2])

with refresh_col:

    if st.button(
        " Refresh Monitoring",
        width="stretch",
        type="primary",
    ):
        st.rerun()

with info_col:

    st.caption(
        "Data is retrieved from Docker and the CyberSentinel API."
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
            "workers",
            "events",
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


def safe_int(value, default=0):

    try:
        return int(value)

    except (ValueError, TypeError, OverflowError):
        return default


def docker_command(command):

    try:

        result = subprocess.run(
            command,
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

        if result.returncode != 0:

            error = result.stderr.strip() or result.stdout.strip()

            return None, error or "Docker command failed."

        return result.stdout.strip(), None

    except subprocess.TimeoutExpired:

        return None, "Docker command timed out."

    except FileNotFoundError:

        return None, "Docker CLI was not found. Check Docker installation."

    except OSError as error:

        return None, str(error)


# =========================================================
# DOCKER JSON PARSER
# =========================================================

def parse_docker_output(output):

    if not output:
        return []

    containers = []

    # First try a JSON array or a single JSON object.

    try:

        parsed = json.loads(output)

        if isinstance(parsed, list):
            return parsed

        if isinstance(parsed, dict):
            return [parsed]

    except json.JSONDecodeError:
        pass

    # Docker Compose can also return JSON Lines.

    for line in output.splitlines():

        line = line.strip()

        if not line:
            continue

        try:

            item = json.loads(line)

            if isinstance(item, dict):
                containers.append(item)

        except json.JSONDecodeError:
            continue

    return containers


# =========================================================
# RABBITMQ QUEUE PARSER
# =========================================================

def parse_queue_output(output):

    queue_rows = []

    if not output:
        return queue_rows

    for line in output.splitlines():

        parts = line.split()

        # Expected format:
        # queue_name messages_ready messages_unacknowledged consumers
        #
        # Ignore informational lines and column headers.
        # The final three fields must be numeric.

        if len(parts) < 4:
            continue

        try:

            ready = int(parts[-3])

            unacknowledged = int(parts[-2])

            consumers = int(parts[-1])

        except (ValueError, TypeError):
            continue

        queue_name = " ".join(parts[:-3])

        if not queue_name:
            continue

        queue_rows.append({
            "Queue": queue_name,
            "Messages Ready": ready,
            "Unacknowledged": unacknowledged,
            "Consumers": consumers,
        })

    return queue_rows


# =========================================================
# LOAD API DATA
# =========================================================

statistics, stats_error = get_api("/statistics")

workers, workers_error = get_api("/workers")

events, events_error = get_api("/message-events?limit=100")

pipeline_runs, runs_error = get_api("/pipeline/runs")

pipeline_status, pipeline_error = get_api("/pipeline/status")

worker_list = as_list(workers)

event_list = as_list(events)

run_list = as_list(pipeline_runs)


# =========================================================
# DOCKER CONTAINER STATUS
# =========================================================

st.divider()

st.subheader("Docker Container Status")

docker_output, docker_error = docker_command([
    "docker",
    "compose",
    "ps",
    "--format",
    "json",
])

containers = parse_docker_output(docker_output)


if docker_error:

    st.error(
        f"Docker information unavailable: {docker_error}"
    )

elif containers:

    running_count = sum(
        1
        for item in containers
        if str(
            get_value(item, "State", "state", default="")
        ).lower() == "running"
    )

    stopped_count = len(containers) - running_count

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Total Containers",
        format_number(len(containers)),
    )

    c2.metric(
        "Running",
        format_number(running_count),
    )

    c3.metric(
        "Not Running",
        format_number(stopped_count),
    )

    container_rows = []

    for item in containers:

        ports = get_value(
            item,
            "Publishers",
            "Ports",
            "ports",
            default="",
        )

        # Convert Docker publisher information into readable text.

        if isinstance(ports, list):

            port_strings = []

            for port in ports:

                if isinstance(port, dict):

                    published = port.get("PublishedPort", "")

                    target = port.get("TargetPort", "")

                    protocol = port.get("Protocol", "tcp")

                    host = port.get("URL", "")

                    if published and target:

                        port_strings.append(
                            f"{host}:{published}->{target}/{protocol}"
                        )

                else:

                    port_strings.append(str(port))

            ports = ", ".join(port_strings)

        container_rows.append({
            "Name": get_value(
                item,
                "Name",
                "name",
                default="Unknown",
            ),
            "Image": get_value(
                item,
                "Image",
                "image",
                default="Unknown",
            ),
            "State": get_value(
                item,
                "State",
                "state",
                default="Unknown",
            ),
            "Status": get_value(
                item,
                "Status",
                "status",
                default="Unknown",
            ),
            "Ports": ports,
        })

    st.dataframe(
        pd.DataFrame(container_rows),
        width="stretch",
        hide_index=True,
    )

else:

    st.warning("No Docker containers were returned.")


# =========================================================
# RABBITMQ MESSAGE QUEUE
# =========================================================

st.divider()

st.subheader("RabbitMQ Message Queue")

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
        "RabbitMQ queue information is unavailable. "
        "Check whether the RabbitMQ container is running."
    )

else:

    queue_rows = parse_queue_output(queue_output)

    if queue_rows:

        queue_df = pd.DataFrame(queue_rows)

        st.dataframe(
            queue_df,
            width="stretch",
            hide_index=True,
        )

        ready = sum(
            row["Messages Ready"]
            for row in queue_rows
        )

        unacknowledged = sum(
            row["Unacknowledged"]
            for row in queue_rows
        )

        consumers = sum(
            row["Consumers"]
            for row in queue_rows
        )

        q1, q2, q3 = st.columns(3)

        q1.metric(
            "Messages Ready",
            format_number(ready),
        )

        q2.metric(
            "Unacknowledged",
            format_number(unacknowledged),
        )

        q3.metric(
            "Active Consumers",
            format_number(consumers),
        )

    else:

        st.info(
            "No RabbitMQ queue records were returned."
        )


# =========================================================
# DISTRIBUTED WORKER PERFORMANCE
# =========================================================

st.divider()

st.subheader("Distributed Worker Performance")

if workers_error:

    st.warning(
        f"Worker API unavailable: {workers_error}"
    )

elif worker_list:

    worker_columns = st.columns(
        min(len(worker_list), 3)
    )

    for index, worker in enumerate(worker_list):

        with worker_columns[index % len(worker_columns)]:

            name = get_value(
                worker,
                "worker_id",
                "name",
                "id",
                default=f"Worker {index + 1}",
            )

            processed = safe_int(
                get_value(worker, "total_processed", default=0)
            )

            successful = safe_int(
                get_value(worker, "successful", default=0)
            )

            failed = safe_int(
                get_value(worker, "failed", default=0)
            )

            processing_time = safe_int(
                get_value(worker, "total_processing_ms", default=0)
            )

            with st.container(border=True):

                st.markdown(f"### \U00002699 {name}")

                st.metric(
                    "Total Processed",
                    format_number(processed),
                )

                st.caption(
                    f"Successful: {format_number(successful)}"
                )

                st.caption(
                    f"Failed: {format_number(failed)}"
                )

                st.caption(
                    f"Processing time: {format_number(processing_time)} ms"
                )

    # Worker processing distribution chart.

    worker_df = pd.DataFrame(worker_list)

    worker_id_column = next(
        (
            column
            for column in ("worker_id", "name", "id")
            if column in worker_df.columns
        ),
        None,
    )

    if (
        worker_id_column
        and "total_processed" in worker_df.columns
    ):

        chart_df = worker_df.copy()

        chart_df["total_processed"] = pd.to_numeric(
            chart_df["total_processed"],
            errors="coerce",
        ).fillna(0)

        fig, ax = make_chart((9, 4))

        ax.bar(
            chart_df[worker_id_column].astype(str),
            chart_df["total_processed"],
            color=COLORS["ORANGE"],
            width=0.6,
        )

        ax.set_title("Messages Processed by Worker")

        ax.set_xlabel("Worker")

        ax.set_ylabel("Messages Processed")

        fig.tight_layout()

        display_chart(fig)

else:

    st.info(
        "No worker statistics are currently available."
    )


# =========================================================
# RABBITMQ MESSAGE LIFECYCLE
# =========================================================

st.divider()

st.subheader("RabbitMQ Message Lifecycle")

if events_error:

    st.warning(
        f"Message event API unavailable: {events_error}"
    )

elif event_list:

    event_df = pd.DataFrame(event_list)

    if "event_type" in event_df.columns:

        event_counts = (
            event_df["event_type"]
            .fillna("UNKNOWN")
            .astype(str)
            .str.upper()
            .value_counts()
        )

        e1, e2, e3, e4 = st.columns(4)

        e1.metric(
            "Published",
            format_number(event_counts.get("PUBLISHED", 0)),
        )

        e2.metric(
            "Received",
            format_number(event_counts.get("RECEIVED", 0)),
        )

        e3.metric(
            "Acknowledged",
            format_number(event_counts.get("ACKNOWLEDGED", 0)),
        )

        e4.metric(
            "Failed",
            format_number(event_counts.get("FAILED", 0)),
        )

        fig, ax = make_chart((9, 4))

        event_counts.plot(
            kind="bar",
            ax=ax,
            color=chart_colors()[:len(event_counts)],
            width=0.6,
        )

        ax.set_title("Message Event Distribution")

        ax.set_xlabel("Event Type")

        ax.set_ylabel("Event Count")

        ax.tick_params(
            axis="x",
            rotation=20,
        )

        fig.tight_layout()

        display_chart(fig)

    preferred = [
        "id",
        "message_id",
        "pipeline_run_id",
        "indicator_id",
        "worker_id",
        "event_type",
        "created_at",
        "details",
    ]

    visible = [
        column
        for column in preferred
        if column in event_df.columns
    ]

    st.markdown("**Latest Message Events**")

    st.dataframe(
        event_df[visible].head(30)
        if visible
        else event_df.head(30),
        width="stretch",
        hide_index=True,
    )

else:

    st.info(
        "No message lifecycle events are available."
    )


# =========================================================
# PIPELINE STATUS
# =========================================================

st.divider()

st.subheader("Pipeline Status")

if pipeline_error:

    st.warning(
        f"Pipeline status unavailable: {pipeline_error}"
    )

elif isinstance(pipeline_status, dict):

    status = str(
        get_value(
            pipeline_status,
            "status",
            "state",
            default="Unknown",
        )
    ).upper()

    if status in (
        "SUCCESS",
        "COMPLETED",
        "RUNNING",
        "ACTIVE",
    ):

        st.success(f"Pipeline status: {status}")

    elif status in ("FAILED", "ERROR"):

        st.error(f"Pipeline status: {status}")

    else:

        st.info(f"Pipeline status: {status}")

    with st.expander("View complete pipeline status"):

        st.json(pipeline_status)

else:

    st.info(
        "No pipeline status information is available."
    )


# =========================================================
# PIPELINE EXECUTION HISTORY
# =========================================================

st.divider()

st.subheader("Pipeline Execution History")

if runs_error:

    st.warning(
        f"Pipeline history unavailable: {runs_error}"
    )

elif run_list:

    runs_df = pd.DataFrame(run_list)

    preferred = [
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

    visible = [
        column
        for column in preferred
        if column in runs_df.columns
    ]

    st.dataframe(
        runs_df[visible].head(20)
        if visible
        else runs_df.head(20),
        width="stretch",
        hide_index=True,
    )

else:

    st.info(
        "No pipeline runs have been recorded."
    )


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "CYBERSENTINEL | DISTRIBUTED PROCESSING MONITOR"
)

st.caption(
    "Docker | RabbitMQ | PostgreSQL | FastAPI | Streamlit"
)






