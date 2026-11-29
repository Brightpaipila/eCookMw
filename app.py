
import io
import streamlit as st
import pandas as pd

from googleapiclient.http import MediaIoBaseDownload
from config.settings import DRIVE_FOLDER_ID
from src.drive_connector import get_drive_service


# ============================================================
# 1. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="eCOOK INDUCTION SALES",
    page_icon= "icons\ecook.jpg",
    layout="wide"

)

st.title("eCOOK INDUCTION SALES")

st.markdown("""
Welcome to the eCOOK INDUCTION SALES Platform.

A centralised platform for sales analytics, company benchmarking
and data quality monitoring.
""")

st.divider()


# ============================================================
# 2. CONFIGURATION
# ============================================================

REQUIRED_COLUMNS = [
    "Record_ID",
    "Name",
    "Phone_Number",
    "LMD/Dealer",
    "Agent/DSA",
    "eCook ID",
    "Handover Date"
]

GOOGLE_SHEETS_MIME = "application/vnd.google-apps.spreadsheet"

EXCEL_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "spreadsheetml.sheet"
)

SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly"
]


# ============================================================
# 3. GOOGLE DRIVE CONNECTION
# ============================================================

@st.cache_resource
def connect_google_drive():
    return get_drive_service()


# ============================================================
# 4. GET GOOGLE DRIVE FILES
# ============================================================

def get_drive_files(service, folder_id):

    files = []
    page_token = None

    query = (
        f"'{folder_id}' in parents "
        "and trashed = false "
        "and ("
        "mimeType = 'application/vnd.google-apps.spreadsheet' "
        "or mimeType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' "
        "or mimeType = 'application/vnd.ms-excel' "
        "or mimeType = 'application/vnd.ms-excel.sheet.macroEnabled.12'"
        ")"
    )

    while True:

        response = service.files().list(
            q=query,
            spaces="drive",
            pageSize=100,
            orderBy="modifiedTime desc",
            pageToken=page_token,
            fields=(
                "nextPageToken,"
                "files(id,name,mimeType,modifiedTime,size)"
            ),
            supportsAllDrives=True,
            includeItemsFromAllDrives=True
        ).execute()

        files.extend(response.get("files", []))

        page_token = response.get("nextPageToken")

        if not page_token:
            break

    return files


# ============================================================
# 5. DOWNLOAD GOOGLE DRIVE FILE
# ============================================================

def download_drive_file(service, file):

    file_id = file["id"]
    mime_type = file["mimeType"]

    if mime_type == GOOGLE_SHEETS_MIME:

        request = service.files().export(
            fileId=file_id,
            mimeType=EXCEL_MIME
        )

        return request.execute()

    request = service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True
    )

    buffer = io.BytesIO()

    downloader = MediaIoBaseDownload(
        buffer,
        request
    )

    done = False

    while not done:

        _, done = downloader.next_chunk()

    return buffer.getvalue()


# ============================================================
# 6. PROCESS SALES DATASET
# ============================================================

