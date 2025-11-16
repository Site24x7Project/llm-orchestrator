# dashboard_streamlit_app/app.py
"""
Streamlit dashboard for LLM Orchestrator (demo)
Features:
- Simple login (username/password) -> obtains JWT from API
- Submit a sample workflow or custom JSON payload
- Poll job status and display per-step outputs
- Shortcut buttons to open Grafana and Prometheus (if available)
Notes:
- Configure API_URL via environment var API_URL (defaults to http://localhost:8000)
- For containerized runs inside docker-compose, set API_URL to http://api:8000
"""

import os
import time
import json
from typing import Optional, Dict, Any

import streamlit as st
import requests

API_URL = os.getenv("API_URL", "http://localhost:8000")  # override in container with API_URL env
LOGIN_PATH = "/auth/login"
WORKFLOWS_PATH = "/workflows"
JOB_STATUS_PATH = "/jobs/{job_id}/status"
JOB_RESULT_PATH = "/jobs/{job_id}/result"

st.set_page_config(page_title="LLM Orchestrator Dashboard", layout="wide")

# --- Helpers -----
def api_post(path: str, token: Optional[str], json_body: Dict[str, Any]):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.post(f"{API_URL}{path}", headers=headers, json=json_body, timeout=30)
    return resp

def api_get(path: str, token: Optional[str] = None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.get(f"{API_URL}{path}", headers=headers, timeout=30)
    return resp

def login(username: str, password: str) -> Optional[str]:
    payload = {"username": username, "password": password}
    try:
        r = api_post(LOGIN_PATH, token=None, json_body=payload)
        if r.status_code == 200:
            data = r.json()
            return data.get("access_token")
        else:
            st.error(f"Login failed: {r.status_code} {r.text}")
    except Exception as e:
        st.error(f"Login request error: {e}")
    return None

def submit_workflow(token: str, wf_json: Dict[str, Any]) -> Optional[str]:
    try:
        r = api_post(WORKFLOWS_PATH, token=token, json_body=wf_json)
        if r.status_code in (200, 202):
            j = r.json()
            return j.get("job_id")
        else:
            st.error(f"Submit failed: {r.status_code} {r.text}")
    except Exception as e:
        st.error(f"Submit error: {e}")
    return None

def poll_status(token: str, job_id: str, timeout: int = 60, interval: float = 2.0):
    deadline = time.time() + timeout
    last_status = None
    while time.time() < deadline:
        try:
            r = api_get(JOB_STATUS_PATH.format(job_id=job_id), token=token)
            if r.status_code == 200:
                data = r.json()
                last_status = data
                yield data
                if data.get("status") == "completed" or data.get("status") == "failed":
                    break
            else:
                st.warning(f"Status request returned {r.status_code}")
                break
        except Exception as e:
            st.warning(f"Status poll error: {e}")
            break
        time.sleep(interval)
    return last_status

# --- UI ----
st.title("LLM Orchestrator — Demo Dashboard")

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Authentication")
    if "token" not in st.session_state:
        st.session_state.token = None

    username = st.text_input("Username", value="demo")
    password = st.text_input("Password", type="password", value="demo")
    if st.button("Log in"):
        token = login(username, password)
        if token:
            st.session_state.token = token
            st.success("Logged in ✅")
            st.write("Token (truncated):", token[:40] + "...")
        else:
            st.session_state.token = None

    if st.session_state.token:
        if st.button("Log out"):
            st.session_state.token = None
            st.success("Logged out")

with col2:
    st.subheader("Environment")
    st.write("API URL:", API_URL)
    grafana_url = os.getenv("GRAFANA_URL", "http://localhost:3000")
    prometheus_url = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
    st.markdown(f"[Open Grafana]({grafana_url}) | [Open Prometheus]({prometheus_url})")

st.markdown("---")

# Workflow submission
st.header("Submit a Workflow")
with st.expander("Example workflow (summarize -> translate)"):
    sample_json = None
    try:
        with open("../examples/sample_workflow.json", "r", encoding="utf-8") as f:
            sample_json = json.load(f)
    except Exception:
        # fallback embedded sample
        sample_json = {
            "name": "summary_translate_demo",
            "steps": [
                {"id": "s1", "type": "summarize", "model": "local_mock", "params": {}},
                {"id": "s2", "type": "translate", "model": "local_mock", "params": {"to": "hi"}},
            ],
            "input": {"text": "This is a short demo article to summarize and translate."},
        }
    st.json(sample_json)

wf_text = st.text_area("Paste workflow JSON (or edit the sample above)", value=json.dumps(sample_json, indent=2), height=220)
col_a, col_b = st.columns([1, 1])
with col_a:
    if st.button("Submit workflow"):
        if not st.session_state.token:
            st.warning("Please login first.")
        else:
            try:
                wf_payload = json.loads(wf_text)
            except Exception as e:
                st.error(f"Invalid JSON: {e}")
                wf_payload = None
            if wf_payload:
                job_id = submit_workflow(st.session_state.token, wf_payload)
                if job_id:
                    st.success(f"Enqueued job_id={job_id}")
                    st.session_state.last_job_id = job_id
with col_b:
    if st.button("Use example and submit"):
        if not st.session_state.token:
            st.warning("Please login first.")
        else:
            job_id = submit_workflow(st.session_state.token, sample_json)
            if job_id:
                st.success(f"Enqueued job_id={job_id}")
                st.session_state.last_job_id = job_id

st.markdown("---")
st.header("Job status / Results")
job_id_input = st.text_input("Job ID (or leave blank to use last submitted)", value=st.session_state.get("last_job_id", ""))
if st.button("Poll job status") and job_id_input:
    if not st.session_state.token:
        st.warning("Please login first.")
    else:
        status_area = st.empty()
        for data in poll_status(st.session_state.token, job_id_input, timeout=90):
            status_area.json(data)
        st.success("Polling finished (see above).")

# Show last result quickly
if st.session_state.get("last_job_id"):
    if st.button("Fetch result for last job"):
        if not st.session_state.token:
            st.warning("Please login first.")
        else:
            r = api_get(JOB_RESULT_PATH.format(job_id=st.session_state.last_job_id), token=st.session_state.token)
            if r.status_code == 200:
                st.json(r.json())
            else:
                st.error(f"Failed to fetch result: {r.status_code} {r.text}")

st.markdown("---")
st.info("This dashboard is a lightweight demo. It uses API endpoints exposed by the LLM Orchestrator backend.")
