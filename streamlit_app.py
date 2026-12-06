import os
import time
from datetime import datetime

import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError

# Estimated price per request in USD, S3 Standard in eu-west-1 (Europe, Ireland).
# PUT, COPY, POST and LIST requests all cost $0.005 per 1,000 requests (AWS price list, checked 2026-12-02).
PRICES = {
    "list_buckets": 0.005 / 1000,  # LIST request
    "put_object": 0.005 / 1000,  # PUT request
    "list_objects_v2": 0.005 / 1000,  # LIST request
    "delete_object": 0.0,  # DELETE requests are free
}

# What the app did behind the scenes while drawing the page
under_the_hood = []


def add_under_the_hood(timestamp, service, event, comment):
    under_the_hood.append({"Time": timestamp, "Service": service, "Event": event, "Comment": comment})


def display_under_the_hood():
    with st.expander("Under the hood"):
        st.dataframe(under_the_hood, hide_index=True)


st.set_page_config(page_title="My S3 buckets", page_icon="🪣")
st.title("🪣 My S3 buckets")

# Stop with an error if an environment variable is missing
required = ["APP_USERNAME", "APP_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"]
missing = [name for name in required if not os.environ.get(name)]
if missing:
    st.error(f"Missing environment variables: {', '.join(missing)}")
    st.stop()

# Log in with the username and password from the environment variables
username = st.text_input("Username")
password = st.text_input("Password", type="password")
if username != os.environ["APP_USERNAME"] or password != os.environ["APP_PASSWORD"]:
    st.stop()

# boto3 reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_DEFAULT_REGION from the environment
try:
    s3 = boto3.client("s3")
    start = time.perf_counter()
    response = s3.list_buckets()
    latency_ms = (time.perf_counter() - start) * 1000
    est_cost = PRICES["list_buckets"]
    add_under_the_hood(
        datetime.now(), "s3", "list_buckets",
        f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
    )
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the buckets: {e}")
    st.stop()

buckets = response["Buckets"]
if not buckets:
    st.info("There are no buckets in this account.")
    display_under_the_hood()
    st.stop()

# Task 1: pick a bucket from a dropdown
bucket_name = st.selectbox("Bucket", [bucket["Name"] for bucket in buckets])

# Task 2: upload a file into the selected bucket
uploaded_file = st.file_uploader("Choose a file")
if st.button("Upload", disabled=uploaded_file is None):
    # Task 4: show AWS errors with st.error instead of a stack trace
    try:
        start = time.perf_counter()
        response = s3.put_object(Bucket=bucket_name, Key=uploaded_file.name, Body=uploaded_file.getvalue())
        latency_ms = (time.perf_counter() - start) * 1000
        est_cost = PRICES["put_object"]
        add_under_the_hood(
            datetime.now(), "s3", "put_object",
            f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
        )
        st.success(f"Uploaded {uploaded_file.name} to {bucket_name}.")
    except (ClientError, BotoCoreError) as e:
        st.error(f"Could not upload the file: {e}")

# Bonus: delete the file picked in the "Delete a file" controls under the table.
# Those controls are drawn further down, but Streamlit already knows on this run whether the
# Delete button was clicked (st.session_state), so the file is deleted *before* the listing below
# and the table updates at once.
if st.session_state.get("delete_clicked") and st.session_state.get("file_to_delete"):
    key_to_delete = st.session_state["file_to_delete"]
    try:
        start = time.perf_counter()
        response = s3.delete_object(Bucket=bucket_name, Key=key_to_delete)
        latency_ms = (time.perf_counter() - start) * 1000
        est_cost = PRICES["delete_object"]
        add_under_the_hood(
            datetime.now(), "s3", "delete_object",
            f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
        )
        st.success(f"Deleted {key_to_delete} from {bucket_name}.")
    except (ClientError, BotoCoreError) as e:
        st.error(f"Could not delete the file: {e}")

# Task 3: list the files in the selected bucket (runs after the upload, so a new file shows up at once)
st.subheader(f"Files in {bucket_name}")
try:
    start = time.perf_counter()
    response = s3.list_objects_v2(Bucket=bucket_name)
    latency_ms = (time.perf_counter() - start) * 1000
    est_cost = PRICES["list_objects_v2"]
    add_under_the_hood(
        datetime.now(), "s3", "list_objects_v2",
        f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
    )
    # An empty bucket has no "Contents" key at all
    if "Contents" not in response:
        st.info("This bucket is empty.")
    else:
        st.dataframe(
            [
                {"Name": obj["Key"], "Size (bytes)": obj["Size"], "Last modified": obj["LastModified"]}
                for obj in response["Contents"]
            ],
            hide_index=True,
            column_config={"Last modified": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss")},
        )
        # Bonus: the "Delete a file" controls (the delete itself happens above the listing)
        st.selectbox("Delete a file", [obj["Key"] for obj in response["Contents"]], key="file_to_delete")
        st.button("Delete", key="delete_clicked")
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the files: {e}")

display_under_the_hood()
