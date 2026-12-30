import os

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


upload_tab, history_tab, discovery_tab = st.tabs(
    ["Ingest report", "Execution history", "Repository discovery"]
)
with upload_tab:
    st.subheader("Report ingestion")
    st.write("Upload a JSON or JUnit XML report. Preview it, then persist the execution in MySQL.")
    uploaded = st.file_uploader("Choose a test report", type=["json", "xml"])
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
    st.subheader("Quality Lab")
    st.caption("Explore execution health across projects and frameworks, then drill into individual test results.")

    filter_cols = st.columns(5)
    project_filter = filter_cols[0].text_input("Project", placeholder="All projects")
    framework_filter = filter_cols[1].text_input("Framework", placeholder="All frameworks")
    status_filter = filter_cols[2].selectbox("Execution status", ["All", "passed", "failed", "unknown"])
    branch_filter = filter_cols[3].text_input("Branch", placeholder="All branches")
    days_filter = filter_cols[4].selectbox("Period", ["7 days", "30 days", "90 days", "All time"], index=1)

    from datetime import date, timedelta
    period_days = {"7 days": 7, "30 days": 30, "90 days": 90}.get(days_filter)
    params = {}
    if project_filter.strip():
        params["project"] = project_filter.strip()
    if framework_filter.strip():
        params["framework"] = framework_filter.strip()
    if status_filter != "All":
        params["status"] = status_filter
    if branch_filter.strip():
        params["branch"] = branch_filter.strip()
    if period_days:
        params["date_from"] = (date.today() - timedelta(days=period_days - 1)).isoformat()
        params["date_to"] = date.today().isoformat()

    if st.button("Load Quality Lab", type="primary"):
        try:
            overview_response = requests.get(
                f"{api_url}/api/v1/quality-lab/overview", params=params, timeout=30
            )
            overview_response.raise_for_status()
            executions_response = requests.get(
                f"{api_url}/api/v1/executions", params={**params, "limit": 100, "offset": 0}, timeout=30
            )
            executions_response.raise_for_status()
            st.session_state["relion_quality_overview"] = overview_response.json()
            st.session_state["relion_executions"] = executions_response.json()["items"]
            st.session_state["relion_execution_total"] = executions_response.json()["total"]
        except requests.RequestException as exc:
            api_error("Could not load Quality Lab", exc)

    overview = st.session_state.get("relion_quality_overview")
    if overview:
        summary = overview["summary"]
        metric_cols = st.columns(5)
        metric_cols[0].metric("Executions", summary["executions"])
        metric_cols[1].metric("Tests", summary["tests"])
        metric_cols[2].metric("Passed", summary["passed"])
        metric_cols[3].metric("Failed", summary["failed"])
        metric_cols[4].metric("Pass rate", f'{summary["pass_rate"]:.1f}%' if summary["pass_rate"] is not None else "N/A")
        trend = overview.get("daily_trend", [])
        if trend:
            st.subheader("Daily execution trend")
            import pandas as pd
            trend_frame = pd.DataFrame(trend).set_index("date")
            st.line_chart(trend_frame[["passed", "failed", "skipped"]])
        else:
            st.info("No executions match the selected filters.")

    executions = st.session_state.get("relion_executions", [])
    st.subheader("Execution history")
    st.caption(f'Showing up to 100 recent executions. Matching executions: {st.session_state.get("relion_execution_total", 0)}')
    if executions:
        st.dataframe(executions, use_container_width=True, hide_index=True)
        choices = {f'#{item["id"]} · {item["project"]} · {item["framework"]} · {item["status"]}': item["id"] for item in executions}
        selected_execution = st.selectbox("Inspect execution", list(choices))
        if st.button("Open execution details"):
            try:
                response = requests.get(
                    f"{api_url}/api/v1/executions/{choices[selected_execution]}", timeout=30
                )
                response.raise_for_status()
                st.session_state["relion_execution_detail"] = response.json()
            except requests.RequestException as exc:
                api_error("Could not load execution details", exc)
        detail = st.session_state.get("relion_execution_detail")
        if detail and detail["id"] == choices[selected_execution]:
            st.subheader(f'Execution #{detail["id"]} · {detail["project"]}')
            st.json(detail["summary"])
            test_frame = detail.get("tests", [])
            if test_frame:
                st.dataframe(test_frame, use_container_width=True, hide_index=True)
                failed_tests = [test for test in test_frame if test["status"] == "failed"]
                for index, test in enumerate(failed_tests, start=1):
                    with st.expander(f'Failure {index}: {test["name"]}'):
                        st.write(test.get("error_message") or "No error message captured.")
                        if test.get("stack_trace"):
                            st.code(test["stack_trace"])
    else:
        st.caption("Load Quality Lab to view executions and metrics.")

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
