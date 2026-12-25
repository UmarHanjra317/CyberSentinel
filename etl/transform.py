
import json
import re
import ipaddress

from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from loguru import logger

from config.settings import RAW_DIR, PROCESSED_DIR


# --------------------------------------------------
# 1. VALIDATION FUNCTIONS
# --------------------------------------------------

HASH_PATTERNS = {
    "MD5": r"^[a-fA-F0-9]{32}$",
    "SHA1": r"^[a-fA-F0-9]{40}$",
    "SHA256": r"^[a-fA-F0-9]{64}$"
}


def validate_ip(value):

    try:
        ipaddress.ip_address(value.strip())
        return True

    except ValueError:
        return False


def validate_domain(value):

    value = value.strip().rstrip(".")

    if not value or len(value) > 253:
        return False

    try:
        domain = value.encode("idna").decode("ascii")

    except UnicodeError:
        return False

    labels = domain.split(".")

    if len(labels) < 2:
        return False

    return all(
        len(label) <= 63
        and re.fullmatch(
            r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?",
            label
        )
        for label in labels
    )


def validate_url(value):

    try:
        parsed = urlparse(value.strip())

        if parsed.scheme.lower() not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        try:
            ipaddress.ip_address(parsed.hostname)
            return True

        except ValueError:
            return validate_domain(parsed.hostname)

    except (ValueError, UnicodeError):
        return False


def detect_hash(value):

    for hash_type, pattern in HASH_PATTERNS.items():

        if re.fullmatch(pattern, value.strip()):
            return hash_type

    return None


# --------------------------------------------------
# 2. NORMALIZE INDICATOR TYPES
# --------------------------------------------------

def normalize_indicator_type(raw_type, value):

    raw_type = str(raw_type or "").upper().strip()
    value = str(value).strip()

    if raw_type in ("IP", "IPV4", "IPV6"):
        return "IP" if validate_ip(value) else None

    if raw_type in ("DOMAIN", "HOSTNAME"):
        return "DOMAIN" if validate_domain(value) else None

    if raw_type in ("URL", "URI"):
        return "URL" if validate_url(value) else None

    if "MD5" in raw_type:
        return (
            "MD5"
            if re.fullmatch(HASH_PATTERNS["MD5"], value)
            else None
        )

    if "SHA1" in raw_type or "SHA-1" in raw_type:
        return (
            "SHA1"
            if re.fullmatch(HASH_PATTERNS["SHA1"], value)
            else None
        )

    if "SHA256" in raw_type or "SHA-256" in raw_type:
        return (
            "SHA256"
            if re.fullmatch(HASH_PATTERNS["SHA256"], value)
            else None
        )

    # Infer type when source type is unavailable.

    if validate_ip(value):
        return "IP"

    if validate_url(value):
        return "URL"

    if detect_hash(value):
        return detect_hash(value)

    if validate_domain(value):
        return "DOMAIN"

    return None


# --------------------------------------------------
# 3. PROJECT-DERIVED SEVERITY
# --------------------------------------------------

def classify_severity(text):

    text = str(text).lower()

    critical_keywords = [
        "active exploitation",
        "critical vulnerability",
        "zero-day",
        "ransomware"
    ]

    high_keywords = [
        "malware",
        "botnet",
        "credential theft",
        "command and control",
        "phishing",
        "trojan"
    ]

    medium_keywords = [
        "suspicious",
        "scanning",
        "potentially malicious",
        "campaign"
    ]

    if any(word in text for word in critical_keywords):
        return "CRITICAL"

    if any(word in text for word in high_keywords):
        return "HIGH"

    if any(word in text for word in medium_keywords):
        return "MEDIUM"

    return "LOW"


def classify_confidence(pulse):

    # This is a project-derived data-quality category,
    # NOT an official OTX confidence score.

    has_name = bool(pulse.get("name"))
    has_description = bool(pulse.get("description"))
    has_adversary = bool(pulse.get("adversary"))
    has_tags = bool(pulse.get("tags"))

    score = sum([
        has_name,
        has_description,
        has_adversary,
        has_tags
    ])

    if score >= 4:
        return "HIGH"

    if score >= 2:
        return "MEDIUM"

    return "LOW"


