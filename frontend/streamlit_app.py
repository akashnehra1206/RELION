import streamlit as st
import requests

st.set_page_config(page_title="RELION", page_icon="🧭", layout="wide")
st.title("RELION")
st.caption("QA productivity and test intelligence")
api_url = st.sidebar.text_input("RELION API", "http://localhost:8000").rstrip("/")

upload_tab, history_tab = st.tabs(["Ingest report", "Execution history"])
with upload_tab:
    st.subheader("Report ingestion")
    st.write("Upload a JSON or JUnit XML report. Preview it, then persist the execution in MySQL.")
    uploaded = st.file_uploader("Choose a test report", type=["json", "xml"])
    if uploaded:
        preview_col, save_col = st.columns(2)
        if preview_col.button("Preview report"):
            try:
                response = requests.post(f"{api_url}/api/v1/ingestions/preview", files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")}, timeout=30)
                response.raise_for_status()
                st.session_state["relion_preview"] = response.json()["report"]
                st.session_state["relion_upload_bytes"] = uploaded.getvalue()
                st.session_state["relion_upload_name"] = uploaded.name
            except requests.RequestException as exc:
                st.error(f"Could not preview report: {exc}")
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
                    response = requests.post(f"{api_url}/api/v1/ingestions", files={"file": (uploaded.name, st.session_state["relion_upload_bytes"], uploaded.type or "application/octet-stream")}, timeout=60)
                    response.raise_for_status()
                    result = response.json()
                    st.success(f"Execution {result['execution_id']} {result['status']}.")
                except requests.RequestException as exc:
                    st.error(f"Could not save execution: {exc}")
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
            st.error(f"Could not load execution history: {exc}")
    executions = st.session_state.get("relion_executions", [])
    if executions:
        st.dataframe(executions, use_container_width=True, hide_index=True)
    else:
        st.caption("No executions loaded yet. Refresh to query the API.")
