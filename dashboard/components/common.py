
import os
import streamlit as st
import requests
import matplotlib.pyplot as plt

from pathlib import Path
from decimal import Decimal, InvalidOperation


# =========================================================
# PROJECT CONFIGURATION
# =========================================================

ROOT_DIR = Path(__file__).resolve().parents[2]

PROCESSED_DIR = ROOT_DIR / "data" / "processed"

# Vercel Production API
DEFAULT_API_BASE = (
    "https://cybersentinel-jzovb8e79-7-all.vercel.app"
)

try:
    API_BASE = st.secrets.get(
        "API_BASE",
        os.getenv("API_BASE", DEFAULT_API_BASE)
    )
except Exception:
    API_BASE = os.getenv("API_BASE", DEFAULT_API_BASE)

API_BASE = API_BASE.rstrip("/")

DEFAULT_TIMEOUT = 8


# =========================================================
# CYBERSENTINEL COLOR PALETTE
# =========================================================

COLORS = {
    "BG": "#0E0E0E",
    "CARD": "#1A1A1A",
    "SIDEBAR": "#141414",
    "TEXT": "#FFFFFF",
    "MUTED": "#A3A3A3",
    "BORDER": "#303030",
    "ORANGE": "#D14F0F",
    "ORANGE_LIGHT": "#F07836",
    "BLUE": "#6486A8",
    "PURPLE": "#9B85C9",
    "GREEN": "#22C55E",
    "YELLOW": "#EAB308",
    "RED": "#EF4444",
    "GRID": "#303030",
}


# =========================================================
# PAGE CONFIGURATION
# =========================================================

def configure_page(title="CyberSentinel"):

    st.set_page_config(
        page_title=title,
        page_icon="\U0001F6E1",
        layout="wide",
        initial_sidebar_state="expanded",
    )


# =========================================================
# GLOBAL THEME
# =========================================================

def apply_theme():

    return COLORS.copy()


# =========================================================
# SIDEBAR NAVIGATION
# =========================================================

def theme_selector():

    st.sidebar.markdown("## CyberSentinel")

    st.sidebar.page_link(
        "Home.py",
        label="Security Operations Center",
        icon=":material/home:",
    )

    st.sidebar.page_link(
        "pages/1_ETL_EDA.py",
        label="ETL & EDA",
        icon=":material/analytics:",
    )

    st.sidebar.page_link(
        "pages/2_Docker_Monitoring.py",
        label="Docker Monitoring",
        icon=":material/settings:",
    )


# =========================================================
# PAGE HEADER
# =========================================================

def page_header(title, subtitle, icon="S"):

    st.title(f"{icon} {title}")
    st.caption(subtitle)
    st.divider()


# =========================================================
# METRIC CARD
# =========================================================

def metric_card(label, value, color=None, description=""):

    with st.container(border=True):

        st.metric(
            label=label,
            value=value,
            help=description if description else None,
        )


# =========================================================
# FASTAPI GET REQUEST
# =========================================================

def get_api(path, timeout=DEFAULT_TIMEOUT):

    url = f"{API_BASE}/{path.lstrip('/')}"

    try:

        response = requests.get(
            url,
            timeout=timeout,
        )

        response.raise_for_status()

        try:
            return response.json(), None

        except ValueError:
            return None, "API returned an invalid JSON response."

    except requests.Timeout:
        return None, "API request timed out."

    except requests.ConnectionError:
        return None, "Cannot connect to CyberSentinel API."

    except requests.HTTPError as error:

        status = (
            error.response.status_code
            if error.response is not None
            else "Unknown"
        )

        return None, f"API HTTP error: {status}"

    except requests.RequestException as error:
        return None, f"API request failed: {error}"


# =========================================================
# FASTAPI POST REQUEST
# =========================================================

def post_api(path, timeout=15):

    url = f"{API_BASE}/{path.lstrip('/')}"

    try:

        response = requests.post(
            url,
            timeout=timeout,
        )

        response.raise_for_status()

        try:
            return response.json(), None

        except ValueError:
            return {"message": response.text}, None

    except requests.Timeout:
        return None, "API request timed out."

    except requests.ConnectionError:
        return None, "Cannot connect to CyberSentinel API."

    except requests.HTTPError as error:

        status = (
            error.response.status_code
            if error.response is not None
            else "Unknown"
        )

        return None, f"API HTTP error: {status}"

    except requests.RequestException as error:
        return None, f"API request failed: {error}"


# =========================================================
# LATEST PROCESSED CSV
# =========================================================

def latest_csv():

    if not PROCESSED_DIR.exists():
        return None

    try:

        files = [
            file
            for file in PROCESSED_DIR.glob("*.csv")
            if file.is_file()
        ]

        if not files:
            return None

        return max(
            files,
            key=lambda file: file.stat().st_mtime,
        )

    except OSError:
        return None


# =========================================================
# NUMBER FORMATTING
# =========================================================

def format_number(value):

    if value is None:
        return "-"

    try:

        number = Decimal(str(value))

        if not number.is_finite():
            return "-"

        if number == number.to_integral_value():
            return f"{int(number):,}"

        return f"{number:,.2f}".rstrip("0").rstrip(".")

    except (InvalidOperation, ValueError, TypeError):
        return str(value)


# =========================================================
# MATPLOTLIB CHART CONFIGURATION
# =========================================================

def make_chart(figsize=(9, 4)):

    colors = COLORS

    fig, ax = plt.subplots(
        figsize=figsize,
        constrained_layout=False,
    )

    fig.patch.set_facecolor(colors["CARD"])
    ax.set_facecolor(colors["CARD"])

    ax.tick_params(
        axis="both",
        colors=colors["MUTED"],
        labelsize=9,
    )

    ax.xaxis.label.set_color(colors["TEXT"])
    ax.yaxis.label.set_color(colors["TEXT"])
    ax.title.set_color(colors["TEXT"])

    for spine in ax.spines.values():
        spine.set_color(colors["BORDER"])

    ax.grid(
        True,
        color=colors["GRID"],
        alpha=0.7,
        linestyle="--",
        linewidth=0.6,
    )

    ax.set_axisbelow(True)

    return fig, ax


# =========================================================
# CHART COLOR CYCLE
# =========================================================

def chart_colors():

    return [
        COLORS["ORANGE"],
        COLORS["BLUE"],
        COLORS["GREEN"],
        COLORS["PURPLE"],
        COLORS["YELLOW"],
        COLORS["RED"],
    ]


# =========================================================
# CHART DISPLAY HELPER
# =========================================================

def display_chart(fig, close=True):

    st.pyplot(
        fig,
        width="stretch",
    )

    if close:
        plt.close(fig)


# =========================================================
# STATUS DISPLAY
# =========================================================

def show_api_status():

    data, error = get_api("/health")

    if error:
        st.sidebar.error("API Offline")
        return False

    st.sidebar.success("API Connected")
    return True


# =========================================================
# PLATFORM INFORMATION
# =========================================================

def platform_footer():

    st.divider()

    st.caption(
        "CYBERSENTINEL | SECURITY OPERATIONS CENTER"
    )

    st.caption(
        "Threat Intelligence | ETL | PostgreSQL | RabbitMQ "
        "| Distributed Workers"
    )