def process_dataset(file_bytes):

    df = pd.read_excel(
        io.BytesIO(file_bytes),
        dtype={
            "Record_ID": "string",
            "Phone_Number": "string",
            "eCook ID": "string"
        }
    )

    df.columns = (
        df.columns.astype(str).str.strip()
    )

    missing_columns = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            "Missing required columns: "
            + ", ".join(missing_columns)
        )

    df = df.copy()

    # Clean text columns

    text_columns = [
        "Record_ID",
        "Name",
        "Phone_Number",
        "LMD/Dealer",
        "Agent/DSA",
        "eCook ID"
    ]

    for col in text_columns:

        df[col] = (
            df[col]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    # Process handover dates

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

    # Sales classification

    df["Sales Status"] = "Date Needs Review"

    df.loc[
        blank_dates,
        "Sales Status"
    ] = "Approved - Pending Sale"

    df.loc[
        ~blank_dates & parsed_dates.notna(),
        "Sales Status"
    ] = "Sold"

    return df


# ============================================================
# 7. DATA SOURCE
# ============================================================

st.subheader("Sales Data Source")

source = st.radio(
    "Choose your data source",
    ["Google Drive", "Manual Excel Upload"],
    horizontal=True
)

file_bytes = None
file_name = None


# ------------------------------------------------------------
# GOOGLE DRIVE
# ------------------------------------------------------------

if source == "Google Drive":

    try:

        service = connect_google_drive()

        folder_id = DRIVE_FOLDER_ID
        try:
            folder_id = st.secrets["google_drive"]["folder_id"]
        except (KeyError, TypeError):
            pass

        if st.button("🔄 Refresh Google Drive"):

            st.cache_data.clear()

            st.session_state.pop(
                "loaded_drive_data", None
            )

            st.session_state.pop(
                "loaded_drive_name", None
            )

            st.rerun()

        drive_files = get_drive_files(service, folder_id)

        if drive_files:

            st.success(
                f"{len(drive_files)} files found in Google Drive."
            )

            selected_file = st.selectbox(
                "Select your sales dataset",
                drive_files,
                format_func=lambda f: (
                    f"{f['name']} | "
                    f"{f.get('modifiedTime', '')[:10]}"
                )
            )

            if st.button(
                "Load Sales Dataset",
                type="primary"
            ):

                with st.spinner(
                    "Loading data from Google Drive..."
                ):

                    downloaded = download_drive_file(
                        service,
                        selected_file
                    )

                    st.session_state[
                        "loaded_drive_data"
                    ] = downloaded

                    st.session_state[
                        "loaded_drive_name"
                    ] = selected_file["name"]

            file_bytes = st.session_state.get(
                "loaded_drive_data"
            )

            file_name = st.session_state.get(
                "loaded_drive_name"
            )

        else:

            st.warning(
                "No supported Excel or Google Sheets files found."
            )

    except Exception as error:

        st.error(
            f"Google Drive error: {error}"
        )

        st.info(
            "Check your service account credentials, "
            "Drive API and folder permissions."
        )


# ------------------------------------------------------------
# MANUAL EXCEL UPLOAD
# ------------------------------------------------------------

elif source == "Manual Excel Upload":

    uploaded_file = st.file_uploader(
        "Upload your sales dataset",
        type=["xlsx", "xlsm", "xls"]
    )

    if uploaded_file:

        file_bytes = uploaded_file.getvalue()
        file_name = uploaded_file.name


# ============================================================
# 8. ANALYTICS DASHBOARD
# ============================================================

if file_bytes is not None:

    try:

        df = process_dataset(file_bytes)

        st.divider()

        st.caption(
            f"Active dataset: {file_name}"
        )

        dashboard_tab, agent_tab = st.tabs(["Dashboard", "Agent Performance"])

        with dashboard_tab:
            # ====================================================
            # SUMMARY METRICS
            # ====================================================

            total_records = len(df)

            sold = (
                df["Sales Status"] == "Sold"
            ).sum()

            pending = (
                df["Sales Status"]
                == "Approved - Pending Sale"
            ).sum()

            conversion = (
                sold / total_records * 100
                if total_records > 0 else 0
            )

            st.subheader("Dataset Overview")

            c1, c2, c3, c4 = st.columns(4)

            c1.metric(
                "Total Records",
                f"{total_records:,}"
            )

            c2.metric(
                "Sold",
                f"{sold:,}"
            )

            c3.metric(
                "Pending Sales",
                f"{pending:,}"
            )

            c4.metric(
                "Sales Conversion",
                f"{conversion:.2f}%"
            )

            # ====================================================
            # COMPANY BENCHMARKING
            # ====================================================

            st.divider()

            st.subheader("Company Benchmarking")

            company_summary = (
                df.groupby(
                    "LMD/Dealer",
                    dropna=False
                )
                .agg(
                    Total_Records=("Record_ID", "size"),

                    Sold=(
                        "Sales Status",
                        lambda x: (x == "Sold").sum()
                    ),

                    Pending=(
                        "Sales Status",
                        lambda x: (
                            x == "Approved - Pending Sale"
                        ).sum()
                    ),

                )
                .reset_index()
            )

            company_summary["LMD/Dealer"] = (
                company_summary["LMD/Dealer"]
                .fillna("Unassigned")
            )

            company_summary["Conversion_Rate"] = (
                company_summary["Sold"]
                / company_summary["Total_Records"]
                * 100
            )

            company_summary = company_summary.sort_values(
                "Sold",
                ascending=False
            )

            st.dataframe(
                company_summary,
                use_container_width=True,
                hide_index=True
            )

            chart1, chart2 = st.columns(2)

            with chart1:

                st.markdown("**Sold Units by Company**")

                st.bar_chart(
                    company_summary.set_index(
                        "LMD/Dealer"
                    )["Sold"]
                )

            with chart2:

                st.markdown("**Company Conversion Rates**")

                st.bar_chart(
                    company_summary.set_index(
                        "LMD/Dealer"
                    )["Conversion_Rate"]
                )

            # ====================================================
            # AGENT PERFORMANCE
            # ====================================================

            st.divider()

            st.subheader("Agent Performance")

            agent_summary = (
                df.groupby(
                    ["LMD/Dealer", "Agent/DSA"],
                    dropna=False
                )
                .agg(
                    Total_Records=("Record_ID", "size"),

                    Sold=(
                        "Sales Status",
                        lambda x: (x == "Sold").sum()
                    ),

                    Pending=(
                        "Sales Status",
                        lambda x: (
                            x == "Approved - Pending Sale"
                        ).sum()
                    )
                )
                .reset_index()
            )

            agent_summary["Conversion_Rate"] = (
                agent_summary["Sold"]
                / agent_summary["Total_Records"]
                * 100
            )

            agent_summary = agent_summary.sort_values(
                "Sold",
                ascending=False
            )

            st.dataframe(
                agent_summary,
                use_container_width=True,
                hide_index=True
            )

            # ====================================================
            # DATA QUALITY
            # ====================================================

            st.divider()

            st.subheader("Data Quality Monitoring")

            def duplicate_count(series):

                valid = series.dropna()

                return valid.duplicated(
                    keep=False
                ).sum()

            record_duplicates = duplicate_count(
                df["Record_ID"]
            )

            ecook_duplicates = duplicate_count(
                df["eCook ID"]
            )

            missing_records = (
                df["Record_ID"].isna().sum()
            )

            missing_companies = (
                df["LMD/Dealer"].isna().sum()
            )

            missing_agents = (
                df["Agent/DSA"].isna().sum()
            )

            q1, q2, q3, q4, q5 = st.columns(5)

            q1.metric(
                "Duplicate Record IDs",
                f"{record_duplicates:,}"
            )

            q2.metric(
                "Duplicate eCook IDs",
                f"{ecook_duplicates:,}"
            )

            q3.metric(
                "Missing Record IDs",
                f"{missing_records:,}"
            )

            q4.metric(
                "Missing Companies",
                f"{missing_companies:,}"
            )

            q5.metric(
                "Missing Agents",
                f"{missing_agents:,}"
            )

            # ====================================================
            # SALES TREND
            # ====================================================

            st.divider()

            st.subheader("Sales Trend Analysis")

            sold_data = df[
                df["Sales Status"] == "Sold"
            ].copy()

            if not sold_data.empty:

                sold_data["Month"] = (
                    sold_data["Handover Date"]
                    .dt.to_period("M")
                    .astype(str)
                )

                monthly_sales = (
                    sold_data.groupby("Month")
                    .size()
                    .reset_index(name="Sold")
                )

                st.line_chart(
                    monthly_sales.set_index("Month")
                )

            else:

                st.info(
                    "No sold records available for trend analysis."
                )

            # ====================================================
            # FILTERS
            # ====================================================

            st.divider()

            st.subheader("Explore Dataset")

            filter1, filter2 = st.columns(2)

            companies = sorted(
                df["LMD/Dealer"]
                .dropna()
                .unique()
                .tolist()
            )

            with filter1:

                selected_companies = st.multiselect(
                    "Filter by Company",
                    companies,
                    default=companies
                )

            filtered_df = df[
                df["LMD/Dealer"].isin(
                    selected_companies
                )
            ]

            agents = sorted(
                filtered_df["Agent/DSA"]
                .dropna()
                .unique()
                .tolist()
            )

            with filter2:

                selected_agents = st.multiselect(
                    "Filter by Agent",
                    agents,
                    default=agents
                )

            filtered_df = filtered_df[
                filtered_df["Agent/DSA"].isin(
                    selected_agents
                )
            ]

            st.write(
                f"Showing {len(filtered_df):,} records."
            )

            safe_columns = [
                "Record_ID",
                "LMD/Dealer",
                "Agent/DSA",
                "eCook ID",
                "Handover Date",
                "Sales Status"
            ]

            st.dataframe(
                filtered_df[safe_columns],
                use_container_width=True,
                hide_index=True
            )

            # ====================================================
            # EXPORT REPORT
            # ====================================================

            st.divider()

            st.subheader("Download Analytics Report")

            export_buffer = io.BytesIO()

            with pd.ExcelWriter(
                export_buffer,
                engine="openpyxl"
            ) as writer:

                company_summary.to_excel(
                    writer,
                    sheet_name="Company Performance",
                    index=False
                )

                agent_summary.to_excel(
                    writer,
                    sheet_name="Agent Performance",
                    index=False
                )

                df[safe_columns].to_excel(
                    writer,
                    sheet_name="Sales Records",
                    index=False
                )

            st.download_button(
                "📥 Download Excel Report",
                data=export_buffer.getvalue(),
                file_name="eCOOK_Sales_Analytics.xlsx",
                mime=EXCEL_MIME
            )

            st.success(
                "Sales dataset successfully analysed."
            )

        # ====================================================
        # AGENT PERFORMANCE TAB
        # ====================================================

        with agent_tab:
            st.subheader("Agent performance and daily sales")
            st.caption(
                "Sales are counted from valid Handover Dates. "
                "Use the filters to compare agents across dealers / bodies."
            )

            sold_agent_data = df.loc[
                df["Sales Status"].eq("Sold")
                & df["Agent/DSA"].notna()
                & df["LMD/Dealer"].notna()
            ].copy()

            if sold_agent_data.empty:
                st.info(
                    "No sold records with both an assigned agent and company "
                    "are available in this dataset."
                )
            else:
                agent_filter_col, company_filter_col = st.columns(2)
                available_companies = sorted(
                    sold_agent_data["LMD/Dealer"].dropna().unique().tolist()
                )
                with company_filter_col:
                    selected_agent_companies = st.multiselect(
                        "Companies",
                        available_companies,
                        default=available_companies,
                        key="agent_performance_companies",
                    )

                company_filtered_sales = sold_agent_data.loc[
                    sold_agent_data["LMD/Dealer"].isin(selected_agent_companies)
                ]
                available_agents = sorted(
                    company_filtered_sales["Agent/DSA"].dropna().unique().tolist()
                )
                with agent_filter_col:
                    selected_performance_agents = st.multiselect(
                        "Agents",
                        available_agents,
                        default=available_agents,
                        key="agent_performance_agents",
                    )

                filtered_agent_sales = company_filtered_sales.loc[
                    company_filtered_sales["Agent/DSA"].isin(
                        selected_performance_agents
                    )
                ].copy()

                if filtered_agent_sales.empty:
                    st.info("No sales match the selected filters.")
                else:
                    filtered_agent_sales["Sale Date"] = (
                        filtered_agent_sales["Handover Date"].dt.date
                    )
                    min_sale_date = filtered_agent_sales["Sale Date"].min()
                    max_sale_date = filtered_agent_sales["Sale Date"].max()
                    date_range = st.date_input(
                        "Sale date range",
                        value=(min_sale_date, max_sale_date),
                        min_value=min_sale_date,
                        max_value=max_sale_date,
                        key="agent_performance_dates",
                    )

                    if len(date_range) == 2:
                        start_date, end_date = date_range
                        filtered_agent_sales = filtered_agent_sales.loc[
                            filtered_agent_sales["Sale Date"].between(
                                start_date, end_date
                            )
                        ]

                    if filtered_agent_sales.empty:
                        st.info("No sales occurred in the selected date range.")
                    else:
                        agent_totals = (
                            filtered_agent_sales.groupby(
                                ["LMD/Dealer", "Agent/DSA"], dropna=False
                            )
                            .size()
                            .reset_index(name="Units Sold")
                            .sort_values("Units Sold", ascending=False)
                        )
                        daily_agent_sales = (
                            filtered_agent_sales.groupby(
                                ["Sale Date", "LMD/Dealer", "Agent/DSA"],
                                dropna=False,
                            )
                            .size()
                            .reset_index(name="Units Sold")
                            .sort_values("Sale Date")
                        )

                        total_sold = len(filtered_agent_sales)
                        active_agents = filtered_agent_sales["Agent/DSA"].nunique()
                        represented_companies = filtered_agent_sales[
                            "LMD/Dealer"
                        ].nunique()
                        metric_cols = st.columns(3)
                        metric_cols[0].metric("Units sold", f"{total_sold:,}")
                        metric_cols[1].metric("Active agents", f"{active_agents:,}")
                        metric_cols[2].metric(
                            "Companies", f"{represented_companies:,}"
                        )

                        st.markdown("**Daily sales by agent and company**")
                        st.dataframe(
                            daily_agent_sales,
                            width="stretch",
                            hide_index=True,
                            column_config={
                                "Sale Date": st.column_config.DateColumn(
                                    "Sale date", format="DD MMM YYYY"
                                ),
                                "Units Sold": st.column_config.NumberColumn(
                                    "Units sold", format="%d"
                                ),
                            },
                        )

                        st.markdown("**Agent totals**")
                        st.dataframe(
                            agent_totals,
                            width="stretch",
                            hide_index=True,
                            column_config={
                                "Units Sold": st.column_config.NumberColumn(
                                    "Units sold", format="%d"
                                ),
                            },
                        )

                        st.markdown("**Units sold by agent**")
                        agent_chart_data = agent_totals.assign(
                            Agent_and_company=(
                                agent_totals["Agent/DSA"]
                                + " | "
                                + agent_totals["LMD/Dealer"]
                            )
                        )
                        top_agent_chart = agent_chart_data.head(10).sort_values(
                            "Units Sold", ascending=True
                        )
                        st.caption("Top 10 agents for the selected companies")
                        st.bar_chart(
                            top_agent_chart.set_index("Agent_and_company")[
                                "Units Sold"
                            ],
                            horizontal=True,
                        )

                        chart_data = daily_agent_sales.assign(
                            Agent=daily_agent_sales["Agent/DSA"]
                            + " · "
                            + daily_agent_sales["LMD/Dealer"]
                        ).pivot_table(
                            index="Sale Date",
                            columns="Agent",
                            values="Units Sold",
                            aggfunc="sum",
                            fill_value=0,
                        )
                        st.markdown("**Daily sales trend**")
                        st.line_chart(chart_data)

                st.divider()
                st.markdown("### Monthly sales explorer")
                st.caption(
                    "Choose a month and year to preview sales and download "
                    "the matching records."
                )

                month_source = sold_agent_data.copy()
                month_source["Sale Month"] = month_source[
                    "Handover Date"
                ].dt.month
                month_source["Sale Year"] = month_source[
                    "Handover Date"
                ].dt.year
                years = sorted(
                    month_source["Sale Year"].dropna().astype(int).unique()
                )
                month_names = {
                    month: pd.Timestamp(2000, month, 1).strftime("%B")
                    for month in range(1, 13)
                }
                month_options = sorted(
                    month_source["Sale Month"].dropna().astype(int).unique()
                )

                if years and month_options:
                    month_company_options = sorted(
                        month_source["LMD/Dealer"].dropna().unique().tolist()
                    )
                    company_col, year_col, month_col = st.columns(3)
                    with company_col:
                        selected_month_company = st.selectbox(
                            "Company / body",
                            ["All companies", *month_company_options],
                            key="agent_month_company",
                        )
                    with year_col:
                        selected_year = st.selectbox(
                            "Year",
                            years,
                            index=len(years) - 1,
                            key="agent_month_year",
                        )
                    with month_col:
                        selected_month = st.selectbox(
                            "Month",
                            month_options,
                            format_func=lambda value: month_names[value],
                            key="agent_month_choice",
                        )

                    monthly_sales = month_source.loc[
                        month_source["Sale Year"].eq(selected_year)
                        & month_source["Sale Month"].eq(selected_month)
                    ].copy()
                    if selected_month_company != "All companies":
                        monthly_sales = monthly_sales.loc[
                            monthly_sales["LMD/Dealer"].eq(
                                selected_month_company
                            )
                        ]

                    if monthly_sales.empty:
                        st.info("No sales were recorded for that month.")
                    else:
                        monthly_agent_counts = (
                            monthly_sales.groupby(
                                ["LMD/Dealer", "Agent/DSA"], dropna=False
                            )
                            .size()
                            .reset_index(name="Sales")
                            .sort_values("Sales", ascending=False)
                        )
                        total_month_sales = len(monthly_sales)
                        st.metric(
                            f"Sales in {month_names[selected_month]} {selected_year}",
                            f"{total_month_sales:,}",
                        )
                        st.bar_chart(
                            monthly_agent_counts.assign(
                                Agent_and_company=(
                                    monthly_agent_counts["Agent/DSA"]
                                    + " | "
                                    + monthly_agent_counts["LMD/Dealer"]
                                )
                            ).set_index("Agent_and_company")["Sales"],
                            horizontal=True,
                        )

                        preview_columns = [
                            column
                            for column in [
                                "Record_ID",
                                "Name",
                                "LMD/Dealer",
                                "Agent/DSA",
                                "eCook ID",
                                "Handover Date",
                            ]
                            if column in monthly_sales.columns
                        ]
                        st.markdown("**Monthly sales records**")
                        st.dataframe(
                            monthly_sales[preview_columns],
                            width="stretch",
                            hide_index=True,
                        )

                        monthly_export = io.BytesIO()
                        with pd.ExcelWriter(
                            monthly_export, engine="openpyxl"
                        ) as writer:
                            monthly_sales[preview_columns].to_excel(
                                writer,
                                sheet_name="Monthly Sales",
                                index=False,
                            )
                            monthly_agent_counts.to_excel(
                                writer,
                                sheet_name="Agent Totals",
                                index=False,
                            )
                        st.download_button(
                            "Download monthly sales report",
                            data=monthly_export.getvalue(),
                            file_name=(
                                f"sales_{selected_year}_"
                                f"{selected_month:02d}.xlsx"
                            ),
                            mime=EXCEL_MIME,
                            key="download_agent_month_report",
                        )

    except Exception as error:

        st.error(
            f"Unable to process dataset: {error}"
        )

else:

    st.info(
        "Connect to Google Drive and load a dataset "
        "or upload an Excel file manually."
    )
