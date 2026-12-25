
import pandas as pd

from sqlalchemy import select

from database.connection import SessionLocal
from database.models import Pulse, Indicator, PulseIndicator
from config.settings import PROCESSED_DIR


# ==========================================================
# 1. HELPER FUNCTIONS
# ==========================================================

def clean_value(value):
    """Convert Pandas missing values into Python None."""

    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    return value


def clean_datetime(value):
    """Convert Pandas timestamps into Python datetime objects."""

    value = clean_value(value)

    if value is None:
        return None

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    return value


def clean_text(value, default=""):
    """Safely convert a value into text."""

    value = clean_value(value)

    if value is None:
        return default

    return str(value).strip()


# ==========================================================
# 2. LOAD PROCESSED CSV
# ==========================================================

def load_data(csv_file=None):

    if csv_file is None:

        csv_files = sorted(
            PROCESSED_DIR.glob("processed_indicators_*.csv"),
            key=lambda file: file.stat().st_mtime,
            reverse=True
        )

        if not csv_files:
            raise FileNotFoundError(
                "No processed CSV files found."
            )

        csv_file = csv_files[0]

    print(f"Reading processed file: {csv_file}")

    df = pd.read_csv(csv_file)

    if df.empty:
        raise ValueError("Processed CSV is empty.")

    db = SessionLocal()

    # Statistics
    pulse_count = 0
    new_indicator_count = 0
    updated_indicator_count = 0
    relationship_count = 0

    # IDs to be published to RabbitMQ
    new_indicator_ids = []
    updated_indicator_ids = []

    try:

        # ==================================================
        # 3. PROCESS EACH INDICATOR
        # ==================================================

        for _, row in df.iterrows():

            # ----------------------------------------------
            # A. Extract pulse information
            # ----------------------------------------------

            otx_id = clean_value(row.get("pulse_id"))

            if otx_id is None:
                continue

            otx_id = str(otx_id)

            pulse_data = {
                "name": clean_text(
                    row.get("pulse_name"),
                    "Unknown"
                ),
                "description": clean_text(
                    row.get("description")
                ),
                "tags": clean_text(
                    row.get("tags")
                ),
                "adversary": clean_text(
                    row.get("adversary")
                ),
                "created_at": clean_datetime(
                    row.get("pulse_created")
                ),
                "modified_at": clean_datetime(
                    row.get("pulse_modified")
                )
            }

            # ----------------------------------------------
            # B. Find or insert pulse
            # ----------------------------------------------

            pulse = db.execute(
                select(Pulse).where(
                    Pulse.otx_id == otx_id
                )
            ).scalar_one_or_none()

            if pulse is None:

                pulse = Pulse(
                    otx_id=otx_id,
                    author_name=None,
                    **pulse_data
                )

                db.add(pulse)
                db.flush()

                pulse_count += 1

            else:

                # Update existing pulse metadata
                for field, value in pulse_data.items():

                    if value is not None:
                        setattr(pulse, field, value)

            # ----------------------------------------------
            # C. Extract indicator information
            # ----------------------------------------------

            indicator_value = clean_text(
                row.get("indicator")
            )

            indicator_type = clean_text(
                row.get("indicator_type")
            )

            severity = clean_text(
                row.get("project_severity")
            )

            confidence = clean_text(
                row.get("project_confidence")
            )

            first_seen = clean_datetime(
                row.get("indicator_created")
            )

            age_value = clean_value(
                row.get("indicator_age_days")
            )

            age_days = (
                int(age_value)
                if age_value is not None
                else None
            )

            if not indicator_value or not indicator_type:
                continue

            # ----------------------------------------------
            # D. Find existing indicator
            # ----------------------------------------------

            indicator = db.execute(
                select(Indicator).where(
                    Indicator.indicator_value == indicator_value
                )
            ).scalar_one_or_none()

            if indicator is None:

                # New indicator
                indicator = Indicator(
                    indicator_value=indicator_value,
                    indicator_type=indicator_type,
                    severity=severity,
                    confidence=confidence,
                    first_seen=first_seen,
                    age_days=age_days
                )

                db.add(indicator)
                db.flush()

                new_indicator_count += 1
                new_indicator_ids.append(indicator.id)

            else:

                # ------------------------------------------
                # E. Detect meaningful changes
                # ------------------------------------------

                changed = False

                new_values = {
                    "indicator_type": indicator_type,
                    "severity": severity,
                    "confidence": confidence
                }

                for field, new_value in new_values.items():

                    old_value = getattr(indicator, field)

                    if old_value != new_value:

                        setattr(
                            indicator,
                            field,
                            new_value
                        )

                        changed = True

                # Update age without treating its normal
                # daily progression as a new threat update.
                indicator.age_days = age_days

                # Fill first_seen if previously unavailable.
                if indicator.first_seen is None and first_seen:
                    indicator.first_seen = first_seen

                if changed:

                    updated_indicator_count += 1
                    updated_indicator_ids.append(
                        indicator.id
                    )

            # ----------------------------------------------
            # F. Insert pulse-indicator relationship
            # ----------------------------------------------

            relationship = db.execute(
                select(PulseIndicator.id).where(
                    PulseIndicator.pulse_id == pulse.id,
                    PulseIndicator.indicator_id == indicator.id
                )
            ).scalar_one_or_none()

            if relationship is None:

                db.add(
                    PulseIndicator(
                        pulse_id=pulse.id,
                        indicator_id=indicator.id
                    )
                )

                relationship_count += 1

        # ==================================================
        # 4. COMMIT DATABASE TRANSACTION
        # ==================================================

        db.commit()

        result = {
            "rows_processed": len(df),
            "new_pulses": pulse_count,
            "new_indicators": new_indicator_count,
            "updated_indicators": updated_indicator_count,
            "new_relationships": relationship_count,
            "new_indicator_ids": new_indicator_ids,
            "updated_indicator_ids": updated_indicator_ids
        }

        # ==================================================
        # 5. DISPLAY DATABASE REPORT
        # ==================================================

        print("\n========== DATABASE LOAD REPORT ==========")

        print(f"CSV file: {csv_file}")
        print(f"Rows processed: {len(df)}")
        print(f"New pulses: {pulse_count}")
        print(f"New indicators: {new_indicator_count}")
        print(f"Updated indicators: {updated_indicator_count}")
        print(f"New relationships: {relationship_count}")

        print(
            f"Indicators to publish: "
            f"{len(new_indicator_ids) + len(updated_indicator_ids)}"
        )

        print("Database loading completed successfully!")

        return result

    except Exception:

        db.rollback()

        print("Database loading failed. Transaction rolled back.")

        raise

    finally:

        db.close()


# ==========================================================
# 6. MAIN EXECUTION
# ==========================================================

if __name__ == "__main__":

    load_data()
