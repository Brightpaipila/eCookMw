
import pandas as pd
import re


REQUIRED_COLUMNS = [
    "Record_ID",
    "Name",
    "Phone_Number",
    "LMD/Dealer",
    "Agent/DSA",
    "eCook ID",
    "Handover Date",
]


def standardise_columns(df):
    """Standardise column headers."""

    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )

    return df


def clean_text(value):
    """Clean text without changing missing values."""

    if pd.isna(value):
        return pd.NA

    value = str(value).strip()

    if value.lower() in ["", "nan", "none", "null"]:
        return pd.NA

    return value


def process_sales_data(df):
    """Clean and prepare sales data for analytics."""

    df = df.copy()
    df = standardise_columns(df)

    # Clean text fields
    text_columns = [
        "Record_ID",
        "Name",
        "Phone_Number",
        "LMD/Dealer",
        "Agent/DSA",
        "eCook ID",
    ]

    for column in text_columns:
        if column in df.columns:
            df[column] = df[column].apply(clean_text).astype("string")

    # Check required columns
    missing_columns = [
        column for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    # Preserve original date values for validation
    raw_dates = df["Handover Date"].copy()

    blank_dates = (
        raw_dates.isna()
        | raw_dates.astype("string").str.strip().eq("").fillna(False)
    )

    parsed_dates = pd.to_datetime(
        raw_dates,
        errors="coerce",
        dayfirst=True,
    )

    # Sales classification
    df["Handover Date"] = parsed_dates

    df["Sales Status"] = "Date Needs Review"

    df.loc[
        blank_dates,
        "Sales Status"
    ] = "Approved - Pending Sale"

    df.loc[
        ~blank_dates & parsed_dates.notna(),
        "Sales Status"
    ] = "Sold"

    # Data quality flags
    df["Missing Record ID"] = df["Record_ID"].isna()
    df["Missing eCook ID"] = df["eCook ID"].isna()
    df["Missing Company"] = df["LMD/Dealer"].isna()
    df["Missing Agent"] = df["Agent/DSA"].isna()

    df["Duplicate Record ID"] = (
        df["Record_ID"].notna()
        & df["Record_ID"].duplicated(keep=False)
    )

    df["Duplicate eCook ID"] = (
        df["eCook ID"].notna()
        & df["eCook ID"].duplicated(keep=False)
    )

    return df


def generate_sales_summary(df):
    """Generate overall sales KPIs."""

    total_records = len(df)

    sold = (df["Sales Status"] == "Sold").sum()

    pending = (
        df["Sales Status"] == "Approved - Pending Sale"
    ).sum()

    review = (
        df["Sales Status"] == "Date Needs Review"
    ).sum()

    conversion = (
        (sold / (sold + pending)) * 100
        if (sold + pending) > 0
        else 0
    )

    return {
        "Total Records": total_records,
        "Sold": int(sold),
        "Pending Sale": int(pending),
        "Date Needs Review": int(review),
        "Conversion Rate": round(conversion, 2),
    }


def company_performance(df):
    """Summarise sales performance by company."""

    summary = (
        df.groupby("LMD/Dealer", dropna=False)
        .agg(
            Total_Records=("Record_ID", "size"),
            Sold=("Sales Status", lambda x: (x == "Sold").sum()),
            Pending=(
                "Sales Status",
                lambda x: (x == "Approved - Pending Sale").sum(),
            ),
        )
        .reset_index()
    )

    denominator = summary["Sold"] + summary["Pending"]

    summary["Conversion_Rate"] = (
        summary["Sold"].div(denominator.where(denominator != 0))
        .mul(100)
        .round(2)
        .fillna(0)
    )

    return summary.sort_values(
        "Sold",
        ascending=False,
    )
