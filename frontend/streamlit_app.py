
import json
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="RELION", page_icon="🧭", layout="wide")
st.title("RELION")
st.caption("QA productivity and test intelligence")
api_url = st.sidebar.text_input("RELION API", "http://localhost:8000").rstrip("/")
ingestion_key = st.sidebar.text_input("GitHub ingestion key", type="password")
headers = {"X-RELION-GITHUB-INGESTION-KEY": ingestion_key} if ingestion_key else {}


def api_error(action: str, exc: Exception) -> None:
    st.error(f"{action}: {exc}")


upload_tab, history_tab, automation_tab, discovery_tab, benchmark_tab, test_data_tab = st.tabs(
    ["Ingest report", "Execution history", "Automation Studio", "Repository discovery", "Benchmark Lab", "Test Data Factory"]
)
with upload_tab:
    st.subheader("Report ingestion")
    st.write("Upload a JSON or JUnit XML report. Preview it, then persist the execution in MySQL.")
    uploaded = st.file_uploader("Choose a test report", type=["json", "xml"])
    upload_data_class = st.selectbox("Data classification", ["real", "synthetic", "benchmark"], help="Non-real classes require RELION_ALLOW_NON_REAL_INGESTION=true on the API. Environment is assigned by the API deployment configuration.")
    if uploaded:
        preview_col, save_col = st.columns(2)
        if preview_col.button("Preview report"):
            try:
                response = requests.post(
                    f"{api_url}/api/v1/ingestions/preview",
                    files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")},
                    timeout=30,
                )
                response.raise_for_status()
                st.session_state["relion_preview"] = response.json()["report"]
                st.session_state["relion_upload_bytes"] = uploaded.getvalue()
                st.session_state["relion_upload_name"] = uploaded.name
            except requests.RequestException as exc:
                api_error("Could not preview report", exc)
        report = st.session_state.get("relion_preview")
        if report and st.session_state.get("relion_upload_name") == uploaded.name:
            summary = report["summary"]
            metrics = st.columns(4)
            for column, label in zip(metrics, ["total", "passed", "failed", "skipped"]):
                column.metric(label.title(), summary[label])
            st.write(f"**Framework:** {report['framework']}  |  **Project:** {report['project']}")
            st.dataframe(report["tests"], use_container_width=True)
            if save_col.button("Save execution to RELION", type="primary"):
                try:
                    response = requests.post(
                        f"{api_url}/api/v1/ingestions",
                        files={"file": (uploaded.name, st.session_state["relion_upload_bytes"], uploaded.type or "application/octet-stream")},
                        data={"data_class": upload_data_class},
                        timeout=60,
                    )
                    response.raise_for_status()
                    result = response.json()
                    st.success(f"Execution {result['execution_id']} {result['status']}.")
                except requests.RequestException as exc:
                    api_error("Could not save execution", exc)
            with st.expander("Canonical report envelope"):
                st.json(report)
    else:
        st.info("Choose a JSON or JUnit XML report to begin.")

