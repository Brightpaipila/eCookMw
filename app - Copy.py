
import streamlit as st
import pandas as pd

# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="RECAPO Sales Intelligence Platform",
    page_icon="📊",
    layout="wide"
)

# --------------------------------------------------
# HEADER
# --------------------------------------------------

st.title("RECAPO Sales Intelligence Platform")

st.markdown(
    """
    Welcome to the RECAPO Sales Intelligence Platform.

    A centralised platform for sales analytics,
    company benchmarking and data quality monitoring.
    """
)

st.divider()

# --------------------------------------------------
# REQUIRED COLUMNS
# --------------------------------------------------

REQUIRED_COLUMNS = [
    "Record_ID",
    "Name",
    "Phone_Number",
    "LMD/Dealer",
    "Agent/DSA",
    "eCook ID",
    "Handover Date"
]

# --------------------------------------------------
# FILE UPLOAD
# --------------------------------------------------

st.subheader("Upload Sales Dataset")

uploaded_file = st.file_uploader(
    "Upload your Google Sheets Excel export",
    type=["xlsx"]
)

if uploaded_file is not None:

    try:
        df = pd.read_excel(
            uploaded_file,
            dtype={
                "Record_ID": "string",
                "Phone_Number": "string",
                "eCook ID": "string"
            }
        )

        # Clean column names
        df.columns = df.columns.astype(str).str.strip()

        # Check required columns
        missing_columns = [
            col for col in REQUIRED_COLUMNS
            if col not in df.columns
        ]

        if missing_columns:

            st.error(
                "The uploaded file is missing required columns: "
                + ", ".join(missing_columns)
            )

        else:

            # --------------------------------------------------
            # DATA CLEANING
            # --------------------------------------------------

            df = df.copy()

            for col in ["LMD/Dealer", "Agent/DSA"]:
                df[col] = (
                    df[col]
                    .astype("string")
                    .str.strip()
                )

            # Preserve original dates for validation
            raw_dates = df["Handover Date"].copy()

            blank_dates = (
                raw_dates.isna()
                | raw_dates.astype("string").str.strip().eq("")
            )

            parsed_dates = pd.to_datetime(
                raw_dates,
                errors="coerce",
                dayfirst=True
            )

            df["Handover Date"] = parsed_dates

            # Classify sales
            df["Sales Status"] = "Date Needs Review"

            df.loc[
                blank_dates,
                "Sales Status"
            ] = "Approved - Pending Sale"

            df.loc[
                ~blank_dates & parsed_dates.notna(),
                "Sales Status"
            ] = "Sold"

            # --------------------------------------------------
            # SUMMARY METRICS
            # --------------------------------------------------

            total_records = len(df)

            sold = (
                df["Sales Status"] == "Sold"
            ).sum()

            pending = (
                df["Sales Status"] == "Approved - Pending Sale"
            ).sum()

            date_review = (
                df["Sales Status"] == "Date Needs Review"
            ).sum()

            conversion = (
                sold / total_records * 100
                if total_records > 0
                else 0
            )

            # --------------------------------------------------
            # DASHBOARD METRICS
            # --------------------------------------------------

            st.subheader("Dataset Overview")

            col1, col2, col3, col4 = st.columns(4)

            col1.metric(
                "Total Records",
                f"{total_records:,}"
            )

            col2.metric(
                "Sold",
                f"{sold:,}"
            )

            col3.metric(
                "Pending Sales",
                f"{pending:,}"
            )

            col4.metric(
                "Sales Conversion",
                f"{conversion:.2f}%"
            )

            if date_review > 0:
                st.warning(
                    f"{date_review:,} records have invalid "
                    "nonblank handover dates and need review."
                )

            # --------------------------------------------------
            # COMPANY ANALYSIS
            # --------------------------------------------------

            st.divider()
            st.subheader("Company Performance")

            company_summary = (
                df.groupby("LMD/Dealer", dropna=False)
                .agg(
                    Total_Records=("Record_ID", "size"),
                    Sold=("Sales Status",
                          lambda x: (x == "Sold").sum()),
                    Pending=("Sales Status",
                             lambda x: (
                                 x == "Approved - Pending Sale"
                             ).sum()),
                    Date_Review=("Sales Status",
                                 lambda x: (
                                     x == "Date Needs Review"
                                 ).sum())
                )
                .reset_index()
            )

            company_summary["Conversion_Rate"] = (
                company_summary["Sold"]
                / company_summary["Total_Records"]
                * 100
            )

            st.dataframe(
                company_summary,
                use_container_width=True,
                hide_index=True
            )

            # --------------------------------------------------
            # DATA QUALITY
            # --------------------------------------------------

            st.divider()
            st.subheader("Data Quality Checks")

            record_duplicates = (
                df["Record_ID"].duplicated(keep=False).sum()
            )

            ecook_duplicates = (
                df["eCook ID"].duplicated(keep=False).sum()
            )

            missing_records = df["Record_ID"].isna().sum()

            missing_companies = (
                df["LMD/Dealer"].isna()
                | df["LMD/Dealer"].eq("")
            ).sum()

            missing_agents = (
                df["Agent/DSA"].isna()
                | df["Agent/DSA"].eq("")
            ).sum()

            quality_col1, quality_col2, quality_col3 = (
                st.columns(3)
            )

            quality_col1.metric(
                "Duplicate Record IDs",
                f"{record_duplicates:,}"
            )

            quality_col2.metric(
                "Duplicate eCook IDs",
                f"{ecook_duplicates:,}"
            )

            quality_col3.metric(
                "Missing Record IDs",
                f"{missing_records:,}"
            )

            st.write(
                "Missing company values:",
                missing_companies
            )

            st.write(
                "Missing agent values:",
                missing_agents
            )

            # --------------------------------------------------
            # AGENT PERFORMANCE
            # --------------------------------------------------

            st.divider()
            st.subheader("Agent Performance")

            agent_summary = (
                df.groupby(
                    ["LMD/Dealer", "Agent/DSA"],
                    dropna=False
                )
                .agg(
                    Total_Records=("Record_ID", "size"),
                    Sold=("Sales Status",
                          lambda x: (x == "Sold").sum()),
                    Pending=("Sales Status",
                             lambda x: (
                                 x == "Approved - Pending Sale"
                             ).sum())
                )
                .reset_index()
            )

            st.dataframe(
                agent_summary,
                use_container_width=True,
                hide_index=True
            )

            # --------------------------------------------------
            # SAFE DATA PREVIEW
            # --------------------------------------------------

            st.divider()
            st.subheader("Dataset Preview")

            safe_columns = [
                "Record_ID",
                "LMD/Dealer",
                "Agent/DSA",
                "eCook ID",
                "Handover Date",
                "Sales Status"
            ]

            st.dataframe(
                df[safe_columns].head(20),
                use_container_width=True,
                hide_index=True
            )

            st.success(
                "Dataset successfully uploaded and analysed."
            )

    except Exception as error:

        st.error(
            f"Unable to process the uploaded file: {error}"
        )

else:

    st.info(
        "Upload an Excel export to begin analysing sales data."
    )

    st.caption(
        "Supported format: .xlsx"
    )
