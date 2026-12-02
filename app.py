
import colorsys
import io
import streamlit as st
import pandas as pd
import altair as alt

from googleapiclient.http import MediaIoBaseDownload
from config.settings import DRIVE_FOLDER_ID
from src.drive_connector import get_drive_service


def render_labeled_bar_chart(
    data,
    category_column,
    value_column,
    horizontal=False,
    is_percentage=False,
    value_title=None,
    category_color_map=None,
):
    chart_data = data[[category_column, value_column]].copy()
    chart_data[value_column] = pd.to_numeric(
        chart_data[value_column],
        errors="coerce",
    ).fillna(0)
    chart_data["_Label"] = chart_data[value_column].map(
        lambda value: (
            f"{value:.1f}%"
            if is_percentage
            else f"{value:,.0f}"
        )
    )

    category_colors = [
        "#4C78A8",
        "#F58518",
        "#54A24B",
        "#E45756",
        "#72B7B2",
        "#B279A2",
        "#FF9DA6",
        "#9D755D",
        "#BAB0AC",
        "#4E79A7",
    ]
    color_scale = (
        alt.Scale(
            domain=list(category_color_map),
            range=list(category_color_map.values()),
        )
        if category_color_map
        else alt.Scale(range=category_colors)
    )
    color = alt.Color(
        f"{category_column}:N",
        scale=color_scale,
        legend=None,
    )

    if horizontal:
        bar = alt.Chart(chart_data).mark_bar(
            cornerRadiusTopRight=4,
            cornerRadiusBottomRight=4,
        ).encode(
            x=alt.X(
                f"{value_column}:Q",
                title=value_title or value_column,
            ),
            y=alt.Y(
                f"{category_column}:N",
                sort=None,
                title=None,
            ),
            color=color,
            tooltip=[
                alt.Tooltip(f"{category_column}:N"),
                alt.Tooltip(
                    f"{value_column}:Q",
                    title=value_title or value_column,
                    format=".1f" if is_percentage else ",",
                ),
            ],
        )
        labels = alt.Chart(chart_data).mark_text(
            align="left",
            baseline="middle",
            dx=5,
            fontSize=12,
            fontWeight="bold",
        ).encode(
            x=alt.X(f"{value_column}:Q"),
            y=alt.Y(f"{category_column}:N", sort=None),
            text=alt.Text("_Label:N"),
        )
        height = max(300, len(chart_data) * 30)
    else:
        bar = alt.Chart(chart_data).mark_bar(
            cornerRadiusTopLeft=4,
            cornerRadiusTopRight=4,
        ).encode(
            x=alt.X(
                f"{category_column}:N",
                sort=None,
                title=None,
                axis=alt.Axis(labelAngle=-35),
            ),
            y=alt.Y(
                f"{value_column}:Q",
                title=value_title or value_column,
            ),
            color=color,
            tooltip=[
                alt.Tooltip(f"{category_column}:N"),
                alt.Tooltip(
                    f"{value_column}:Q",
                    title=value_title or value_column,
                    format=".1f" if is_percentage else ",",
                ),
            ],
        )
        labels = alt.Chart(chart_data).mark_text(
            align="center",
            baseline="bottom",
            dy=-6,
            fontSize=12,
            fontWeight="bold",
        ).encode(
            x=alt.X(f"{category_column}:N", sort=None),
            y=alt.Y(f"{value_column}:Q"),
            text=alt.Text("_Label:N"),
        )
        height = 320

    chart = (bar + labels).properties(height=height)
    st.altair_chart(chart, width="stretch")


def build_lmd_color_map(lmd_names):
    palette = [
        "#4E79A7",
        "#E15759",
        "#59A14F",
        "#B07AA1",
        "#F28E2B",
        "#76B7B2",
        "#9C755F",
        "#FF9DA7",
        "#79706E",
        "#86BCB6",
        "#D37295",
        "#8CD17D",
    ]
    names = sorted({str(name) for name in lmd_names})
    colors = {}

    recapo_name = next(
        (name for name in names if name.casefold() == "recapo"),
        None,
    )
    if recapo_name is not None:
        colors[recapo_name] = "#F2C744"

    remaining_names = [name for name in names if name != recapo_name]
    for index, name in enumerate(remaining_names):
        if index < len(palette):
            colors[name] = palette[index]
        else:
            hue = (index * 0.618033988749895) % 1
            red, green, blue = colorsys.hls_to_rgb(hue, 0.52, 0.62)
            colors[name] = "#{:02X}{:02X}{:02X}".format(
                round(red * 255),
                round(green * 255),
                round(blue * 255),
            )

    return colors