with history_tab:
    from datetime import date, timedelta

    import altair as alt
    import pandas as pd

    st.markdown(
        """
        <style>
        .quality-hero {
            padding: 1.25rem 1.4rem;
            border: 1px solid rgba(128,128,128,.22);
            border-radius: 16px;
            background: linear-gradient(120deg, rgba(35,87,130,.20), rgba(92,64,145,.12));
            margin-bottom: 1rem;
        }
        .quality-kicker {
            font-size: .76rem; letter-spacing: .12em; text-transform: uppercase;
            color: #8bb9e8; font-weight: 700;
        }
        .quality-hero h2 { margin: .25rem 0 .35rem 0; }
        .quality-hero p { margin: 0; opacity: .78; }
        </style>
        <div class="quality-hero">
          <div class="quality-kicker">RELION / INTELLIGENCE</div>
          <h2>Quality Lab</h2>
          <p>One view of automation health across projects, frameworks and executions.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    available_frameworks = ["selenium", "playwright", "cypress", "junit", "rest_assured"]
    try:
        framework_response = requests.get(
            f"{api_url}/api/v1/executions", params={"limit": 200, "offset": 0}, timeout=20
        )
        framework_response.raise_for_status()
        available_frameworks = sorted({
            str(item.get("framework", "unknown")).strip()
            for item in framework_response.json().get("items", [])
            if item.get("framework")
        }) or available_frameworks
    except requests.RequestException:
        pass

    with st.container(border=True):
        st.markdown("#### Explore your quality data")
        filter_cols = st.columns([1.2, 1, 1, 1, 1, 1, 1])
        project_filter = filter_cols[0].text_input("Project contains", placeholder="All projects", key="ql_project")
        framework_filter = filter_cols[1].selectbox(
            "Framework", ["All", *available_frameworks], key="ql_framework"
        )
        status_filter = filter_cols[2].selectbox(
            "Execution status", ["All", "passed", "failed", "unknown"], key="ql_status"
        )
        data_class_filter = filter_cols[3].selectbox("Data class", ["All", "real", "synthetic", "benchmark", "legacy_unclassified"], key="ql_data_class")
        environment_filter = filter_cols[4].selectbox("Environment", ["All", "development", "staging", "production", "unknown"], key="ql_environment")
        branch_filter = filter_cols[5].text_input("Branch", placeholder="All branches", key="ql_branch")
        days_filter = filter_cols[6].selectbox(
            "Time window", ["7 days", "30 days", "90 days", "All time"], index=3, key="ql_period"
        )
        load_col, reset_col = st.columns([1, 5])
        load_quality = load_col.button("↻  Refresh analytics", type="primary", use_container_width=True)
        reset_filters = reset_col.button("Clear filters", use_container_width=False)

    if reset_filters:
        for key in ("ql_project", "ql_branch"):
            st.session_state[key] = ""
        for key, value in (("ql_framework", "All"), ("ql_status", "All"), ("ql_data_class", "All"), ("ql_environment", "All"), ("ql_period", "All time")):
            st.session_state[key] = value
        st.rerun()

    period_days = {"7 days": 7, "30 days": 30, "90 days": 90}.get(days_filter)
    params = {}
    if project_filter.strip():
        params["project"] = project_filter.strip()
    if framework_filter != "All":
        params["framework"] = framework_filter
    if status_filter != "All":
        params["status"] = status_filter
    if branch_filter.strip():
        params["branch"] = branch_filter.strip()
    if data_class_filter != "All":
        params["data_class"] = data_class_filter
    if environment_filter != "All":
        params["environment"] = environment_filter
    if period_days:
        params["date_from"] = (date.today() - timedelta(days=period_days - 1)).isoformat()
        params["date_to"] = date.today().isoformat()

    if load_quality or "relion_quality_overview" not in st.session_state:
        try:
            overview_response = requests.get(
                f"{api_url}/api/v1/quality-lab/overview", params=params, timeout=30
            )
            overview_response.raise_for_status()
            executions_response = requests.get(
                f"{api_url}/api/v1/executions",
                params={**params, "limit": 100, "offset": 0},
                timeout=30,
            )
            executions_response.raise_for_status()
            st.session_state["relion_quality_overview"] = overview_response.json()
            st.session_state["relion_executions"] = executions_response.json()["items"]
            st.session_state["relion_execution_total"] = executions_response.json()["total"]
            st.session_state["relion_quality_params"] = params
            st.session_state.pop("relion_execution_detail", None)
        except requests.RequestException as exc:
            api_error("Could not load Quality Lab", exc)

    overview = st.session_state.get("relion_quality_overview")
    executions = st.session_state.get("relion_executions", [])
    if overview:
        summary = overview.get("summary", {})
        passed = int(summary.get("passed", 0) or 0)
        failed = int(summary.get("failed", 0) or 0)
        skipped = int(summary.get("skipped", 0) or 0)
        total_tests = int(summary.get("tests", 0) or 0)
        pass_rate = summary.get("pass_rate")

        st.markdown("#### Quality at a glance")
        kpis = st.columns(5)
        kpis[0].metric("Executions", summary.get("executions", 0), help="Number of matching automation runs.")
        kpis[1].metric("Test cases", total_tests, help="Total test outcomes across matching executions.")
        kpis[2].metric("Passed", passed, help="Test cases that passed.")
        kpis[3].metric("Failed", failed, help="Test cases that failed.")
        kpis[4].metric("Pass rate", f"{pass_rate:.1f}%" if pass_rate is not None else "N/A")

        if total_tests:
            st.progress(min(max(passed / total_tests, 0.0), 1.0), text=f"{passed} of {total_tests} tests passed")
        else:
            st.info("No test outcomes are available for the selected filters.")

        st.divider()
        st.markdown("#### Data lineage and isolation")
        try:
            inventory_response = requests.get(f"{api_url}/api/v1/quality-lab/data-inventory", timeout=30)
            inventory_response.raise_for_status()
            inventory = inventory_response.json()
            lineage_metrics = st.columns(5)
            lineage_metrics[0].metric("Real executions", inventory.get("data_classes", {}).get("real", 0))
            lineage_metrics[1].metric("Synthetic executions", inventory.get("data_classes", {}).get("synthetic", 0))
            lineage_metrics[2].metric("Benchmark executions", inventory.get("data_classes", {}).get("benchmark", 0))
            lineage_metrics[3].metric("Unclassified legacy", inventory.get("data_classes", {}).get("legacy_unclassified", 0))
            lineage_metrics[4].metric("Tracked executions", inventory.get("total_executions", 0))
            real_count = int(inventory.get("data_classes", {}).get("real", 0) or 0)
            non_real_count = sum(
                int(inventory.get("data_classes", {}).get(key, 0) or 0)
                for key in ("synthetic", "benchmark", "legacy_unclassified")
            )
            if real_count == 0 and non_real_count:
                st.warning(
                    "Demo data notice: this workspace currently contains no real executions. "
                    "Quality metrics below reflect synthetic, benchmark or unclassified legacy data."
                )
            elif non_real_count:
                st.info(
                    f"Data mix: {real_count} real executions and {non_real_count} synthetic, "
                    "benchmark or unclassified legacy executions. Use the Data class filter to isolate them."
                )
            lineage_left, lineage_right = st.columns(2)
            with lineage_left:
                st.markdown("**By environment**")
                st.dataframe(pd.DataFrame([{"Environment": key, "Executions": value} for key, value in inventory.get("environments", {}).items()]), use_container_width=True, hide_index=True)
            with lineage_right:
                st.markdown("**By ingestion origin**")
                st.dataframe(pd.DataFrame([{"Origin": key, "Executions": value} for key, value in inventory.get("origins", {}).items()]), use_container_width=True, hide_index=True)
            st.caption(inventory.get("cleanup_note", "Data lineage inventory."))
        except requests.RequestException as exc:
            api_error("Could not load data lineage inventory", exc)

        trend = overview.get("daily_trend", [])
        trend_col, status_col = st.columns([1.7, 1], gap="large")
        with trend_col:
            st.markdown("#### Execution quality trend")
            if trend and len(trend) >= 2:
                trend_frame = pd.DataFrame(trend)
                trend_frame["date"] = pd.to_datetime(trend_frame["date"])
                trend_long = trend_frame.melt(
                    id_vars=["date"], value_vars=["passed", "failed", "skipped"],
                    var_name="Outcome", value_name="Tests",
                )
                outcome_scale = alt.Scale(
                    domain=["passed", "failed", "skipped"],
                    range=["#20C997", "#F06464", "#F5C451"],
                )
                trend_chart = (
                    alt.Chart(trend_long)
                    .mark_line(point=alt.OverlayMarkDef(filled=True, size=85), strokeWidth=3, interpolate="monotone")
                    .encode(
                        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0)),
                        y=alt.Y("Tests:Q", title="Test cases", scale=alt.Scale(zero=True)),
                        color=alt.Color("Outcome:N", scale=outcome_scale, legend=alt.Legend(orient="top", title=None)),
                        tooltip=[
                            alt.Tooltip("date:T", title="Run date"),
                            alt.Tooltip("Outcome:N"),
                            alt.Tooltip("Tests:Q", format=","),
                        ],
                    )
                    .properties(
                        height=300,
                        title=alt.TitleParams("Quality movement", subtitle="Daily test outcomes across the selected execution set"),
                    )
                    .interactive()
                )
                st.altair_chart(trend_chart, use_container_width=True)
            elif trend:
                only_date = pd.to_datetime(trend[0]["date"]).strftime("%d %b %Y")
                st.info(
                    f"Only one reporting date is available ({only_date}). "
                    "Daily totals are shown below; a trend line will appear when more dates are available."
                )
                st.dataframe(
                    pd.DataFrame([{
                        "Date": only_date,
                        "Passed": trend[0].get("passed", 0),
                        "Failed": trend[0].get("failed", 0),
                        "Skipped": trend[0].get("skipped", 0),
                    }]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("No trend data is available for this selection.")
        with status_col:
            st.markdown("#### Test outcome mix")
            outcome_data = pd.DataFrame(
                [{"Outcome": "Passed", "Tests": passed},
                 {"Outcome": "Failed", "Tests": failed},
                 {"Outcome": "Skipped", "Tests": skipped}]
            )
            outcome_data = outcome_data[outcome_data["Tests"] > 0]
            if not outcome_data.empty:
                outcome_chart = (
                    alt.Chart(outcome_data)
                    .mark_arc(innerRadius=68, outerRadius=112, cornerRadius=4)
                    .encode(
                        theta=alt.Theta("Tests:Q"),
                        color=alt.Color(
                            "Outcome:N",
                            scale=alt.Scale(
                                domain=["Passed", "Failed", "Skipped"],
                                range=["#22A06B", "#E05252", "#D6A84B"],
                            ),
                            legend=alt.Legend(orient="bottom", title=None),
                        ),
                        tooltip=["Outcome:N", "Tests:Q"],
                    )
                    .properties(height=285)
                )
                st.altair_chart(outcome_chart, use_container_width=True)
            else:
                st.caption("Outcome distribution will appear when test results are available.")

        st.divider()
        left_col, right_col = st.columns([1.25, 1], gap="large")
        with left_col:
            st.markdown("#### Framework performance")
            if executions:
                framework_frame = pd.DataFrame(executions)
                if {"framework", "passed", "failed", "skipped"}.issubset(framework_frame.columns):
                    framework_frame = framework_frame.groupby("framework", dropna=False)[
                        ["passed", "failed", "skipped"]
                    ].sum().reset_index()
                    framework_long = framework_frame.melt(
                        id_vars=["framework"], var_name="Outcome", value_name="Tests"
                    )
                    framework_chart = (
                        alt.Chart(framework_long)
                        .mark_bar(cornerRadius=4, height=26)
                        .encode(
                            y=alt.Y(
                                "framework:N",
                                title=None,
                                sort="-x",
                                axis=alt.Axis(labelLimit=220, labelPadding=12, tickSize=0),
                                scale=alt.Scale(paddingInner=0.35, paddingOuter=0.2),
                            ),
                            x=alt.X("sum(Tests):Q", title="Test cases", stack="zero", scale=alt.Scale(domainMin=0)),
                            color=alt.Color(
                                "Outcome:N",
                                scale=alt.Scale(
                                    domain=["passed", "failed", "skipped"],
                                    range=["#22A06B", "#E05252", "#D6A84B"],
                                ),
                                legend=alt.Legend(title="Outcome", orient="bottom"),
                            ),
                            order=alt.Order("Outcome:N", sort="ascending"),
                            tooltip=[
                                alt.Tooltip("framework:N", title="Framework"),
                                alt.Tooltip("Outcome:N", title="Outcome"),
                                alt.Tooltip("sum(Tests):Q", title="Test cases"),
                            ],
                        )
                        .properties(height=max(300, 58 * framework_frame["framework"].nunique()))
                        .interactive()
                    )
                    st.altair_chart(framework_chart, use_container_width=True)
                else:
                    st.caption("Framework outcome fields are not available.")
            else:
                st.caption("No framework records match the selected filters.")
        with right_col:
            st.markdown("#### Data coverage")
            st.metric("Frameworks represented", len({item.get("framework", "unknown") for item in executions}))
            st.metric("Projects represented", len({item.get("project", "unknown") for item in executions}))
            st.metric("Executions returned", len(executions), help="The table below shows up to 100 matching executions.")
            st.caption("Coverage is calculated from the execution records returned by the API.")

        st.divider()
        st.markdown("#### Recurring failure intelligence")
        st.caption("Similar failure evidence is grouped across executions and frameworks. Clusters are diagnostic hints, not confirmed root causes.")
        try:
            cluster_params = {
                key: value for key, value in params.items()
                if key in {"project", "framework", "branch", "date_from", "date_to", "data_class", "environment"}
            }
            cluster_response = requests.get(
                f"{api_url}/api/v1/quality-lab/failure-clusters",
                params=cluster_params,
                timeout=30,
            )
            cluster_response.raise_for_status()
            cluster_data = cluster_response.json()
            cluster_items = cluster_data.get("items", [])
            cluster_frame = pd.DataFrame(cluster_items)
            if not cluster_frame.empty and "occurrences" in cluster_frame.columns:
                cluster_frame["occurrences"] = pd.to_numeric(
                    cluster_frame["occurrences"], errors="coerce"
                ).fillna(0).astype(int)
                cluster_frame["pattern"] = cluster_frame["occurrences"].apply(
                    lambda value: "Recurring" if value > 1 else "Single occurrence"
                )
                recurring_count = int((cluster_frame["occurrences"] > 1).sum())
                isolated_count = int((cluster_frame["occurrences"] <= 1).sum())
                cluster_frame = cluster_frame.sort_values(
                    ["occurrences", "affected_executions"], ascending=[False, False]
                )
            else:
                recurring_count = 0
                isolated_count = 0

            cluster_kpis = st.columns(5)
            cluster_kpis[0].metric("Failure clusters", cluster_data.get("total_clusters", 0))
            cluster_kpis[1].metric("Recurring clusters", recurring_count)
            cluster_kpis[2].metric("Single-occurrence clusters", isolated_count)
            cluster_kpis[3].metric("Failure occurrences", cluster_data.get("total_failures", 0))
            cluster_kpis[4].metric("Clusters shown", len(cluster_items))

            if not cluster_frame.empty:
                visible = [
                    key for key in ["pattern", "category", "occurrences", "affected_executions",
                                    "sample_test", "frameworks", "latest_execution_at"]
                    if key in cluster_frame.columns
                ]
                st.dataframe(cluster_frame[visible], use_container_width=True, hide_index=True)
                for cluster in cluster_data["items"]:
                    with st.expander(
                        f"{cluster['category']} · {cluster['affected_executions']} executions · {cluster['sample_test']}"
                    ):
                        st.write(f"**Signature:** {cluster['signature']}")
                        st.write(f"**Projects:** {', '.join(cluster['projects']) or 'N/A'}")
                        st.write(f"**Affected tests:** {', '.join(cluster['affected_tests']) or 'N/A'}")
                        st.code(cluster["sample_message"] or "No failure evidence captured.")
            else:
                st.info("No recurring failures were found in the selected execution window.")
        except requests.RequestException as exc:
            api_error("Could not load failure intelligence", exc)

        st.markdown("#### Failure trends and flakiness")
        st.caption(
            "Daily outcome movement and tests that alternate between passing and failing. "
            "Flaky results are evidence-backed candidates, not confirmed diagnoses."
        )
        try:
            trend_params = {
                key: value for key, value in params.items()
                if key in {"project", "framework", "branch", "date_from", "date_to", "data_class", "environment"}
            }
            trend_response = requests.get(
                f"{api_url}/api/v1/quality-lab/failure-trends",
                params=trend_params,
                timeout=30,
            )
            trend_response.raise_for_status()
            trend_data = trend_response.json()
            overall = trend_data["trend"]["overall"]
            trend_kpis = st.columns(4)
            trend_kpis[0].metric("Pass rate", f"{overall['pass_rate']:.1f}%" if overall["pass_rate"] is not None else "N/A")
            trend_kpis[1].metric("Failure rate", f"{overall['failure_rate']:.1f}%" if overall["failure_rate"] is not None else "N/A")
            trend_kpis[2].metric("Tests observed", overall["tests"])
            trend_kpis[3].metric("Flaky candidates", trend_data["flaky_candidates"]["count"])

            daily = trend_data["trend"]["daily"]
            if daily and len(daily) >= 2:
                daily_frame = pd.DataFrame(daily)
                daily_frame["date"] = pd.to_datetime(daily_frame["date"])
                st.markdown("**Daily test outcomes**")
                outcome_long = daily_frame.melt(
                    id_vars=["date"],
                    value_vars=["passed", "failed", "skipped", "unknown"],
                    var_name="Outcome",
                    value_name="Test cases",
                )
                outcome_colors = alt.Scale(
                    domain=["passed", "failed", "skipped", "unknown"],
                    range=["#20C997", "#F06464", "#F5C451", "#8292A8"],
                )
                outcome_area = (
                    alt.Chart(outcome_long)
                    .mark_area(opacity=0.16, interpolate="monotone")
                    .encode(
                        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0)),
                        y=alt.Y("Test cases:Q", title="Test cases", stack=None, scale=alt.Scale(zero=True)),
                        color=alt.Color("Outcome:N", scale=outcome_colors, legend=alt.Legend(orient="top", title=None)),
                        tooltip=[
                            alt.Tooltip("date:T", title="Run date"),
                            alt.Tooltip("Outcome:N"),
                            alt.Tooltip("Test cases:Q", format=","),
                        ],
                    )
                )
                outcome_lines = (
                    alt.Chart(outcome_long)
                    .mark_line(point=alt.OverlayMarkDef(filled=True, size=75), strokeWidth=3, interpolate="monotone")
                    .encode(
                        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0)),
                        y=alt.Y("Test cases:Q", title="Test cases", scale=alt.Scale(zero=True)),
                        color=alt.Color("Outcome:N", scale=outcome_colors, legend=None),
                        tooltip=[
                            alt.Tooltip("date:T", title="Run date"),
                            alt.Tooltip("Outcome:N"),
                            alt.Tooltip("Test cases:Q", format=","),
                        ],
                    )
                )
                st.altair_chart(
                    (outcome_area + outcome_lines).properties(
                        height=330,
                        title=alt.TitleParams("Execution outcomes over time", subtitle="Daily passed, failed, skipped and unclassified test cases"),
                    ).interactive(),
                    use_container_width=True,
                )

                st.markdown("**Daily pass rate**")
                rate_frame = daily_frame.dropna(subset=["pass_rate"]).copy()
                if not rate_frame.empty:
                    rate_frame["pass_rate"] = rate_frame["pass_rate"].astype(float)
                    rate_line = (
                        alt.Chart(rate_frame)
                        .mark_line(color="#45A9FF", strokeWidth=3, interpolate="monotone")
                        .encode(
                            x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0)),
                            y=alt.Y("pass_rate:Q", title="Pass rate", scale=alt.Scale(domain=[0, 100]), axis=alt.Axis(labelExpr="datum.value + '%'")),
                            tooltip=[
                                alt.Tooltip("date:T", title="Run date"),
                                alt.Tooltip("pass_rate:Q", title="Pass rate", format=".1f"),
                                alt.Tooltip("executions:Q", title="Executions"),
                                alt.Tooltip("passed:Q", title="Passed tests"),
                                alt.Tooltip("failed:Q", title="Failed tests"),
                            ],
                        )
                    )
                    rate_points = (
                        alt.Chart(rate_frame)
                        .mark_circle(size=110, color="#45A9FF", stroke="#FFFFFF", strokeWidth=1.5)
                        .encode(x="date:T", y="pass_rate:Q", tooltip=["date:T", alt.Tooltip("pass_rate:Q", title="Pass rate", format=".1f") ])
                    )
                    rate_target = alt.Chart(pd.DataFrame({"target": [80]})).mark_rule(
                        color="#F5C451", strokeDash=[6, 4], opacity=0.8
                    ).encode(y="target:Q")
                    st.altair_chart(
                        (rate_line + rate_points + rate_target).properties(
                            height=300,
                            title=alt.TitleParams("Daily pass-rate movement", subtitle="80% reference line. Hover over a point for run-level detail."),
                        ).interactive(),
                        use_container_width=True,
                    )
                else:
                    st.info("Pass rate is unavailable because this window contains no passed or failed test outcomes.")
            elif daily:
                only_date = pd.to_datetime(daily[0]["date"]).strftime("%d %b %Y")
                st.info(
                    f"Only one reporting date is available ({only_date}). "
                    "Daily outcomes and pass rate are shown as metrics, not trend lines."
                )
                one_day = daily[0]
                one_day_cols = st.columns(4)
                for column, label in zip(
                    one_day_cols, ["passed", "failed", "skipped", "unknown"]
                ):
                    column.metric(label.title(), one_day.get(label, 0))
                daily_rate = one_day.get("pass_rate")
                st.metric(
                    f"Pass rate on {only_date}",
                    f"{float(daily_rate):.1f}%" if daily_rate is not None else "N/A",
                )
            else:
                st.info("No trend data exists for the selected filters.")

            policy = trend_data["flakiness_policy"]
            st.caption(
                f"Candidate policy: at least {policy['minimum_observations']} distinct executions, "
                f"{policy['minimum_passed']} passes, {policy['minimum_failed']} failures and "
                f"{policy['minimum_transitions']} outcome transitions; failure rate "
                f"{policy['failure_rate_min']:.0%}–{policy['failure_rate_max']:.0%}."
            )
            candidates = trend_data["flaky_candidates"]["items"]
            if candidates:
                candidate_frame = pd.DataFrame(candidates)
                st.dataframe(
                    candidate_frame[
                        ["project", "test_name", "observations", "passed", "failed",
                         "failure_rate", "transitions", "first_seen", "last_seen"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                for candidate in candidates:
                    with st.expander(
                        f"{candidate['project']} · {candidate['test_name']} · "
                        f"{candidate['failure_rate']:.1f}% failure rate"
                    ):
                        st.write(f"**Identity:** {candidate['test_identity']}")
                        st.write(f"**Frameworks:** {', '.join(candidate['frameworks']) or 'N/A'}")
                        st.dataframe(candidate["history"], use_container_width=True, hide_index=True)
            else:
                st.info("No tests currently meet the flaky-candidate evidence policy.")
        except requests.RequestException as exc:
            api_error("Could not load failure trends", exc)

        st.markdown("#### Execution explorer")
        st.caption(
            f"Showing {len(executions)} of {st.session_state.get('relion_execution_total', 0)} matching executions. "
            "Select a run below to inspect its test-level details."
        )
        if executions:
            display_columns = [
                column for column in
                ["id", "project", "framework", "status", "data_class", "total",
                 "passed", "failed", "created_at"]
                if column in pd.DataFrame(executions).columns
            ]
            execution_frame = pd.DataFrame(executions)[display_columns]
            st.dataframe(
                execution_frame,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "id": st.column_config.NumberColumn("Run ID", format="#%d"),
                    "status": st.column_config.TextColumn("Status"),
                    "duration_ms": st.column_config.NumberColumn("Duration (ms)", format="%d ms"),
                    "created_at": st.column_config.DatetimeColumn("Created at", format="YYYY-MM-DD HH:mm"),
                },
            )
            choices = {
                f"#{item['id']} · {item['project']} · {item['framework']} · {item['status']}":
                item["id"] for item in executions
            }
            selected_execution = st.selectbox("Choose an execution to inspect", list(choices))
            if st.button("Open test details", type="primary"):
                try:
                    response = requests.get(
                        f"{api_url}/api/v1/executions/{choices[selected_execution]}", timeout=30
                    )
                    response.raise_for_status()
                    st.session_state["relion_execution_detail"] = response.json()
                except requests.RequestException as exc:
                    api_error("Could not load execution details", exc)
            detail = st.session_state.get("relion_execution_detail")
            if detail and detail.get("id") == choices[selected_execution]:
                st.markdown(f"##### Execution #{detail['id']} · {detail['project']}")
                st.caption(
                    f"Data class: {detail.get('data_class', 'legacy_unclassified')} · "
                    f"Environment: {detail.get('environment', 'unknown')} · "
                    f"Origin: {detail.get('data_origin', 'unknown')}"
                )
                try:
                    context_response = requests.get(
                        f"{api_url}/api/v1/executions/{detail['id']}/failure-context",
                        timeout=30,
                    )
                    context_response.raise_for_status()
                    failure_context = context_response.json()
                except requests.RequestException as exc:
                    failure_context = {}
                    api_error("Could not load failure investigation context", exc)

                if failure_context.get("failed_tests"):
                    st.markdown("#### Failure investigation")
                    st.caption(
                        "Deterministic classifications are diagnostic suggestions, not confirmed root causes. "
                        "Evidence is linked only when its association is explicit or uniquely matched."
                    )
                    for failure in failure_context["failed_tests"]:
                        classification = failure.get("classification") or {}
                        category = classification.get("primary_category", "unknown").replace("_", " ").title()
                        evidence = failure.get("evidence", [])
                        with st.expander(
                            f"{failure.get('name', 'Unnamed test')} · {category} · "
                            f"{len(evidence)} evidence item(s)"
                        ):
                            summary_cols = st.columns(3)
                            summary_cols[0].metric("Suggested category", category)
                            summary_cols[1].metric(
                                "Confidence", f"{classification.get('confidence', 0):.0%}"
                            )
                            summary_cols[2].metric("Evidence items", len(evidence))
                            st.write(classification.get("explanation", "No classification explanation available."))
                            if classification.get("evidence_text"):
                                st.caption(
                                    f"Matched {classification.get('evidence_field', 'failure evidence')}: "
                                    f"{classification['evidence_text']}"
                                )
                            if evidence:
                                st.markdown("**Associated evidence**")
                                for item in evidence:
                                    association = item.get("association", "unmatched")
                                    st.write(
                                        f"- {item.get('filename', 'Evidence')} · {association} · "
                                        f"{item.get('source_path') or 'No source path recorded'}"
                                    )
                            else:
                                st.caption("No evidence could be safely associated with this test.")
                    unmatched = failure_context.get("unmatched_evidence", [])
                    if unmatched:
                        st.info(
                            f"{len(unmatched)} evidence item(s) remain at execution level because "
                            "RELION could not identify one unambiguous test."
                        )

                detail_summary = detail.get("summary", {})
                detail_kpis = st.columns(5)
                for column, label in zip(
                    detail_kpis, ["total", "passed", "failed", "skipped", "unknown"]
                ):
                    column.metric(label.title(), detail_summary.get(label, 0))

                test_rows = detail.get("tests", [])
                if test_rows:
                    test_frame = pd.DataFrame(test_rows)
                    visible_columns = [
                        column for column in
                        ["name", "suite", "status", "duration_ms", "error_message"]
                        if column in test_frame.columns
                    ]
                    st.dataframe(
                        test_frame[visible_columns],
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "name": st.column_config.TextColumn("Test case", width="large"),
                            "suite": st.column_config.TextColumn("Suite", width="large"),
                            "status": st.column_config.TextColumn("Result", width="small"),
                            "duration_ms": st.column_config.NumberColumn("Duration", format="%d ms"),
                            "error_message": st.column_config.TextColumn("Failure message", width="large"),
                        },
                    )
                    failed_tests = [test for test in test_rows if test.get("status") == "failed"]
                    for index, test in enumerate(failed_tests, start=1):
                        with st.expander(f"Failure {index}: {test.get('name', 'Unnamed test')}"):
                            st.markdown("**Failure message**")
                            st.code(test.get("error_message") or "No error message captured.")
                            if test.get("stack_trace"):
                                st.markdown("**Stack trace**")
                                st.code(test["stack_trace"], language="text")
                else:
                    st.caption("No test-level detail was returned for this execution.")

                evidence_items = detail.get("evidence", [])
                st.markdown("#### Execution evidence")
                if evidence_items:
                    test_names = {
                        test.get("id"): test.get("name", "Unassigned test")
                        for test in test_rows
                    }
                    for item in evidence_items:
                        test_name = test_names.get(item.get("test_result_id"), "Execution-level evidence")
                        st.markdown(
                            f"**{item.get('filename', 'Evidence')}** · {test_name} · "
                            f"{item.get('size_bytes', 0):,} bytes"
                        )
                        download_url = f"{api_url}{item.get('download_url', '')}"
                        try:
                            evidence_response = requests.get(download_url, timeout=30)
                            evidence_response.raise_for_status()
                            media_type = item.get("media_type", "")
                            if media_type.startswith("image/"):
                                st.image(evidence_response.content, caption=item.get("filename"))
                            elif media_type.startswith("video/"):
                                st.video(evidence_response.content)
                            elif media_type in {"text/plain", "application/json"}:
                                st.code(
                                    evidence_response.text,
                                    language="json" if media_type == "application/json" else "text",
                                )
                            else:
                                st.download_button(
                                    "Download evidence",
                                    data=evidence_response.content,
                                    file_name=item.get("filename", "evidence"),
                                    mime=media_type or "application/octet-stream",
                                    key=f"relion_evidence_{item.get('id')}",
                                )
                        except requests.RequestException as exc:
                            api_error("Could not load execution evidence", exc)
                else:
                    st.caption("No evidence files are attached to this execution.")

                observations = detail.get("observations", [])
                if observations:
                    with st.expander(f"Ingestion provenance ({len(observations)})"):
                        st.dataframe(
                            pd.DataFrame(observations),
                            use_container_width=True,
                            hide_index=True,
                        )
        else:
            st.info("No executions match the selected filters. Clear filters or widen the time window.")
    else:
        st.info("Quality Lab data has not been loaded yet. Click Refresh analytics to load the latest results.")

with automation_tab:
    st.subheader("Automation Studio")
    st.caption(
        "Turn a test scenario into a framework-aware draft. Generated code is not executed "
        "or committed to your repositories."
    )
    with st.form("relion_automation_studio"):
        generation_framework = st.selectbox(
            "Target framework",
            ["playwright_typescript", "selenium_java", "cypress_javascript"],
            format_func=lambda value: {
                "playwright_typescript": "Playwright · TypeScript",
                "selenium_java": "Selenium · Java",
                "cypress_javascript": "Cypress · JavaScript",
            }[value],
        )
        generation_scenario = st.text_area(
            "Test scenario",
            placeholder="Describe the user journey, expected outcomes, and important edge cases.",
            height=160,
        )
        generation_context = st.text_area(
            "Repository conventions (optional)",
            placeholder="Paste relevant fixture names, page-object patterns, folder conventions, or a short example.",
            height=120,
        )
        generation_constraints = st.text_area(
            "Additional constraints (optional)",
            placeholder="One constraint per line.",
            height=80,
        )
        generate_submitted = st.form_submit_button("Generate test draft", type="primary")
    if generate_submitted:
        if len(generation_scenario.strip()) < 20:
            st.warning("Describe the scenario in at least 20 characters.")
        else:
            try:
                response = requests.post(
                    f"{api_url}/api/v1/automation-studio/generate",
                    json={
                        "framework": generation_framework,
                        "scenario": generation_scenario,
                        "repository_context": generation_context or None,
                        "constraints": [
                            item.strip()
                            for item in generation_constraints.splitlines()
                            if item.strip()
                        ],
                    },
                    headers=headers,
                    timeout=75,
                )
                response.raise_for_status()
                st.session_state["relion_generated_script"] = response.json()
            except requests.RequestException as exc:
                api_error("Could not generate automation draft", exc)
    generated_script = st.session_state.get("relion_generated_script")
    if generated_script:
        st.markdown("#### Generated draft")
        st.caption(
            f"{generated_script.get('framework', 'unknown')} · "
            f"Model: {generated_script.get('model', 'unknown')}"
        )
        generated_code = generated_script.get("generated_code", "")
        language = {
            "playwright_typescript": "typescript",
            "selenium_java": "java",
            "cypress_javascript": "javascript",
        }.get(generated_script.get("framework"), "text")
        st.code(generated_code, language=language, line_numbers=True)
        st.download_button(
            "Download generated source",
            data=generated_code,
            file_name={
                "playwright_typescript": "generated_test.spec.ts",
                "selenium_java": "GeneratedTest.java",
                "cypress_javascript": "generated_test.cy.js",
            }.get(generated_script.get("framework"), "generated_test.txt"),
            mime="text/plain",
        )
        for section in ("assumptions", "dependencies", "review_notes"):
            values = generated_script.get(section, [])
            if values:
                with st.expander(section.replace("_", " ").title(), expanded=section == "review_notes"):
                    for value in values:
                        st.write(f"- {value}")
        st.warning(
            "Review selectors, fixtures, imports, and project conventions before use. "
            "RELION has not executed or verified this generated code."
        )

with discovery_tab:
    st.subheader("GitHub repository integrations")
    st.caption("Register a repository once, then scan it manually or let the API scheduler poll it.")
    with st.form("register_relion_repository"):
        left, right = st.columns(2)
        repository = left.text_input("Repository", placeholder="owner/repository")
        project = right.text_input("RELION project slug", placeholder="project-name")
        framework = left.text_input("Framework", placeholder="playwright, selenium, cypress")
        source_type = right.selectbox("Discovery source", ["actions", "repository"])
        branch = left.text_input("Branch", value="main")
        artifact_name = right.text_input("Actions artifact name")
        report_path = left.text_input("Committed report path", placeholder="mochawesome-report/mochawesome.json")
        submitted = st.form_submit_button("Register repository", type="primary")
    if submitted:
        payload = {"repository": repository, "project": project, "framework": framework,
                   "source_type": source_type, "branch": branch,
                   "artifact_name": artifact_name or None, "report_path": report_path or None}
        try:
            response = requests.post(f"{api_url}/api/v1/github/discovery/repositories",
                                     json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            st.success(f"Registered {repository}.")
        except requests.RequestException as exc:
            api_error("Could not register repository", exc)

    refresh_col, scan_col = st.columns(2)
    if refresh_col.button("Refresh integrations"):
        try:
            response = requests.get(f"{api_url}/api/v1/github/discovery/repositories",
                                    headers=headers, timeout=20)
            response.raise_for_status()
            st.session_state["relion_integrations"] = response.json()["items"]
        except requests.RequestException as exc:
            api_error("Could not load integrations", exc)
    if scan_col.button("Scan repositories now", type="primary"):
        try:
            response = requests.post(f"{api_url}/api/v1/github/discovery/scan",
                                     headers=headers, timeout=180)
            response.raise_for_status()
            st.session_state["relion_last_scan"] = response.json()
            st.success("Discovery scan completed.")
            refreshed = requests.get(f"{api_url}/api/v1/github/discovery/repositories",
                                     headers=headers, timeout=20)
            refreshed.raise_for_status()
            st.session_state["relion_integrations"] = refreshed.json()["items"]
        except requests.RequestException as exc:
            api_error("Discovery scan failed", exc)
    if st.session_state.get("relion_last_scan"):
        with st.expander("Latest scan results", expanded=True):
            st.json(st.session_state["relion_last_scan"])
    integrations = st.session_state.get("relion_integrations", [])
    if integrations:
        st.dataframe(integrations, use_container_width=True, hide_index=True)
        st.subheader("Integration controls")
        choices = {
            f"{item['repository']} · {item['source_type']} · ID {item['id']}": item
            for item in integrations
        }
        selected_label = st.selectbox("Select integration", list(choices))
        selected = choices[selected_label]
        desired_enabled = st.toggle(
            "Integration enabled",
            value=bool(selected["enabled"]),
            key=f"relion_enabled_{selected['id']}",
        )
        if st.button("Save integration status"):
            try:
                response = requests.patch(
                    f"{api_url}/api/v1/github/discovery/repositories/{selected['id']}",
                    json={"enabled": desired_enabled}, headers=headers, timeout=20,
                )
                response.raise_for_status()
                st.success("Integration status updated.")
                refreshed = requests.get(
                    f"{api_url}/api/v1/github/discovery/repositories",
                    headers=headers, timeout=20,
                )
                refreshed.raise_for_status()
                st.session_state["relion_integrations"] = refreshed.json()["items"]
            except requests.RequestException as exc:
                api_error("Could not update integration status", exc)
    else:
        st.info("No repository integrations loaded. Register a repository or refresh the list.")

with benchmark_tab:
    st.subheader("Failure-intelligence benchmark corpus")
    st.caption("Development and evaluation data, separate from operational MySQL executions and Quality Lab metrics.")
    repository_root = Path(__file__).resolve().parents[1]
    benchmark_root = repository_root / "tests" / "fixtures" / "failure_intelligence"
    manifest_path = benchmark_root / "benchmark" / "manifest.json"
    synthetic_path = benchmark_root / "failure_corpus.json"
    acquired_samples_root = benchmark_root / "benchmark"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        synthetic = json.loads(synthetic_path.read_text(encoding="utf-8"))
        sources = manifest.get("sources", [])
        records = manifest.get("records", [])
        source_frame = pd.DataFrame(sources)
        metrics = st.columns(4)
        metrics[0].metric("Tracked source repositories", len(sources))
        metrics[1].metric("Acquired external files", len(records))
        metrics[2].metric("Synthetic scenarios", len(synthetic.get("reports", [])))
        metrics[3].metric("Licence-blocked sources", sum(item.get("acquisition_status") == "blocked_pending_licence_review" for item in sources))
        st.markdown("#### Source repository register")
        if not source_frame.empty:
            visible = [key for key in ["source_id", "repository", "commit", "source_role", "license", "license_status", "acquisition_status", "acquired_records"] if key in source_frame.columns]
            st.dataframe(source_frame[visible], use_container_width=True, hide_index=True)
            for source in sources:
                with st.expander(source["source_id"]):
                    st.write(source.get("notes", ""))
                    st.write("Pinned commit: " + str(source.get("commit", "Not pinned")))
        st.markdown("#### Acquired external benchmark records")
        if records:
            record_frame = pd.DataFrame(records)
            columns = [key for key in ["source_id", "path", "format", "framework", "source_kind", "licence_review_status", "sensitive_data_review_status", "label_status", "partition"] if key in record_frame.columns]
            st.dataframe(record_frame[columns], use_container_width=True, hide_index=True)
            for record in records:
                sample_path = acquired_samples_root / record.get("local_path", "")
                if sample_path.is_file():
                    label = f"{record.get('source_id')} · {record.get('path')}"
                    with st.expander(label):
                        st.caption(
                            f"{record.get('framework')} · {record.get('format')} · "
                            f"SHA-256: {record.get('content_sha256')}"
                        )
                        if record.get("format") == "xml":
                            st.code(sample_path.read_text(encoding="utf-8"), language="xml")
                        elif record.get("format") == "json":
                            st.json(json.loads(sample_path.read_text(encoding="utf-8")))
        else:
            st.info("No external benchmark records have been acquired.")
        st.markdown("#### Synthetic classifier scenarios")
        synthetic_rows = []
        for case in synthetic.get("reports", []):
            test = (case.get("tests") or [{}])[0]
            synthetic_rows.append({
                "case_id": case.get("case_id"),
                "framework": case.get("framework"),
                "status": case.get("status"),
                "expected_category": case.get("expected_category") or "not_applicable",
                "test_name": test.get("name"),
                "failure_evidence": test.get("error_message") or test.get("stack_trace") or "",
            })
        st.dataframe(pd.DataFrame(synthetic_rows), use_container_width=True, hide_index=True)
        st.warning("Synthetic scenarios are fictional fixtures, not observed customer failures. Sources with unresolved licence review are listed for tracking only and are not copied into this corpus.")
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        st.error(f"Could not load the local benchmark corpus: {exc}")


with test_data_tab:
    st.subheader("Test Data Factory")
    st.caption(
        "Create deterministic synthetic datasets, generate persisted records, and download "
        "framework-ready fixtures. These datasets remain separate from execution history "
        "and benchmark corpus data."
    )

    st.markdown("#### Create a dataset")
    with st.expander("Dataset definition", expanded=True):
        create_left, create_right = st.columns(2)
        dataset_project = create_left.text_input(
            "Project slug", value="demo-checkout", key="tdf_project"
        )
        dataset_name = create_right.text_input(
            "Dataset name", value="Checkout Test Users", key="tdf_name"
        )
        dataset_framework = st.selectbox(
            "Target framework",
            ["playwright_typescript", "selenium_java", "cypress_javascript"],
            key="tdf_framework",
        )
        dataset_count = st.number_input(
            "Number of records", min_value=1, max_value=10000, value=10, step=1,
            key="tdf_count",
        )
        dataset_seed_text = st.text_input(
            "Seed (optional)", value="42", help="Use the same seed and schema to reproduce the same records.",
            key="tdf_seed",
        )
        default_schema = [
            {"name": "email", "type": "email", "max_length": 60},
            {"name": "age", "type": "integer", "minimum": 18, "maximum": 70},
            {"name": "active", "type": "boolean"},
            {"name": "plan", "type": "enum", "options": ["free", "pro", "enterprise"]},
        ]
        schema_text = st.text_area(
            "Field schema (JSON array)",
            value=json.dumps(default_schema, indent=2),
            height=230,
            help="Supported types: string, integer, number, boolean, date, datetime, email, uuid and enum.",
            key="tdf_schema",
        )
        if st.button("Create dataset", type="primary", key="tdf_create"):
            try:
                fields = json.loads(schema_text)
                if not isinstance(fields, list):
                    raise ValueError("Field schema must be a JSON array.")
                payload = {
                    "project_slug": dataset_project.strip(),
                    "name": dataset_name.strip(),
                    "framework": dataset_framework,
                    "fields": fields,
                    "target_record_count": int(dataset_count),
                    "seed": int(dataset_seed_text) if dataset_seed_text.strip() else None,
                }
                response = requests.post(
                    f"{api_url}/api/v1/test-data/datasets",
                    json=payload,
                    timeout=30,
                )
                response.raise_for_status()
                created_dataset = response.json()
                st.session_state["tdf_selected_dataset_id"] = created_dataset["id"]
                st.session_state.pop("tdf_dataset_items", None)
                st.success(f"Created dataset {created_dataset['id']}: {created_dataset['name']}")
            except (ValueError, requests.RequestException) as exc:
                if isinstance(exc, requests.HTTPError) and exc.response is not None:
                    st.error(f"Could not create dataset: {exc.response.text}")
                else:
                    st.error(f"Could not create dataset: {exc}")

    st.markdown("#### Existing datasets")
    list_col, refresh_col = st.columns([4, 1])
    tdf_project_filter = list_col.text_input(
        "Filter by project slug", value="", key="tdf_project_filter"
    )
    if refresh_col.button("Refresh", key="tdf_refresh"):
        st.session_state.pop("tdf_dataset_items", None)
    if st.session_state.get("tdf_loaded_project_filter") != tdf_project_filter.strip():
        st.session_state.pop("tdf_dataset_items", None)
    if "tdf_dataset_items" not in st.session_state:
        try:
            params = {"limit": 200, "offset": 0}
            if tdf_project_filter.strip():
                params["project_slug"] = tdf_project_filter.strip()
            response = requests.get(
                f"{api_url}/api/v1/test-data/datasets", params=params, timeout=30
            )
            response.raise_for_status()
            st.session_state["tdf_dataset_items"] = response.json()
            st.session_state["tdf_loaded_project_filter"] = tdf_project_filter.strip()
        except requests.RequestException as exc:
            st.error(f"Could not load datasets: {exc}")
            st.session_state["tdf_dataset_items"] = []

    dataset_items = st.session_state.get("tdf_dataset_items", [])
    if dataset_items:
        dataset_options = {
            f"#{item['id']} · {item['project_slug']} · {item['name']} · {item['status']}": item
            for item in dataset_items
        }
        selected_labels = list(dataset_options)
        selected_id = st.session_state.get("tdf_selected_dataset_id")
        selected_index = next(
            (index for index, label in enumerate(selected_labels)
             if dataset_options[label]["id"] == selected_id),
            0,
        )
        selected_label = st.selectbox(
            "Select dataset", selected_labels, index=selected_index, key="tdf_dataset_select"
        )
        selected_dataset = dataset_options[selected_label]
        st.session_state["tdf_selected_dataset_id"] = selected_dataset["id"]
        detail_cols = st.columns(4)
        detail_cols[0].metric("Status", selected_dataset["status"])
        detail_cols[1].metric("Records", selected_dataset["record_count"])
        detail_cols[2].metric("Target", selected_dataset["target_record_count"])
        detail_cols[3].metric("Seed", selected_dataset["seed"] if selected_dataset["seed"] is not None else "Auto")
        st.caption(
            f"Framework: {selected_dataset['framework']} · "
            f"Project: {selected_dataset['project_slug']} · "
            f"Data class: {selected_dataset.get('metadata', {}).get('data_class', 'synthetic')}"
        )
        generate_col, records_col = st.columns([1, 1])
        if generate_col.button(
            "Generate / regenerate records", type="primary", key=f"tdf_generate_{selected_dataset['id']}"
        ):
            try:
                response = requests.post(
                    f"{api_url}/api/v1/test-data/datasets/{selected_dataset['id']}/generate",
                    timeout=60,
                )
                response.raise_for_status()
                st.success(
                    f"Generated {response.json()['record_count']} persisted synthetic records."
                )
                st.session_state.pop("tdf_dataset_items", None)
                st.rerun()
            except requests.RequestException as exc:
                if isinstance(exc, requests.HTTPError) and exc.response is not None:
                    st.error(f"Generation failed: {exc.response.text}")
                else:
                    st.error(f"Generation failed: {exc}")
        if records_col.button("Preview records", key=f"tdf_preview_{selected_dataset['id']}"):
            try:
                response = requests.get(
                    f"{api_url}/api/v1/test-data/datasets/{selected_dataset['id']}/records",
                    params={"limit": 100, "offset": 0},
                    timeout=30,
                )
                response.raise_for_status()
                st.session_state["tdf_preview_records"] = response.json()
                st.session_state["tdf_preview_dataset_id"] = selected_dataset["id"]
            except requests.RequestException as exc:
                st.error(f"Could not load records: {exc}")

        if st.session_state.get("tdf_preview_dataset_id") == selected_dataset["id"]:
            preview_records = st.session_state.get("tdf_preview_records", [])
            if preview_records:
                st.dataframe(
                    pd.DataFrame([item["data"] for item in preview_records]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("This dataset has no generated records yet.")

        st.markdown("#### Download framework fixture")
        format_by_framework = {
            "playwright_typescript": ["playwright_json", "playwright_typescript"],
            "selenium_java": ["selenium_json", "selenium_java"],
            "cypress_javascript": ["cypress_json", "cypress_javascript"],
        }
        available_formats = format_by_framework.get(selected_dataset["framework"], [])
        export_format = st.selectbox(
            "Export format", available_formats, key=f"tdf_export_format_{selected_dataset['id']}"
        )
        if st.button("Prepare download", key=f"tdf_download_{selected_dataset['id']}"):
            try:
                response = requests.get(
                    f"{api_url}/api/v1/test-data/datasets/{selected_dataset['id']}/export",
                    params={"format": export_format},
                    timeout=30,
                )
                response.raise_for_status()
                content_disposition = response.headers.get("content-disposition", "")
                filename = "relion-test-data-fixture"
                if "filename=" in content_disposition:
                    filename = content_disposition.split("filename=", 1)[1].strip().strip('"')
                st.session_state["tdf_export_bytes"] = response.content
                st.session_state["tdf_export_filename"] = filename
                st.session_state["tdf_export_mime"] = response.headers.get(
                    "content-type", "application/octet-stream"
                )
                st.session_state["tdf_export_dataset_id"] = selected_dataset["id"]
                st.success("Fixture is ready to download.")
            except requests.RequestException as exc:
                if isinstance(exc, requests.HTTPError) and exc.response is not None:
                    st.error(f"Export failed: {exc.response.text}")
                else:
                    st.error(f"Export failed: {exc}")

        if st.session_state.get("tdf_export_dataset_id") == selected_dataset["id"]:
            st.download_button(
                "Download fixture",
                data=st.session_state["tdf_export_bytes"],
                file_name=st.session_state["tdf_export_filename"],
                mime=st.session_state["tdf_export_mime"],
                key=f"tdf_download_file_{selected_dataset['id']}",
            )
        st.info(
            "Exports use persisted records and retain synthetic provenance. They do not "
            "write execution history or access benchmark/customer execution data."
        )
    else:
        st.info("No datasets found. Create a dataset above to get started.")
