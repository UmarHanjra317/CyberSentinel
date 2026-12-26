
import streamlit as st
import pandas as pd
import requests

from components.common import (
    configure_page,
    apply_theme,
    theme_selector,
    page_header,
    API_BASE,
    make_chart,
    format_number,
    display_chart,
    COLORS,
)


# =========================================================
# PAGE CONFIGURATION
# =========================================================

configure_page("CyberSentinel | ETL & EDA")

colors = apply_theme()

theme_selector()

page_header(
    "ETL & EDA Analytics",
    "Explore extracted threat intelligence, data transformation, "
    "data quality, missing values and statistical distributions.",
    ":material/analytics:",
)


# =========================================================
# LOAD PROCESSED DATA FROM PRODUCTION API
# =========================================================

st.subheader("Loading Threat Intelligence")

BATCH_SIZE = 1000
offset = 0
all_records = []

try:

    with st.spinner("Fetching indicators from Neon database..."):

        while True:

            response = requests.get(
                f"{API_BASE}/indicators",
                params={
                    "limit": BATCH_SIZE,
                    "offset": offset,
                },
                timeout=60,
            )

            response.raise_for_status()

            records = response.json()

            if not isinstance(records, list):
                raise ValueError(
                    "API returned an unexpected data format."
                )

            all_records.extend(records)

            if len(records) < BATCH_SIZE:
                break

            offset += BATCH_SIZE

except (requests.RequestException, ValueError) as error:

    st.error(f"Could not load cloud indicators: {error}")

    st.stop()


df = pd.DataFrame(all_records)

if df.empty:

    st.warning(
        "No indicator records were found in the cloud database."
    )

    st.stop()


st.success(
    f"Successfully loaded {format_number(len(df))} indicators "
    "from the production database."
)

st.caption("Data source: Vercel API → Neon PostgreSQL")

st.caption(
    f"Original dataset records: {format_number(len(df))}"
)


# =========================================================
# DATA FILTERS
# =========================================================

st.divider()

st.subheader("Data Filters")

filtered_df = df.copy()

filter_col1, filter_col2, filter_col3 = st.columns([2, 2, 1])


with filter_col1:

    if "indicator_type" in df.columns:

        type_values = (
            df["indicator_type"]
            .fillna("Unknown")
            .astype(str)
        )

        types = sorted(type_values.unique().tolist())

        selected_types = st.multiselect(
            "Indicator Type",
            options=types,
            default=types,
            key="etl_indicator_types",
        )

        if selected_types:

            filtered_df = filtered_df[
                type_values.isin(selected_types)
            ]

        else:

            filtered_df = filtered_df.iloc[0:0]


with filter_col2:

    if "severity" in df.columns:

        severity_values = (
            df["severity"]
            .fillna("Unknown")
            .astype(str)
            .str.upper()
        )

        severities = sorted(
            severity_values.unique().tolist()
        )

        selected_severities = st.multiselect(
            "Threat Severity",
            options=severities,
            default=severities,
            key="etl_severities",
        )

        if selected_severities:

            filtered_df = filtered_df[
                severity_values.isin(selected_severities)
            ]

        else:

            filtered_df = filtered_df.iloc[0:0]


with filter_col3:

    st.write("")

    if st.button(
        "Reset Filters",
        width="stretch",
    ):

        st.session_state["etl_indicator_types"] = (
            sorted(
                df["indicator_type"]
                .fillna("Unknown")
                .astype(str)
                .unique()
                .tolist()
            )
            if "indicator_type" in df.columns
            else []
        )

        st.session_state["etl_severities"] = (
            sorted(
                df["severity"]
                .fillna("Unknown")
                .astype(str)
                .str.upper()
                .unique()
                .tolist()
            )
            if "severity" in df.columns
            else []
        )

        st.rerun()


st.caption(
    f"Filtered records: {format_number(len(filtered_df))} "
    f"out of {format_number(len(df))}"
)


# =========================================================
# EMPTY FILTER RESULT
# =========================================================

if filtered_df.empty:

    st.warning(
        "No records match the selected filters. "
        "Change your filters or reset them."
    )

    st.stop()


st.divider()


