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
    st.subheader("Recent executions")
    if st.button("Refresh execution history"):
        try:
            response = requests.get(f"{api_url}/api/v1/executions", timeout=20)
            response.raise_for_status()
            st.session_state["relion_executions"] = response.json()["items"]
        except requests.RequestException as exc:
            api_error("Could not load execution history", exc)
    executions = st.session_state.get("relion_executions", [])
    if executions:
        st.dataframe(executions, use_container_width=True, hide_index=True)
    else:
        st.caption("No executions loaded yet. Refresh to query the API.")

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
