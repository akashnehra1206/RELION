import streamlit as st
import requests

st.set_page_config(page_title="RELION", page_icon="🧭", layout="wide")
st.title("RELION")
st.caption("QA productivity and test intelligence")
api_url = st.sidebar.text_input("RELION API", "http://localhost:8000")
st.subheader("Report ingestion")
st.write("Upload a JSON or JUnit XML report to preview its normalised execution data.")
uploaded = st.file_uploader("Choose a test report", type=["json", "xml"])
if uploaded and st.button("Analyse report", type="primary"):
    try:
        response = requests.post(f"{api_url.rstrip('/')}/api/v1/ingestions/preview", files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")}, timeout=30)
        response.raise_for_status()
        result = response.json()["report"]
        summary = result["summary"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total", summary["total"])
        c2.metric("Passed", summary["passed"])
        c3.metric("Failed", summary["failed"])
        c4.metric("Skipped", summary["skipped"])
        st.write(f"**Framework:** {result['framework']}")
        st.write(f"**Execution:** `{result['execution_id']}`")
        st.dataframe(result["tests"], use_container_width=True)
        with st.expander("Canonical RELION report"):
            st.json(result)
    except requests.RequestException as exc:
        st.error(f"Could not reach RELION API: {exc}")
    except (KeyError, ValueError) as exc:
        st.error(f"Could not display report: {exc}")
else:
    st.info("Connect a report source or upload a JSON/JUnit XML report to get started.")
