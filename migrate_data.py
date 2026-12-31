import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from pathlib import Path

# Google Sheets Connection
credentials = Credentials.from_service_account_info(
    st.secrets["gcp_service_account"],
    scopes=[
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
)

client = gspread.authorize(credentials)

spreadsheet = client.open_by_key(
    st.secrets["spreadsheet_id"]
)

# CSV to Google Sheets Migration
DATA_DIR = Path(__file__).resolve().parent / "data"

files = {
    "users.csv": "users",
    "marks.csv": "marks",
    "attendance.csv": "attendance",
    "mock_answers.csv": "mock_answers",
    "mock_questions.csv": "mock_questions",
    "mock_results.csv": "mock_results",
    "mock_tests.csv": "mock_tests",
    "student_performance_report.csv": "student_performance_report"
}

for csv_file, sheet_name in files.items():

    file_path = DATA_DIR / csv_file

    if file_path.exists():

        df = pd.read_csv(file_path).fillna("")

        worksheet = spreadsheet.worksheet(sheet_name)

        worksheet.clear()

        data = [df.columns.tolist()] + df.astype(str).values.tolist()

        worksheet.update(
            values=data,
            range_name="A1"
        )

        print(f"{csv_file} migrated successfully!")

    else:
        print(f"{csv_file} not found!")