# =========================================================
# DATA QUALITY OVERVIEW
# =========================================================

st.subheader("Data Quality Overview")

total_rows = len(filtered_df)

total_columns = len(filtered_df.columns)

missing_values = int(
    filtered_df.isna().sum().sum()
)

duplicate_rows = int(
    filtered_df.duplicated().sum()
)

complete_rows = int(
    filtered_df.notna().all(axis=1).sum()
)

total_cells = total_rows * total_columns

missing_percentage = (
    (missing_values / total_cells) * 100
    if total_cells
    else 0
)

duplicate_percentage = (
    (duplicate_rows / total_rows) * 100
    if total_rows
    else 0
)

completeness = (
    (complete_rows / total_rows) * 100
    if total_rows
    else 0
)


m1, m2, m3, m4 = st.columns(4)

m1.metric(
    "Total Records",
    format_number(total_rows),
)

m2.metric(
    "Columns",
    format_number(total_columns),
)

m3.metric(
    "Missing Values",
    format_number(missing_values),
    help=f"{missing_percentage:.2f}% of all dataset cells.",
)

m4.metric(
    "Duplicate Rows",
    format_number(duplicate_rows),
    help=f"{duplicate_percentage:.2f}% of filtered records.",
)


quality_col1, quality_col2 = st.columns(2)

with quality_col1:

    st.markdown("**Data Completeness**")

    st.progress(
        completeness / 100,
        text=f"{completeness:.2f}% complete records",
    )


with quality_col2:

    st.markdown("**Missing Data Percentage**")

    st.progress(
        missing_percentage / 100,
        text=f"{missing_percentage:.2f}% missing cells",
    )


st.divider()


# =========================================================
# DATASET PREVIEW
# =========================================================

st.subheader("Processed Dataset")

preview_limit = st.selectbox(
    "Number of records to display",
    options=[10, 25, 50, 100, 250],
    index=3,
)

st.dataframe(
    filtered_df.head(preview_limit),
    width="stretch",
    hide_index=True,
)

st.caption(
    f"Showing {min(preview_limit, len(filtered_df)):,} "
    f"of {len(filtered_df):,} filtered records."
)


# =========================================================
# EXPLORATORY DATA ANALYSIS
# =========================================================

st.divider()

st.subheader("Exploratory Data Analysis")

chart1, chart2 = st.columns(2)


# ---------------------------------------------------------
# INDICATOR TYPE DISTRIBUTION
# ---------------------------------------------------------

with chart1:

    st.markdown("**Indicator Type Distribution**")

    if "indicator_type" in filtered_df.columns:

        counts = (
            filtered_df["indicator_type"]
            .fillna("Unknown")
            .astype(str)
            .value_counts()
        )

        if not counts.empty:

            fig, ax = make_chart((7, 4))

            counts.plot(
                kind="bar",
                ax=ax,
                color=COLORS["ORANGE"],
                width=0.65,
            )

            ax.set_title("Indicators by Type")

            ax.set_xlabel("Indicator Type")

            ax.set_ylabel("Number of Records")

            ax.tick_params(
                axis="x",
                rotation=25,
            )

            fig.tight_layout()

            display_chart(fig)

        else:

            st.info(
                "No indicator type data is available."
            )

    else:

        st.info("indicator_type column not found.")


# ---------------------------------------------------------
# SEVERITY DISTRIBUTION
# ---------------------------------------------------------

with chart2:

    st.markdown("**Severity Distribution**")

    if "severity" in filtered_df.columns:

        counts = (
            filtered_df["severity"]
            .fillna("Unknown")
            .astype(str)
            .str.upper()
            .value_counts()
        )

        if not counts.empty:

            fig, ax = make_chart((7, 4))

            counts.plot(
                kind="bar",
                ax=ax,
                color=COLORS["ORANGE_LIGHT"],
                width=0.65,
            )

            ax.set_title("Indicators by Severity")

            ax.set_xlabel("Severity")

            ax.set_ylabel("Number of Records")

            ax.tick_params(
                axis="x",
                rotation=25,
            )

            fig.tight_layout()

            display_chart(fig)

        else:

            st.info(
                "No severity data is available."
            )

    else:

        st.info("severity column not found.")