# --------------------------------------------------
# 4. EXTRACT INDICATORS FROM RAW JSON
# --------------------------------------------------

def extract_indicators(raw_file):

    with open(raw_file, "r", encoding="utf-8") as file:
        raw_data = json.load(file)

    records = []

    for pulse in raw_data.get("results", []):

        pulse_id = pulse.get("id")
        pulse_name = pulse.get("name", "Unknown")
        description = pulse.get("description", "")
        adversary = pulse.get("adversary", "")

        tags = pulse.get("tags", [])

        if not isinstance(tags, list):
            tags = []

        created = pulse.get("created")
        modified = pulse.get("modified")

        indicators = pulse.get("indicators", [])

        if not isinstance(indicators, list):
            continue

        for indicator in indicators:

            if not isinstance(indicator, dict):
                continue

            value = str(
                indicator.get("indicator") or ""
            ).strip()

            if not value:
                continue

            raw_type = indicator.get("type", "")

            normalized_type = normalize_indicator_type(
                raw_type,
                value
            )

            records.append({

                "pulse_id": pulse_id,

                "pulse_name": pulse_name,

                "description": description,

                "adversary": adversary,

                "tags": ", ".join(
                    str(tag) for tag in tags
                ),

                "pulse_created": created,

                "pulse_modified": modified,

                "indicator": value,

                "original_type": raw_type,

                "indicator_type": normalized_type,

                "indicator_created": indicator.get("created"),

                "is_active": indicator.get("is_active"),

                "source": "AlienVault OTX"

            })

    return records


# --------------------------------------------------
# 5. CLEAN AND TRANSFORM DATA
# --------------------------------------------------

def transform_data(records):

    if not records:

        return pd.DataFrame(), {
            "extracted": 0,
            "valid": 0,
            "invalid": 0,
            "duplicates": 0,
            "final": 0
        }

    df = pd.DataFrame(records)

    extracted_count = len(df)

    # Normalize text fields.

    text_columns = [
        "indicator",
        "pulse_name",
        "description",
        "adversary",
        "tags",
        "source"
    ]

    for column in text_columns:

        df[column] = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # Remove whitespace and case differences for deduplication.

    df["indicator_key"] = (
        df["indicator"]
        .str.strip()
        .str.lower()
    )

    # Reject invalid indicator types.

    valid_mask = df["indicator_type"].notna()

    invalid_count = int((~valid_mask).sum())

    df = df.loc[valid_mask].copy()

    valid_count = len(df)

    # Remove duplicate indicators.

    before_deduplication = len(df)

    df = df.drop_duplicates(
        subset=["indicator_key"],
        keep="first"
    )

    duplicate_count = (
        before_deduplication - len(df)
    )

    # Convert timestamps to UTC-aware datetime values.

    for column in [
        "pulse_created",
        "pulse_modified",
        "indicator_created"
    ]:

        df[column] = pd.to_datetime(
            df[column],
            errors="coerce",
            utc=True
        )

    # Normalize active status.

    df["is_active"] = pd.to_numeric(
        df["is_active"],
        errors="coerce"
    )

    df["is_active"] = (
        df["is_active"]
        .map({1: True, 0: False})
        .astype("boolean")
    )

    # Calculate indicator age in days.

    current_time = pd.Timestamp.now(tz="UTC")

    df["indicator_age_days"] = (
        current_time - df["indicator_created"]
    ).dt.total_seconds() / 86400

    # Project-derived severity.

    df["project_severity"] = df.apply(
        lambda row: classify_severity(
            row["pulse_name"] + " " +
            row["description"] + " " +
            row["tags"]
        ),
        axis=1
    )

    # Project-derived confidence.

    df["project_confidence"] = df.apply(
        lambda row: classify_confidence({

            "name": row["pulse_name"],

            "description": row["description"],

            "adversary": row["adversary"],

            "tags": row["tags"]

        }),
        axis=1
    )

    # Preserve missing ages instead of treating them as zero.

    df["indicator_age_days"] = (
        df["indicator_age_days"]
        .replace([np.inf, -np.inf], np.nan)
    )

    # Add processing timestamp.

    df["processed_at"] = current_time

    df = df.drop(columns=["indicator_key"])

    df = df.reset_index(drop=True)

    summary = {

        "extracted": extracted_count,

        "valid": valid_count,

        "invalid": invalid_count,

        "duplicates": duplicate_count,

        "final": len(df)

    }

    return df, summary