# ============================================================
# 1. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="eCOOK INDUCTION SALES",
    page_icon=r"icons\ecook.jpg",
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
            lmd_color_map = build_lmd_color_map(
                company_summary["LMD/Dealer"]
            )

            st.dataframe(
                company_summary,
                width="stretch",
                hide_index=True
            )

            chart1, chart2 = st.columns(2)

            with chart1:

                st.markdown("**Sold Units by Company**")

                render_labeled_bar_chart(
                    company_summary,
                    "LMD/Dealer",
                    "Sold",
                    value_title="Sold Units",
                    category_color_map=lmd_color_map,
                )

            with chart2:

                st.markdown("**Company Conversion Rates**")

                render_labeled_bar_chart(
                    company_summary,
                    "LMD/Dealer",
                    "Conversion_Rate",
                    is_percentage=True,
                    value_title="Conversion Rate",
                    category_color_map=lmd_color_map,
                )

            lmd_record_summary = company_summary.sort_values(
                "Total_Records",
                ascending=False,
            ).reset_index(drop=True)
            if lmd_record_summary.empty:
                leading_lmd = "—"
                leading_lmd_records = 0
                leading_lmd_share = 0
            else:
                leading_lmd = str(
                    lmd_record_summary.iloc[0]["LMD/Dealer"]
                )
                leading_lmd_records = int(
                    lmd_record_summary.iloc[0]["Total_Records"]
                )
                leading_lmd_share = (
                    leading_lmd_records / total_records * 100
                    if total_records
                    else 0
                )

            with st.container(border=True):
                st.subheader("Record Distribution by LMD")
                st.caption(
                    "Compare each LMD's share of the active dataset."
                )

                metric_cols = st.columns(3)
                metric_cols[0].metric(
                    "LMDs represented",
                    f"{lmd_record_summary['LMD/Dealer'].nunique():,}",
                    border=True,
                )
                metric_cols[1].metric(
                    "Leading LMD",
                    leading_lmd,
                    f"{leading_lmd_share:.1f}% of records",
                    border=True,
                )
                metric_cols[2].metric(
                    "Records at leading LMD",
                    f"{leading_lmd_records:,}",
                    border=True,
                )

                if lmd_record_summary.empty:
                    st.info("No LMD record totals are available to chart.")
                else:
                    render_labeled_bar_chart(
                        lmd_record_summary,
                        "LMD/Dealer",
                        "Total_Records",
                        horizontal=True,
                        value_title="Total Records",
                        category_color_map=lmd_color_map,
                    )

                    st.caption(
                        f"{leading_lmd} has the most records "
                        f"({leading_lmd_share:.1f}% of the dataset)."
                    )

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

            duplicate_ecook_rows = df.loc[
                df["eCook ID"].notna()
                & df["eCook ID"].duplicated(keep=False),
                [
                    "eCook ID",
                    "Record_ID",
                    "Name",
                    "LMD/Dealer",
                    "Agent/DSA",
                    "Handover Date",
                ],
            ].sort_values("eCook ID")

            st.markdown("#### Duplicate eCook ID Preview")
            if duplicate_ecook_rows.empty:
                st.info("No duplicate eCook IDs were found.")
            else:
                st.caption(
                    f"Showing up to 10 of {len(duplicate_ecook_rows):,} "
                    "duplicate records."
                )
                st.dataframe(
                    duplicate_ecook_rows.head(10),
                    width="stretch",
                    hide_index=True,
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
                width="stretch",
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
                        render_labeled_bar_chart(
                            top_agent_chart,
                            "Agent_and_company",
                            "Units Sold",
                            horizontal=True,
                            value_title="Units Sold",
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
                    "Choose a month or all months, and a year, to preview "
                    "sales and download the matching records."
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
                month_options = [
                    "All",
                    *sorted(
                        month_source["Sale Month"]
                        .dropna()
                        .astype(int)
                        .unique()
                    ),
                ]

                if years and month_options:
                    month_company_options = sorted(
                        month_source["LMD/Dealer"].dropna().unique().tolist()
                    )
                    company_col, year_col, month_col = st.columns(3)
                    with company_col:
                        selected_month_company = st.selectbox(
                            "Company",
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
                            format_func=lambda value: (
                                value if value == "All" else month_names[value]
                            ),
                            key="agent_month_choice",
                        )

                    month_filter = month_source["Sale Year"].eq(selected_year)
                    if selected_month != "All":
                        month_filter &= month_source["Sale Month"].eq(
                            selected_month
                        )
                    monthly_sales = month_source.loc[month_filter].copy()
                    if selected_month_company != "All companies":
                        monthly_sales = monthly_sales.loc[
                            monthly_sales["LMD/Dealer"].eq(
                                selected_month_company
                            )
                        ]

                    if monthly_sales.empty:
                        st.info("No sales were recorded for the selected period.")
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
                        month_label = (
                            "All months"
                            if selected_month == "All"
                            else month_names[selected_month]
                        )
                        st.metric(
                            f"Sales in {month_label} {selected_year}",
                            f"{total_month_sales:,}",
                        )
                        render_labeled_bar_chart(
                            monthly_agent_counts.assign(
                                Agent_and_company=(
                                    monthly_agent_counts["Agent/DSA"]
                                    + " | "
                                    + monthly_agent_counts["LMD/Dealer"]
                                )
                            ),
                            "Agent_and_company",
                            "Sales",
                            horizontal=True,
                            value_title="Sales",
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
                        month_file_suffix = (
                            "all_months"
                            if selected_month == "All"
                            else f"{selected_month:02d}"
                        )
                        st.download_button(
                            "Download monthly sales report",
                            data=monthly_export.getvalue(),
                            file_name=(
                                f"sales_{selected_year}_"
                                f"{month_file_suffix}.xlsx"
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