# =========================================================
# NUMERICAL ANALYSIS
# =========================================================

st.divider()

st.subheader("Numerical Analysis")

numeric_columns = filtered_df.select_dtypes(
    include="number"
).columns.tolist()


if numeric_columns:

    selected_column = st.selectbox(
        "Select numerical variable",
        options=numeric_columns,
        key="etl_numeric_column",
    )

    values = pd.to_numeric(
        filtered_df[selected_column],
        errors="coerce",
    ).dropna()

    if not values.empty:

        stat1, stat2, stat3, stat4 = st.columns(4)

        stat1.metric(
            "Mean",
            f"{values.mean():,.2f}",
        )

        stat2.metric(
            "Median",
            f"{values.median():,.2f}",
        )

        stat3.metric(
            "Minimum",
            f"{values.min():,.2f}",
        )

        stat4.metric(
            "Maximum",
            f"{values.max():,.2f}",
        )


        extra1, extra2, extra3 = st.columns(3)

        extra1.metric(
            "Standard Deviation",
            f"{values.std():,.2f}",
        )

        extra2.metric(
            "25th Percentile",
            f"{values.quantile(0.25):,.2f}",
        )

        extra3.metric(
            "75th Percentile",
            f"{values.quantile(0.75):,.2f}",
        )


        fig, ax = make_chart((10, 4))

        ax.hist(
            values,
            bins=min(20, max(1, values.nunique())),
            color=COLORS["ORANGE"],
            edgecolor=COLORS["BG"],
            alpha=0.9,
        )

        ax.set_title(
            f"Distribution of {selected_column}"
        )

        ax.set_xlabel(selected_column)

        ax.set_ylabel("Frequency")

        fig.tight_layout()

        display_chart(fig)

    else:

        st.info(
            "The selected column contains no valid numerical values."
        )

else:

    st.info(
        "No numerical columns are available for analysis."
    )


# =========================================================
# MISSING VALUE ANALYSIS
# =========================================================

st.divider()

st.subheader("Missing Value Analysis")

missing = (
    filtered_df.isna()
    .sum()
    .sort_values(ascending=False)
)

missing = missing[missing > 0]


if not missing.empty:

    missing_df = pd.DataFrame({
        "Column": missing.index,
        "Missing Values": missing.values,
        "Missing Percentage": (
            missing.values / len(filtered_df) * 100
        ).round(2),
    })

    fig, ax = make_chart((10, 4))

    missing.plot(
        kind="bar",
        ax=ax,
        color=COLORS["ORANGE"],
        width=0.65,
    )

    ax.set_title("Missing Values by Column")

    ax.set_xlabel("Columns")

    ax.set_ylabel("Missing Values")

    ax.tick_params(
        axis="x",
        rotation=30,
    )

    fig.tight_layout()

    display_chart(fig)

    st.markdown("**Missing Value Details**")

    st.dataframe(
        missing_df,
        width="stretch",
        hide_index=True,
    )

else:

    st.success(
        "No missing values were found in the filtered dataset."
    )


# =========================================================
# DUPLICATE RECORD ANALYSIS
# =========================================================

st.divider()

st.subheader("Duplicate Record Analysis")

if duplicate_rows > 0:

    st.warning(
        f"{format_number(duplicate_rows)} duplicate rows "
        "were detected in the filtered dataset."
    )

    duplicate_df = filtered_df[
        filtered_df.duplicated(keep=False)
    ]

    st.dataframe(
        duplicate_df.head(50),
        width="stretch",
        hide_index=True,
    )

else:

    st.success(
        "No duplicate rows were detected."
    )


# =========================================================
# EXPORT FILTERED DATA
# =========================================================

st.divider()

st.subheader("Export Analysis Data")

csv_output = filtered_df.to_csv(
    index=False,
).encode("utf-8-sig")

st.download_button(
    label="Download Filtered CSV",
    data=csv_output,
    file_name="cybersentinel_filtered_data.csv",
    mime="text/csv",
    width="stretch",
)


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "CYBERSENTINEL | ETL & EXPLORATORY DATA ANALYSIS"
)

st.caption(
    "Data Extraction | Transformation | Validation "
    "| Statistical Analysis"
)