# --------------------------------------------------
# 6. SAVE PROCESSED DATA
# --------------------------------------------------

def save_processed_data(df):

    timestamp = pd.Timestamp.now(
        tz="UTC"
    ).strftime("%Y%m%d_%H%M%S_%f")

    csv_file = (
        PROCESSED_DIR /
        f"processed_indicators_{timestamp}.csv"
    )

    json_file = (
        PROCESSED_DIR /
        f"processed_indicators_{timestamp}.json"
    )

    df.to_csv(
        csv_file,
        index=False,
        encoding="utf-8"
    )

    df.to_json(
        json_file,
        orient="records",
        indent=4,
        date_format="iso"
    )

    return csv_file, json_file


# --------------------------------------------------
# 7. COMPLETE ETL PIPELINE
# --------------------------------------------------

def run_etl(raw_file=None):

    # --------------------------------------------------
    # 1. SELECT RAW INPUT FILE
    # --------------------------------------------------

    if raw_file is None:

        raw_files = sorted(
            RAW_DIR.glob("otx_pulses_*.json"),
            key=lambda path: path.stat().st_mtime
        )

        if not raw_files:
            raise FileNotFoundError(
                "No raw OTX JSON files found."
            )

        raw_file = raw_files[-1]

    else:

        raw_file = Path(raw_file)

        if not raw_file.exists():
            raise FileNotFoundError(
                f"Raw file does not exist: {raw_file}"
            )

    logger.info(
        f"Reading raw file: {raw_file.name}"
    )

    # --------------------------------------------------
    # 2. EXTRACT
    # --------------------------------------------------

    records = extract_indicators(raw_file)

    logger.info(
        f"Extracted {len(records)} indicator records."
    )

    # --------------------------------------------------
    # 3. TRANSFORM
    # --------------------------------------------------

    df, summary = transform_data(records)

    if df.empty:
        raise ValueError(
            "No valid indicators were found."
        )

    # --------------------------------------------------
    # 4. SAVE PROCESSED DATA
    # --------------------------------------------------

    csv_file, json_file = save_processed_data(df)

    # --------------------------------------------------
    # 5. DISTRIBUTION STATISTICS
    # --------------------------------------------------

    severity_distribution = (
        df["project_severity"]
        .value_counts()
        .to_dict()
    )

    type_distribution = (
        df["indicator_type"]
        .value_counts()
        .to_dict()
    )

    # --------------------------------------------------
    # 6. GENERATE REPORT
    # --------------------------------------------------

    processing_time = pd.Timestamp.now(tz="UTC")

    report_file = (
        PROCESSED_DIR /
        f"etl_report_{processing_time.strftime('%Y%m%d_%H%M%S_%f')}.json"
    )

    report = {

        "raw_file": raw_file.name,

        "csv_file": str(csv_file),

        "json_file": str(json_file),

        "report_file": str(report_file),

        "processing_time_utc": processing_time.isoformat(),

        "statistics": summary,

        "severity_distribution": severity_distribution,

        "indicator_type_distribution": type_distribution

    }

    with open(report_file, "w", encoding="utf-8") as file:

        json.dump(
            report,
            file,
            indent=4
        )

    # --------------------------------------------------
    # 7. DISPLAY REPORT
    # --------------------------------------------------

    logger.success("ETL pipeline completed.")

    logger.info(f"Extracted: {summary['extracted']}")

    logger.info(f"Valid: {summary['valid']}")

    logger.info(f"Invalid: {summary['invalid']}")

    logger.info(f"Duplicates: {summary['duplicates']}")

    logger.info(f"Final records: {summary['final']}")

    logger.info(
        f"Type distribution: {type_distribution}"
    )

    logger.info(
        f"Severity distribution: {severity_distribution}"
    )

    logger.success(f"CSV saved: {csv_file}")

    logger.success(f"JSON saved: {json_file}")

    logger.success(f"Report saved: {report_file}")

    return df, report


# --------------------------------------------------
# 8. MAIN
# --------------------------------------------------

if __name__ == "__main__":
    run_etl()

