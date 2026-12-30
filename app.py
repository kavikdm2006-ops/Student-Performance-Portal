import streamlit as st
import pandas as pd
import hashlib
import secrets
import time
import base64
import smtplib
import altair as alt

from email.message import EmailMessage
from pathlib import Path
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from sklearn.linear_model import LinearRegression
from difflib import SequenceMatcher

def generate_performance_pdf(report):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph("Student Performance Report", styles["Title"])
    )

    elements.append(Spacer(1, 20))

    data = [[
        "Register Number",
        "Student Name",
        "Average %",
        "Performance"
    ]]

    for _, row in report.iterrows():
        data.append([
            str(row["Register Number"]),
            str(row["Student Name"]),
            f'{row["Average Percentage"]:.2f}%',
            str(row["Performance"])
        ])

    table = Table(data, repeatRows=1)

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 1, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))

    elements.append(table)
    doc.build(elements)

    buffer.seek(0)
    return buffer.getvalue()

def generate_performance_excel(report):
    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        report[
            ["Register Number", "Student Name",
             "Average Percentage", "Performance"]
        ].to_excel(
            writer,
            index=False,
            sheet_name="Performance Report"
        )

        worksheet = writer.sheets["Performance Report"]

        # Header formatting
        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                start_color="1F4E78",
                end_color="1F4E78",
                fill_type="solid"
            )
            cell.alignment = Alignment(horizontal="center")

        # Column widths
        column_widths = {
            "A": 20,
            "B": 25,
            "C": 22,
            "D": 25
        }

        for column, width in column_widths.items():
            worksheet.column_dimensions[column].width = width

        # Borders and percentage formatting
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )

        for row in worksheet.iter_rows(min_row=2):
            for cell in row:
                cell.border = thin_border
                cell.alignment = Alignment(horizontal="center")

            row[2].number_format = '0.00"%"'

    output.seek(0)
    return output.getvalue()

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"

USERS_FILE = DATA_DIR / "users.csv"

CAMPUS_IMAGE = BASE_DIR / "assets" / "campus.png"

campus_image = Image.open(CAMPUS_IMAGE)

st.set_page_config(
    page_title="Student Performance Portal",
    page_icon="🎓",
    layout="wide"
)

def hash_password(password):
    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        600000
    ).hex()

    return f"pbkdf2_sha256${salt}${password_hash}"
student_accounts = [
    ("REG003", "Ravi@123"),
    ("REG004", "Kumar@123"),
    ("REG005", "Priya@123"),
    ("REG006", "Suresh@123"),
    ("REG007", "Anitha@123"),
    ("REG008", "Manoj@123"),
    ("REG009", "Divya@123"),
    ("REG010", "Vignesh@123")
]

for user_id, password in student_accounts:
    print(user_id, hash_password(password))

def verify_password(password, stored_hash):
    try:
        algorithm, salt, saved_hash = stored_hash.split("$")

        if algorithm != "pbkdf2_sha256":
            return False

        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            600000
        ).hex()

        return secrets.compare_digest(new_hash, saved_hash)

    except (ValueError, AttributeError):
        return False


def update_password(user_id, new_password):

    if not USERS_FILE.exists():
        return False

    users = pd.read_csv(
        USERS_FILE,
        dtype=str
    ).fillna("")

    users["user_id"] = (
        users["user_id"].str.strip().str.upper()
    )

    user_id = user_id.strip().upper()

    matched = users["user_id"] == user_id

    if not matched.any():
        return False

    users.loc[
        matched,
        "password_hash"
    ] = hash_password(new_password)

    users.to_csv(USERS_FILE, index=False)

    return True

def verify_user(user_id, email):
    if not USERS_FILE.exists():
        return False

    users = pd.read_csv(USERS_FILE, dtype=str).fillna("")

    users["user_id"] = users["user_id"].str.strip().str.upper()
    users["email"] = users["email"].str.strip().str.lower()

    user_id = user_id.strip().upper()
    email = email.strip().lower()

    user = users[
        (users["user_id"] == user_id) &
        (users["email"] == email)
    ]

    return not user.empty

def generate_otp(user_id, email):
    otp = str(secrets.randbelow(900000) + 100000)

    st.session_state["reset_otp"] = otp
    st.session_state["otp_expiry"] = time.time() + 300
    st.session_state["otp_user_id"] = user_id.strip().upper()
    st.session_state["otp_email"] = email.strip().lower()
    st.session_state["otp_attempts"] = 0

    return otp

def verify_otp(entered_otp, user_id, email):
    saved_otp = st.session_state.get("reset_otp")
    expiry = st.session_state.get("otp_expiry", 0)

    saved_user_id = st.session_state.get("otp_user_id")
    saved_email = st.session_state.get("otp_email")

    if not saved_otp:
        return False

    if time.time() > expiry:
        return False

    if (
        user_id.strip().upper() != saved_user_id
        or email.strip().lower() != saved_email
    ):
        return False

    attempts = st.session_state.get("otp_attempts", 0)

    if attempts >= 5:
        return False

    st.session_state["otp_attempts"] = attempts + 1

    return secrets.compare_digest(
        entered_otp.strip(),
        saved_otp
    )
def send_email_otp(receiver_email, otp):

    msg = EmailMessage()

    msg["Subject"] = "Password Reset OTP"
    msg["From"] = st.secrets["email"]["sender"]
    msg["To"] = receiver_email

    msg.set_content(
        f"Your password reset OTP is: {otp}\n"
        "This OTP expires in 5 minutes."
    )

    try:
        stage = "Connecting"
        with smtplib.SMTP(
            "smtp.gmail.com",
            587,
            timeout=30
        ) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            stage = "Gmail Authentication"
            server.login(
                st.secrets["email"]["sender"],
                st.secrets["email"]["password"].replace(" ", "")
            )
            stage = "Sending Email"
            server.send_message(msg)

        return True

    except Exception as e:
        st.error(f"Email Error at {stage}: {type(e).__name__}: {e}")
        return False

def test_gmail_login():

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, timeout=30
        ) as server:

            server.login(
                st.secrets["email"]["sender"],
                st.secrets["email"]["password"].replace(" ", "")
            )

        return "Gmail login successful!"

    except Exception as e:
        return f"{type(e).__name__}: {e}"
with open(CAMPUS_IMAGE, "rb") as image_file:
    campus_base64 = base64.b64encode(
        image_file.read()
    ).decode()

    st.markdown(f"""
    <style>
    .campus-section {{
        background-image:
            linear-gradient(
                rgba(5, 18, 55, 0.55),
                rgba(5, 18, 55, 0.75)
            ),
            url("data:image/png;base64,{campus_base64}") !important;

        background-size: cover;
        background-position: center;
    }}
    </style>
    """, unsafe_allow_html=True)


st.markdown("""
<style>
.stApp {
    background: linear-gradient(120deg, #06245E, #071642, #24106B);
    color: white;
}

.block-container {
    padding-top: 2rem;
}

.login-card {
    background: rgba(255,255,255,0.10);
    border: 1px solid rgba(255,255,255,0.25);
    border-radius: 25px;
    padding: 35px;
    backdrop-filter: blur(18px);
}

.hero-title {
    font-size: 55px;
    font-weight: 800;
    color: white;
}

.gradient-text {
    background: linear-gradient(90deg,#00C6FF,#A855F7);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.subtitle {
    font-size: 22px;
    color: #D7E5FF;
}

.stButton {
    width: 100%;
}

.stButton > button {
    width: 100% !important;
    height: 52px;
    background: linear-gradient(90deg, #008CFF, #A020F0);
    color: white;
    border: none;
    border-radius: 12px;
    font-size: 18px;
    font-weight: bold;
}

div[data-baseweb="input"] input {
    color: white;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(120, 150, 255, 0.45);
    border-radius: 25px;
    padding: 30px;
    backdrop-filter: blur(20px);
    box-shadow:
        0 0 15px rgba(0, 140, 255, 0.20),
        0 0 30px rgba(160, 32, 240, 0.15);
}

div[data-testid="stRadio"] div[role="radiogroup"] {
    display: flex;
    gap: 12px;
}

div[data-testid="stRadio"] div[role="radiogroup"] label {
    background: rgba(255,255,255,0.10);
    border: 1px solid rgba(255,255,255,0.25);
    border-radius: 12px;
    padding: 12px 18px;
    flex: 1;
    justify-content: center;
}

div[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg,#008CFF,#7928CA);
    border: 1px solid #A78BFA;
}

/* MODERN PREMIUM INPUT BOX */

div[data-testid="stTextInput"] [data-baseweb="input"] {
    background: linear-gradient(
        135deg, #102D68, #24145E
    ) !important;

    border: 2px solid #657EFF !important;
    border-radius: 15px !important;

    box-shadow: 0 4px 18px rgba(0,140,255,0.3) !important;
}

div[data-testid="stTextInput"] [data-baseweb="input"] > div {
    background: transparent !important;
}

div[data-testid="stTextInput"] input {
    background: transparent !important;
    color: white !important;
    height: 55px !important;
    font-size: 17px !important;
}

div[data-testid="stTextInput"] input::placeholder {
    color: #B8C9EA !important;
}

div[data-testid="stTextInput"] [data-baseweb="input"]:focus-within {
    border: 2px solid #00C6FF !important;
    box-shadow: 0 0 15px #00C6FF,
                0 0 25px #A020F0 !important;
}

div[data-testid="stCheckbox"] label {
    color: #D7E5FF;
}

.feature-card {
    background: rgba(255,255,255,0.09);
    border: 1px solid rgba(150,170,255,0.30);
    border-radius: 15px;
    padding: 18px 8px;
    min-height: 115px;
    text-align: center;
    color: white;
    backdrop-filter: blur(15px);
    box-shadow: 0 5px 18px rgba(0,0,0,0.15);
}

.campus-section {
    background:
        linear-gradient(
            rgba(5, 18, 55, 0.55),
            rgba(5, 18, 55, 0.75)
        ),
        url("assets/campus.png");

    background-size: cover;
    background-position: center;
    background-repeat: no-repeat;

    border: 1px solid rgba(150, 180, 255, 0.35);
    border-radius: 24px;
    padding: 25px 25px;
    min-height: 380px;
    box-shadow: 0 0 25px rgba(0, 140, 255, 0.2);
}

/* FINAL PREMIUM INPUT OVERRIDE */

div[data-testid="stTextInput"] div[data-baseweb="base-input"] {
    background: #10245A !important;
    border: 2px solid #657EFF !important;
    border-radius: 15px !important;
    box-shadow: 0 4px 18px rgba(0,140,255,0.3) !important;
}

div[data-testid="stTextInput"] input {
    background: transparent !important;
    color: #FFFFFF !important;
    height: 55px !important;
    font-size: 17px !important;
}

div[data-testid="stTextInput"] div[data-baseweb="base-input"]:focus-within {
    border-color: #00C6FF !important;
    box-shadow: 0 0 15px #00C6FF !important;
}
/* PREMIUM DASHBOARD TABLE */

div[data-testid="stDataFrame"] {
    background: rgba(255, 255, 255, 0.06) !important;
    border: 1px solid rgba(129, 140, 248, 0.45) !important;
    border-radius: 16px !important;
    padding: 10px !important;
    box-shadow: 0 5px 20px rgba(0, 0, 0, 0.15);
}

/* TABLE HEADER */

div[data-testid="stDataFrame"] th {
    background: #182D68 !important;
    color: #FFFFFF !important;
}

/* DASHBOARD CHART */

div[data-testid="stVegaLiteChart"] {
    background: rgba(255, 255, 255, 0.06) !important;
    border: 1px solid rgba(129, 140, 248, 0.40) !important;
    border-radius: 16px !important;
    padding: 15px !important;
    box-shadow: 0 5px 20px rgba(0, 0, 0, 0.15);
}

/* TABLE AND CHART SPACING */

div[data-testid="stDataFrame"],
div[data-testid="stVegaLiteChart"] {
    margin-top: 12px;
    margin-bottom: 18px;
}
</style>
""", unsafe_allow_html=True)

def get_student_chatbot_response(question, student_marks):

    question = question.lower().strip()
    # Greeting Response
    if question in ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]:
        return f"Hello! Welcome to {role} Academic Assistant. How can I help you today?"

    if student_marks.empty:
        return "Your academic marks are currently not available."

    # Convert marks into numeric values
    marks_df = student_marks.copy()

    marks_df["marks"] = pd.to_numeric(
        marks_df["marks"], errors="coerce"
    )

    marks_df = marks_df.dropna(subset=["marks"])

    if marks_df.empty:
        return "Your marks are currently not available."

    average = marks_df["marks"].mean()

    # 1. Performance Analysis
    if "performance" in question:

        if average >= 75:
            performance = "Excellent"
            message = "Keep maintaining your good performance!"
        elif average >= 50:
            performance = "Good"
            message = "You are doing well. Keep improving!"
        else:
            performance = "Needs Improvement"
            message = "Focus on regular practice and revision."

        return (
            f"Your Average Marks: {average:.2f}\n"
            f"Performance: {performance}\n"
            f"{message}"
        )

    # 2. Average Marks
    elif "average" in question:
        return f"Your average marks is {average:.2f}."

    # 3. Highest Marks Subject
    elif "highest" in question or "top subject" in question:
        highest = marks_df.loc[marks_df["marks"].idxmax()]

        return (
            f"Your highest scoring subject is "
            f"{highest['subject']} with "
            f"{highest['marks']} marks."
        )

    # 4. Lowest Marks Subject
    elif "lowest" in question:
        lowest = marks_df.loc[marks_df["marks"].idxmin()]

        return (
            f"Your lowest scoring subject is "
            f"{lowest['subject']} with "
            f"{lowest['marks']} marks."
        )

    # 5. Subject-wise Marks
    elif "subject" in question or "marks" in question:
        result = "Here are your subject-wise marks:\n"

        for _, row in marks_df.iterrows():
            result += (
                f"\n• {row['subject']}: "
                f"{row['marks']} marks "
                f"(Semester {row['semester']})"
            )

        return result

    # 6. Semester Details
    elif "semester" in question:
        semesters = marks_df["semester"].dropna().unique()
        return "Your available semesters: " + ", ".join(
            str(s) for s in semesters
        )

    # 7. Study Suggestions
    elif "study" in question or "suggestion" in question:
        if average >= 75:
            return "Great work! Continue your regular revision and practice."
        elif average >= 50:
            return "Revise your subjects regularly and practise more questions."
        else:
            return "Create a regular study timetable and focus on understanding each subject."

    # 8. Dashboard-related questions only
    else:
        return (
            "Sorry! I can answer only questions related "
            "to your Student Performance Dashboard."
        )

def get_admin_chatbot_response(
    question,
    marks_df,
    student_users,
    total_staff,
    total_users,
    mock_results_df,
    mock_tests_df,
    role="Admin",
    
):

    question = question.lower().strip()
    if question in ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]:
        return f"Hello! Welcome to {role} Academic Assistant. How can I help you today?"
    

    if marks_df.empty:
        marks_df = pd.DataFrame(
        columns=[
            "register_number",
            "subject",
            "semester",
            "marks",
            "max_marks"
        ]
    )

    df = marks_df.copy()
    df["marks"] = pd.to_numeric(df["marks"], errors="coerce")
    df["max_marks"] = pd.to_numeric(df["max_marks"], errors="coerce")

    df = df.dropna(subset=["marks", "max_marks"])
    df = df[df["max_marks"] > 0]
    if not df.empty:
        df["percentage"] = (
            df["marks"] / df["max_marks"]
        ) * 100
    else:
        df["percentage"] = pd.Series(dtype=float)
    # PROCESS MOCK TEST RESULTS

    if not mock_results_df.empty and not mock_tests_df.empty:

        mock_df = mock_results_df.copy()

        mock_df["obtained_marks"] = pd.to_numeric(
            mock_df["obtained_marks"], errors="coerce"
        )

        mock_df["max_marks"] = pd.to_numeric(
            mock_df["max_marks"], errors="coerce"
        )

        mock_df = mock_df.dropna(
            subset=["obtained_marks", "max_marks"]
        )

        mock_df = mock_df[mock_df["max_marks"] > 0]

        mock_df = mock_df.merge(
            mock_tests_df[
                ["test_id", "subject", "semester", "test_title"]
            ],
            on="test_id",
            how="left"
        )

        mock_df = mock_df.rename(
            columns={"obtained_marks": "marks"}
        )

        mock_df["percentage"] = (
            mock_df["marks"] / mock_df["max_marks"]
        ) * 100

    else:
        mock_df = pd.DataFrame()
    # COMBINE REGULAR AND MOCK TEST DATA

    if not mock_df.empty:

        mock_df["register_number"] = (
            mock_df["student_id"]
            .astype(str).str.strip().str.upper()
        )

        combined_df = pd.concat(
            [df, mock_df],
            ignore_index=True,
            sort=False
        )

    else:
        combined_df = df.copy()

    # Total Students
    if "total students" in question:
        total = student_users["user_id"].nunique()
        return f"Total Students: {total}"

    # Total Staff
    elif "total staff" in question:
        return f"Total Staff: {total_staff}"

    # Total Users
    elif "total users" in question:
        return f"Total Users: {total_users}"

    # Total Marks Records
    elif "total records" in question or "total marks" in question:
        return f"Total Marks Records: {len(combined_df)}"

    # Subject-wise Average
    elif "subject" in question and "average" in question:
        result = combined_df.groupby("subject")["percentage"].mean()

        return "Subject-wise Average:\n" + "\n".join(
            f"• {subject}: {average:.2f}%"
            for subject, average in result.items()
        )

    # Semester-wise Average
    elif "semester" in question:
        result = combined_df.groupby("semester")["percentage"].mean()

        return "Semester-wise Average:\n" + "\n".join(
            f"• Semester {semester}: {average:.2f}%"
            for semester, average in result.items()
        )

    # Highest Student
    elif "highest student" in question or "top student" in question:
        result = combined_df.groupby("register_number")["percentage"].mean()
        highest = result.idxmax()

        return (
            f"Highest Performing Student: {highest}\n"
            f"Average Percentage: {result.max():.2f}%"
        )

    # Lowest Student
    elif "lowest student" in question:
        result = combined_df.groupby("register_number")["percentage"].mean()
        lowest = result.idxmin()

        return (
            f"Lowest Performing Student: {lowest}\n"
            f"Average Percentage: {result.min():.2f}%"
        )
    # Individual Student Details
    
    elif "reg" in question or "student" in question:
        users = student_users.copy()

        users["user_id"] = (
            users["user_id"].astype(str).str.strip().str.upper()
        )

        matched = users[
            users["user_id"].apply(lambda x: x.lower() in question)
        ]

        if matched.empty:
            return "Please enter a valid Register Number, such as REG001."

        register_number = matched.iloc[0]["user_id"]

        student_data = combined_df[
            combined_df["register_number"].astype(str).str.strip().str.upper()
            == register_number
        ]

        if student_data.empty:
            return f"No marks found for {register_number}."

        # SEPARATE REGULAR SUBJECT MARKS
        subject_data = student_data[
            student_data["test_title"].isna()
            | (student_data["test_title"].astype(str).str.strip() == "")
        ].copy()

        # HIGHEST MARK SUBJECT
        if "highest" in question and "subject" in question:

            if subject_data.empty:
                return f"No regular subject marks found for {register_number}."

            highest_marks = subject_data["percentage"].max()

            highest_subjects = subject_data[
                subject_data["percentage"] == highest_marks
            ]

            result = (
                f"Register Number: {register_number}\n"
                f"Highest Mark: {highest_marks:.2f}%\n"
                "Highest Mark Subject(s):\n"
            )

            for _, row in highest_subjects.iterrows():
                result += (
                    f"• {row['subject']}: "
                    f"{row['marks']}/{row['max_marks']} "
                    f"(Semester {row['semester']})\n"
                )

            return result

        # LOWEST MARK SUBJECT
        elif "lowest" in question and "subject" in question:

            if subject_data.empty:
                return f"No regular subject marks found for {register_number}."

            lowest_marks = subject_data["percentage"].min()

            lowest_subjects = subject_data[
                subject_data["percentage"] == lowest_marks
            ]

            result = (
                f"Register Number: {register_number}\n"
                f"Lowest Mark: {lowest_marks:.2f}%\n"
                "Lowest Mark Subject(s):\n"
            )

            for _, row in lowest_subjects.iterrows():
                result += (
                    f"• {row['subject']}: "
                    f"{row['marks']}/{row['max_marks']} "
                    f"(Semester {row['semester']})\n"
                )

            return result

        # EXISTING INDIVIDUAL STUDENT DETAILS
        average = student_data["percentage"].mean()

        result = "Student Marks:\n"

        for _, row in student_data.iterrows():

            test_title = row.get("test_title", "")

            if pd.notna(test_title) and str(test_title).strip():
                result += (
                    f"\n• Mock Test - {test_title}: "
                    f"{row['marks']}/{row['max_marks']} marks "
                    f"(Semester {row['semester']})"
                )
            else:
                result += (
                    f"\n• {row['subject']}: "
                    f"{row['marks']}/{row['max_marks']} marks "
                    f"(Semester {row['semester']})"
                )

        return (
            f"Register Number: {register_number}\n"
            f"Average: {average:.2f}%\n"
            f"{result}"
        )


    else:
        return (
            "Sorry! I can answer only questions related "
            "to Admin Dashboard and student academic records."
        )

def render_admin_floating_chatbot():
    st.markdown("""
    <style>

    div[data-testid="stPopover"] {
        position: fixed !important;
        width: 60px !important;
        height: 60px !important;
        min-width: 60px !important;
        right: 25px !important;
        bottom: 25px !important;
        left: auto !important;
        top: auto !important;
        z-index: 999999 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: transparent !important;
        padding: 0 !important;
        margin: 0 !important;
    }

    div[data-testid="stPopover"] button {
    width: 60px !important;
    min-width: 60px !important;
    max-width: 60px !important;

    height: 60px !important;
    min-height: 60px !important;
    max-height: 60px !important;

    border-radius: 50% !important;
    padding: 0 !important;

    display: flex !important;
    align-items: center !important;
    justify-content: center !important;

    background: linear-gradient(
        135deg,
        #2563EB,
        #7C3AED
    ) !important;

    color: white !important;
    border: 2px solid #A5B4FC !important;
    font-size: 25px !important;
    box-shadow: 0 5px 25px rgba(99,102,241,0.5) !important;
    }

    div[data-testid="stPopover"] button span {
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
    }
    /* HIDE POPOVER ARROW */
    div[data-testid="stPopover"] button svg,
    div[data-testid="stPopover"] button [data-testid="stIconMaterial"],
    div[data-testid="stPopover"] button [data-testid="stTooltipIcon"],
    div[data-testid="stPopover"] button::after {
        display: none !important;
        visibility: hidden !important;
        content: none !important;
    }

    </style>
    """, unsafe_allow_html=True)
    if "admin_chat_history" not in st.session_state:
        st.session_state["admin_chat_history"] = []

    with st.popover("💬"):

        st.markdown("### 💬 Admin Academic Assistant")

        admin_users = pd.read_csv(
            USERS_FILE, dtype=str
        ).fillna("")

        admin_student_users = admin_users[
            admin_users["role"].str.lower() == "student"
        ].copy()

        admin_marks_file = DATA_DIR / "marks.csv"

        if admin_marks_file.exists():
            admin_chat_marks = pd.read_csv(
                admin_marks_file, dtype=str
            ).fillna("")
        else:
            admin_chat_marks = pd.DataFrame()

        for chat in st.session_state["admin_chat_history"]:
            with st.chat_message(chat["role"]):
                st.markdown(chat["content"])

        question = st.text_input(
            "Ask your question",
            key="admin_float_question"
        )

        send_col, clear_col = st.columns([1,1])

        with send_col:
            send_clicked = st.button(
                "Send",
                key="admin_float_send",
                use_container_width=True
            )

        with clear_col:
            clear_clicked = st.button(
                "🗑️ Clear",
                key="admin_float_clear",
                use_container_width=True
            )

        if clear_clicked:
            st.session_state["admin_chat_history"] = []
            st.rerun()

        if send_clicked and question.strip():

            st.session_state["admin_chat_history"].append({
                "role": "user",
                "content": question
            })

            total_staff_count = (
                admin_users["role"].str.lower() == "staff"
            ).sum()

            total_users_count = len(admin_users)

            admin_mock_results_file = DATA_DIR / "mock_results.csv"
            admin_mock_tests_file = DATA_DIR / "mock_tests.csv"

            if admin_mock_results_file.exists():
                admin_chat_mock_results = pd.read_csv(
                    admin_mock_results_file, dtype=str
                ).fillna("")
            else:
                admin_chat_mock_results = pd.DataFrame()

            if admin_mock_tests_file.exists():
                admin_chat_mock_tests = pd.read_csv(
                    admin_mock_tests_file, dtype=str
                ).fillna("")
            else:
                admin_chat_mock_tests = pd.DataFrame()

            answer = get_admin_chatbot_response(
                question,
                admin_chat_marks,
                admin_student_users,
                total_staff_count,
                total_users_count,
                admin_chat_mock_results,
                admin_chat_mock_tests
            )

            st.session_state["admin_chat_history"].append({
                "role": "assistant",
                "content": answer
            })

            st.rerun()


def render_staff_floating_chatbot():

    st.markdown("""
    <style>
    div[data-testid="stPopover"] {
        position: fixed !important;
        width: 60px !important;
        height: 60px !important;
        min-width: 60px !important;
        right: 25px !important;
        bottom: 25px !important;
        left: auto !important;
        top: auto !important;
        z-index: 999999 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: transparent !important;
        padding: 0 !important;
        margin: 0 !important;
    }

    div[data-testid="stPopover"] button {
        width: 60px !important;
        min-width: 60px !important;
        max-width: 60px !important;
        height: 60px !important;
        min-height: 60px !important;
        max-height: 60px !important;
        border-radius: 50% !important;
        padding: 0 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: linear-gradient(
            135deg, #2563EB, #7C3AED
        ) !important;
        color: white !important;
        border: 2px solid #A5B4FC !important;
        font-size: 25px !important;
        box-shadow: 0 5px 25px rgba(99,102,241,0.5) !important;
    }

    div[data-testid="stPopover"] button span {
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
    }

    div[data-testid="stPopover"] button svg,
    div[data-testid="stPopover"] button [data-testid="stIconMaterial"],
    div[data-testid="stPopover"] button [data-testid="stTooltipIcon"],
    div[data-testid="stPopover"] button::after {
        display: none !important;
        visibility: hidden !important;
        content: none !important;
    }
    </style>
    """, unsafe_allow_html=True)

    if "staff_chat_history" not in st.session_state:
        st.session_state["staff_chat_history"] = []

    with st.popover("💬"):

        st.markdown("### 💬 Staff Academic Assistant")

        staff_users = pd.read_csv(
            USERS_FILE, dtype=str
        ).fillna("")

        staff_student_users = staff_users[
            staff_users["role"].str.lower() == "student"
        ].copy()

        staff_marks_file = DATA_DIR / "marks.csv"

        if staff_marks_file.exists():
            staff_chat_marks = pd.read_csv(
                staff_marks_file, dtype=str
            ).fillna("")
        else:
            staff_chat_marks = pd.DataFrame()

        for chat in st.session_state["staff_chat_history"]:
            with st.chat_message(chat["role"]):
                st.markdown(chat["content"])

        question = st.text_input(
            "Ask your question",
            key="staff_float_question"
        )

        send_col, clear_col = st.columns(2)

        with send_col:
            send_clicked = st.button(
                "Send",
                key="staff_float_send",
                use_container_width=True
            )

        with clear_col:
            clear_clicked = st.button(
                "🗑️ Clear",
                key="staff_float_clear",
                use_container_width=True
            )

        if clear_clicked:
            st.session_state["staff_chat_history"] = []
            st.rerun()

        if send_clicked and question.strip():

            st.session_state["staff_chat_history"].append({
                "role": "user",
                "content": question
            })

            total_staff_count = (
                staff_users["role"].str.lower() == "staff"
            ).sum()

            total_users_count = len(staff_users)

            staff_mock_results_file = DATA_DIR / "mock_results.csv"
            staff_mock_tests_file = DATA_DIR / "mock_tests.csv"

            if staff_mock_results_file.exists():
                staff_chat_mock_results = pd.read_csv(
                    staff_mock_results_file, dtype=str
                ).fillna("")
            else:
                staff_chat_mock_results = pd.DataFrame()

            if staff_mock_tests_file.exists():
                staff_chat_mock_tests = pd.read_csv(
                    staff_mock_tests_file, dtype=str
                ).fillna("")
            else:
                staff_chat_mock_tests = pd.DataFrame()

            answer = get_admin_chatbot_response(
                question,
                staff_chat_marks,
                staff_student_users,
                total_staff_count,
                total_users_count,
                staff_chat_mock_results,
                staff_chat_mock_tests,
                role="Staff"
            )

            st.session_state["staff_chat_history"].append({
                "role": "assistant",
                "content": answer
            })

            st.rerun()

def render_student_floating_chatbot():

    st.markdown("""
    <style>
    div[data-testid="stPopover"] {
        position: fixed !important;
        width: 60px !important;
        height: 60px !important;
        min-width: 60px !important;
        right: 25px !important;
        bottom: 25px !important;
        left: auto !important;
        top: auto !important;
        z-index: 999999 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: transparent !important;
        padding: 0 !important;
        margin: 0 !important;
    }

    div[data-testid="stPopover"] button {
        width: 60px !important;
        min-width: 60px !important;
        max-width: 60px !important;
        height: 60px !important;
        min-height: 60px !important;
        max-height: 60px !important;
        border-radius: 50% !important;
        padding: 0 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: linear-gradient(
            135deg, #2563EB, #7C3AED
        ) !important;
        color: white !important;
        border: 2px solid #A5B4FC !important;
        font-size: 25px !important;
        box-shadow: 0 5px 25px rgba(99,102,241,0.5) !important;
    }

    div[data-testid="stPopover"] button span {
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
    }

    div[data-testid="stPopover"] button svg,
    div[data-testid="stPopover"] button [data-testid="stIconMaterial"],
    div[data-testid="stPopover"] button [data-testid="stTooltipIcon"],
    div[data-testid="stPopover"] button::after {
        display: none !important;
        visibility: hidden !important;
        content: none !important;
    }
    </style>
    """, unsafe_allow_html=True)

    if "student_chat_history" not in st.session_state:
        st.session_state["student_chat_history"] = []

    with st.popover("💬"):

        st.markdown("### 💬 Student Academic Assistant")

        student_marks_file = DATA_DIR / "marks.csv"

        if student_marks_file.exists():
            student_chat_marks = pd.read_csv(
                student_marks_file, dtype=str
            ).fillna("")
        else:
            student_chat_marks = pd.DataFrame()

        for chat in st.session_state["student_chat_history"]:
            with st.chat_message(chat["role"]):
                st.markdown(chat["content"])

        question = st.text_input(
            "Ask your question",
            key="student_float_question"
        )

        send_col, clear_col = st.columns(2)

        with send_col:
            send_clicked = st.button(
                "Send",
                key="student_float_send",
                use_container_width=True
            )

        with clear_col:
            clear_clicked = st.button(
                "🗑️ Clear",
                key="student_float_clear",
                use_container_width=True
            )

        if clear_clicked:
            st.session_state["student_chat_history"] = []
            st.rerun()

        if send_clicked and question.strip():

            st.session_state["student_chat_history"].append({
                "role": "user",
                "content": question
            })

            student_register = str(
                st.session_state["logged_user"]
            ).strip()

            student_chat_marks = student_chat_marks[
                student_chat_marks["register_number"].astype(str).str.strip()
                == student_register
            ].copy() if not student_chat_marks.empty else student_chat_marks

            answer = get_student_chatbot_response(
                question,
                student_chat_marks
            )

            st.session_state["student_chat_history"].append({
                "role": "assistant",
                "content": answer
            })

            st.rerun()



def get_staff_chatbot_response(question, marks_df, student_users):

    question = question.lower().strip()
    if question in ["hi", "hello", "hey", "good morning", "good afternoon", "good evening"]:
         return "Hello! Welcome to staff Academic Assistant. How can I help you today?"
    

    if marks_df.empty:
        return "No student academic records are currently available."

    df = marks_df.copy()

    df["marks"] = pd.to_numeric(df["marks"], errors="coerce")
    df["max_marks"] = pd.to_numeric(df["max_marks"], errors="coerce")

    df = df.dropna(subset=["marks", "max_marks"])
    df = df[df["max_marks"] > 0]

    if df.empty:
        return "Valid student marks are not available."

    df["percentage"] = df["marks"] / df["max_marks"] * 100

    # Total Students
    if "total students" in question:
        total = student_users["user_id"].nunique()
        return f"Total Students: {total}"

    # Total Marks Records
    elif "total records" in question or "total marks" in question:
        return f"Total Marks Records: {len(df)}"

    # Subject-wise Average
    elif "subject" in question and "average" in question:
        result = df.groupby("subject")["percentage"].mean()
        return "Subject-wise Average:\n" + "\n".join(
            f"• {subject}: {average:.2f}%"
            for subject, average in result.items()
        )

    # Semester-wise Average
    elif "semester" in question:
        result = df.groupby("semester")["percentage"].mean()
        return "Semester-wise Average:\n" + "\n".join(
            f"• Semester {semester}: {average:.2f}%"
            for semester, average in result.items()
        )

    # Highest Scoring Student
    elif "highest student" in question or "top student" in question:
        result = df.groupby("register_number")["percentage"].mean()
        highest = result.idxmax()
        return (
            f"Highest Performing Student: {highest}\n"
            f"Average Percentage: {result.max():.2f}%"
        )

    # Lowest Scoring Student
    elif "lowest student" in question:
        result = df.groupby("register_number")["percentage"].mean()
        lowest = result.idxmin()
        return (
            f"Lowest Performing Student: {lowest}\n"
            f"Average Percentage: {result.min():.2f}%"
        )

    # Student Details
    elif "reg" in question or "student" in question:
        users = student_users.copy()

        users["user_id"] = (
            users["user_id"].astype(str).str.strip().str.upper()
        )

        matched = users[
            users["user_id"].apply(
                lambda x: x.lower() in question
            )
        ]

        if matched.empty:
            return "Please include a valid Student Register Number, such as REG001."

        register_number = matched.iloc[0]["user_id"]

        student_data = df[
            df["register_number"].astype(str).str.strip().str.upper()
            == register_number
        ]

        if student_data.empty:
            return f"No marks found for {register_number}."

        average = student_data["percentage"].mean()

        result = "Student Marks:\n"

        for _, row in student_data.iterrows():
            result += (
                f"\n• {row['subject']}: {row['marks']} marks "
                f"(Semester {row['semester']})"
            )

        return (
            f"Register Number: {register_number}\n"
            f"Average: {average:.2f}%\n"
            f"{result}"
        )

    else:
        return (
            "Sorry! I can answer only questions related "
            "to Staff Academic Dashboard and student records."
        )

if st.session_state.get("logged_in", False):
    if st.session_state["logged_role"].lower() == "admin":

        # PREMIUM ADMIN SIDEBAR

        st.sidebar.markdown("""
        <style>

        section[data-testid="stSidebar"] {
            background: linear-gradient(
                160deg,
                #020617 0%,
                #0B1645 50%,
                #241052 100%
            );
            border-right: 1px solid rgba(129,140,248,0.35);
        }

        section[data-testid="stSidebar"] > div {
            padding: 25px 18px;
        }

        .sidebar-logo {
            width: 65px;
            height: 65px;
            margin: 5px auto 15px auto;
            border-radius: 20px;
            background: linear-gradient(
                135deg, #2563EB, #7C3AED
            );
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 34px;
            box-shadow: 0 0 25px rgba(99,102,241,0.4);
        }

        .sidebar-title {
            text-align: center;
            color: #FFFFFF;
            font-size: 23px;
            font-weight: 800;
            line-height: 1.4;
            margin-bottom: 5px;
        }

        .sidebar-subtitle {
            text-align: center;
            color: #A5B4FC;
            font-size: 12px;
            letter-spacing: 2px;
            margin-bottom: 35px;
        }

        .sidebar-section {
            color: #818CF8;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 2px;
            margin: 20px 0 12px 8px;
        }

        .nav-active {
            background: linear-gradient(
                100deg, #2563EB, #6D28D9
            );
            color: white;
            padding: 15px;
            border-radius: 14px;
            font-size: 15px;
            font-weight: 700;
            margin-bottom: 12px;
            border: 1px solid rgba(191,219,254,0.35);
            box-shadow: 0 5px 18px rgba(37,99,235,0.3);
        }

        .nav-item {
            color: #CBD5E1;
            padding: 14px;
            font-size: 15px;
            font-weight: 600;
            border-radius: 14px;
            margin-bottom: 10px;
            border: 1px solid transparent;
            transition: all 0.3s ease;
            cursor: pointer;
        }

        .nav-item:hover {
            background: linear-gradient(
                100deg,
                rgba(37,99,235,0.35),
                rgba(124,58,237,0.35)
            );
            color: #FFFFFF;
            border: 1px solid #818CF8;
            transform: translateX(6px);
            box-shadow: 0 4px 15px rgba(99,102,241,0.25);
        }

        div[data-testid="stSidebar"] div.stButton > button {
            background: linear-gradient(
                100deg, #1D4ED8, #6D28D9
            );
            color: white;
            border: 1px solid #818CF8;
            border-radius: 12px;
            padding: 12px;
            font-weight: 700;
            transition: all 0.3s ease;
        }

        div[data-testid="stSidebar"] div.stButton > button:hover {
            background: linear-gradient(
                100deg, #7C3AED, #2563EB
            ) !important;
            color: white !important;
            border: 1px solid #C4B5FD !important;
            box-shadow: 0 0 20px rgba(99,102,241,0.65) !important;
        }

        .sidebar-footer {
            margin-top: 45px;
            padding: 16px 10px;
            border-top: 1px solid rgba(129,140,248,0.25);
            text-align: center;
            color: #A5B4FC;
            font-size: 11px;
            letter-spacing: 1px;
        }

        .sidebar-footer span {
            color: #818CF8;
            font-weight: 700;
        }
        /* ADMIN NAVIGATION BUTTON */
        section[data-testid="stSidebar"] div.stButton > button[kind="secondary"] {
            background: transparent !important;
            color: #CBD5E1 !important;
            border: 1px solid transparent !important;
            border-radius: 14px !important;
            padding: 14px !important;
            font-size: 15px !important;
            font-weight: 600 !important;
            transition: all 0.3s ease !important;
        }

        /* ADMIN NAVIGATION HOVER */
        section[data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover {
            background: linear-gradient(
                100deg,
                rgba(37,99,235,0.35),
                rgba(124,58,237,0.35)
            ) !important;
            color: #FFFFFF !important;
            border: 1px solid #818CF8 !important;
            transform: translateX(6px);
            box-shadow: 0 4px 15px rgba(99,102,241,0.25) !important;
        }

        /* ACTIVE ADMIN NAVIGATION */
        section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
            background: linear-gradient(
                100deg, #2563EB, #6D28D9
            ) !important;
            color: white !important;
            border: 1px solid rgba(191,219,254,0.35) !important;
            border-radius: 14px !important;
            font-size: 15px !important;
            font-weight: 700 !important;
            box-shadow: 0 5px 18px rgba(37,99,235,0.3) !important;
        }

        </style>

        <div class="sidebar-logo">🛡️</div>

        <div class="sidebar-title">
            Student<br>Performance Portal
        </div>

        <div class="sidebar-subtitle">
            ADMIN CONTROL PANEL
        </div>

        <div class="sidebar-section">
            MAIN MENU
        </div>
         """, unsafe_allow_html=True)

        # ADMIN ACTIVE PAGE
        current_admin_page = st.session_state.get(
            "admin_page", "dashboard"
        )

        # DASHBOARD BUTTON
        if st.sidebar.button(
            "🏠 Dashboard",
            use_container_width=True,
            key="admin_dashboard_nav",
            type="primary" if current_admin_page == "dashboard" else "secondary"
        ):
            st.session_state["admin_page"] = "dashboard"
            st.rerun()

        # PREDICTION BUTTON
        if st.sidebar.button(
            "🔮 Prediction",
            use_container_width=True,
            key="admin_prediction_nav",
            type="primary" if current_admin_page == "prediction" else "secondary"
        ):
            st.session_state["admin_page"] = "prediction"
            st.rerun()

        

        # SIDEBAR FOOTER
        st.sidebar.markdown("""
        <div class="sidebar-footer">
            POWERED BY<br>
            <span>STUDENT PERFORMANCE PORTAL</span>
        </div>
        """, unsafe_allow_html=True)

        st.sidebar.divider()
        
        if st.sidebar.button("🚪 Logout", use_container_width=True):
            st.session_state["logged_in"] = False
            st.session_state.pop("logged_user", None)
            st.session_state.pop("logged_role", None)
            st.rerun()

        # ADMIN PREDICTION PAGE

        if st.session_state.get("admin_page", "dashboard") == "prediction":

            st.markdown("""
                <h1 style='color:#FFFFFF;'>🔮 Student Performance Prediction</h1>
                <p style='color:#BFD7FF;'>
                    Predict Student Academic Performance
                </p>
            """, unsafe_allow_html=True)

            st.divider()

            # LOAD STUDENT DATA

            prediction_users = pd.read_csv(
                USERS_FILE, dtype=str
            ).fillna("")

            prediction_students = prediction_users[
                prediction_users["role"].str.lower() == "student"
            ].copy()

            prediction_marks_file = DATA_DIR / "marks.csv"

            if prediction_marks_file.exists():
                prediction_marks = pd.read_csv(
                    prediction_marks_file
                ).fillna("")
            else:
                prediction_marks = pd.DataFrame()

            st.subheader("🎓 Select Student")

            if not prediction_students.empty:

                selected_student = st.selectbox(
                    "Select Register Number",
                    prediction_students["user_id"].tolist(),
                    key="admin_prediction_student"
                )

            else:
                st.warning("No student records available.")
                st.stop()

            
            if not prediction_marks.empty:

                prediction_marks["register_number"] = (
                    prediction_marks["register_number"].astype(str).str.strip()
                )

                student_prediction_data = prediction_marks[
                    prediction_marks["register_number"] == str(selected_student)
                ].copy()

                if not student_prediction_data.empty:

                    student_prediction_data["marks"] = pd.to_numeric(
                        student_prediction_data["marks"],
                        errors="coerce"
                    )

                    student_prediction_data["max_marks"] = pd.to_numeric(
                        student_prediction_data["max_marks"],
                        errors="coerce"
                    )

                    student_prediction_data = student_prediction_data.dropna(
                        subset=["marks", "max_marks"]
                    )
                    student_prediction_data = student_prediction_data[
                        student_prediction_data["max_marks"] > 0
                    ]

                    st.subheader("📊 Student Marks Analysis")


                    student_prediction_data["percentage"] = (
                        student_prediction_data["marks"]
                        / student_prediction_data["max_marks"]
                    ) * 100

                    semester_average = (
                        student_prediction_data
                        .groupby("semester")["percentage"]
                        .mean()
                        .reset_index()
                    )

                    st.subheader("📈 Semester-wise Performance")

                    semester_chart = alt.Chart(
                        semester_average
                    ).mark_bar(
                        cornerRadiusTopLeft=10,
                        cornerRadiusTopRight=10
                    ).encode(
                        x=alt.X(
                            "semester:O",
                            title="Semester",
                            axis=alt.Axis(
                                labelColor="white",
                                titleColor="white"
                            )
                        ),
                        y=alt.Y(
                            "percentage:Q",
                            title="Performance (%)",
                            scale=alt.Scale(domain=[0, 100]),
                            axis=alt.Axis(
                                labelColor="white",
                                titleColor="white"
                            )
                        ),
                        color=alt.Color(
                            "semester:O",
                            scale=alt.Scale(
                                range=[
                                    "#38BDF8",
                                    "#818CF8",
                                    "#A78BFA",
                                    "#22D3EE",
                                    "#C084FC",
                                    "#6366F1"
                                ]
                            ),
                            legend=None
                        ),
                        tooltip=[
                            "semester",
                            alt.Tooltip(
                                "percentage:Q",
                                format=".2f"
                            )
                        ]
                    ).properties(
                        height=380
                    ).configure_view(
                        stroke="transparent"
                    ).configure_axis(
                        gridColor="rgba(255,255,255,0.10)"
                    ).configure(
                        background="transparent"
                    )

                    st.altair_chart(
                        semester_chart,
                        use_container_width=True
                    )


                    if len(semester_average) >= 2:

                        semester_average["semester"] = pd.to_numeric(
                            semester_average["semester"],
                            errors="coerce"
                        )

                        semester_average = semester_average.dropna()

                        semester_average = (
                            semester_average
                            .groupby("semester", as_index=False)["percentage"]
                            .mean()
                            .sort_values("semester")
                        )

                        if len(semester_average) >= 2:

                            X = semester_average[["semester"]]
                            y = semester_average["percentage"]

                            prediction_model = LinearRegression()
                            prediction_model.fit(X, y)

                            next_semester = int(
                                semester_average["semester"].max()
                            ) + 1

                            predicted_percentage = prediction_model.predict(
                                pd.DataFrame({"semester": [next_semester]})
                            )[0]

                            predicted_percentage = max(
                                0, min(100, predicted_percentage)
                            )

                            st.subheader("🔮 Next Semester Prediction")

                            st.metric(
                                "Predicted Percentage",
                                f"{predicted_percentage:.2f}%"
                            )
                            if predicted_percentage >= 75:
                                prediction_category = "Excellent"
                            elif predicted_percentage >= 50:
                                prediction_category = "Good"
                            else:
                                prediction_category = "Needs Improvement"

                            st.success(
                                f"Predicted Performance: {prediction_category}"
                            )

                            st.info(
                                "This prediction is calculated using "
                                "Linear Regression based on the student's "
                                "previous semester average percentages. "
                                "It is an estimated result, not a guaranteed score."
                            )

                        else:
                            st.warning("Not enough valid semester data.")

                    else:
                        st.warning(
                            "At least two semesters of marks are required for prediction."
                        )


                    st.dataframe(
                        student_prediction_data,
                        use_container_width=True
                    )

                else:
                    st.warning("No marks found for this student.")

            else:
                st.warning("Marks data is not available.")
            render_admin_floating_chatbot()    
            st.stop()


        
        st.markdown("""
        <h1 style='color:#FFFFFF;'>🛡️ Admin Dashboard</h1>
        <p style='color:#BFD7FF;'>Welcome to Administration Portal</p>
        """, unsafe_allow_html=True)

        st.divider()
        st.subheader("📊 Admin Overview")

        users = pd.read_csv(USERS_FILE, dtype=str).fillna("")

        total_students = (users["role"].str.lower() == "student").sum()
        total_staff = (users["role"].str.lower() == "staff").sum()
        total_users = len(users)

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Total Students", total_students)

        with col2:
            st.metric("Total Staff", total_staff)

        with col3:
            st.metric("Total Users", total_users)

        st.divider()
        st.subheader("👥 All User Details")

        st.dataframe(
            users[["user_id", "name", "email", "role"]],
            use_container_width=True,
            hide_index=True
        )

        st.divider()
        st.subheader("📈 Student Performance Report")

        admin_marks_file = DATA_DIR / "marks.csv"

        if admin_marks_file.exists():
            marks_df = pd.read_csv(
                admin_marks_file,
                dtype=str
            ).fillna("")

            if not marks_df.empty:

                marks_df["marks"] = pd.to_numeric(
                    marks_df["marks"], errors="coerce"
                )

                marks_df["max_marks"] = pd.to_numeric(
                    marks_df["max_marks"], errors="coerce"
                )

                marks_df = marks_df.dropna(
                    subset=["marks", "max_marks"]
                )

                marks_df["percentage"] = (
                    marks_df["marks"] / marks_df["max_marks"]
                ) * 100

                report = marks_df.groupby(
                    "register_number"
                )["percentage"].mean().reset_index()

                report = report.merge(
                    users[["user_id", "name"]],
                    left_on="register_number",
                    right_on="user_id",
                    how="left"
                )

                report["Performance"] = report["percentage"].apply(
                    lambda x: "Excellent" if x >= 75
                    else "Good" if x >= 60
                    else "Needs Improvement"
                )

                report = report.rename(columns={
                    "register_number": "Register Number",
                    "name": "Student Name",
                    "percentage": "Average Percentage"
                })

                st.dataframe(
                    report[
                        ["Register Number", "Student Name",
                         "Average Percentage", "Performance"]
                    ],
                    use_container_width=True,
                    hide_index=True
                )
                pdf_file = generate_performance_pdf(report)

                st.download_button(
                    label="📥 Download Performance Report (PDF)",
                    data=pdf_file,
                    file_name="Student_Performance_Report.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
                excel_file = generate_performance_excel(report)

                st.download_button(
                    label="📊 Download Performance Report (Excel)",
                    data=excel_file,
                    file_name="Student_Performance_Report.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

                st.divider()
                st.subheader("📊 Performance Summary")

                performance_counts = (
                    report["Performance"]
                    .value_counts()
                    .reindex(
                        ["Excellent", "Good", "Needs Improvement"],
                        fill_value=0
                    )
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric("Excellent", int(performance_counts["Excellent"]))

                with col2:
                    st.metric("Good", int(performance_counts["Good"]))

                with col3:
                    st.metric(
                        "Needs Improvement",
                        int(performance_counts["Needs Improvement"])
                    )

                    performance_chart_data = (
                    performance_counts
                    .rename_axis("Performance")
                    .reset_index(name="Students")
                )

                performance_chart = alt.Chart(
                    performance_chart_data
                ).mark_bar(
                    cornerRadiusTopLeft=8,
                    cornerRadiusTopRight=8
                ).encode(
                    x=alt.X(
                        "Performance:N",
                        sort=["Excellent", "Good", "Needs Improvement"],
                        axis=alt.Axis(
                            title="Performance",
                            labelColor="#D7E5FF",
                            titleColor="#FFFFFF"
                        )
                    ),
                    y=alt.Y(
                        "Students:Q",
                        title="Number of Students",
                        axis=alt.Axis(
                            labelColor="#D7E5FF",
                            titleColor="#FFFFFF"
                        )
                    ),
                    color=alt.Color(
                        "Performance:N",
                        scale=alt.Scale(
                            domain=["Excellent", "Good", "Needs Improvement"],
                            range=["#34D399", "#38BDF8", "#F472B6"]
                        ),
                        legend=None
                    ),
                    tooltip=["Performance", "Students"]
                ).properties(
                    height=300,
                    background="transparent"
                ).configure_view(
                    strokeOpacity=0
                )

                st.altair_chart(
                    performance_chart,
                    use_container_width=True
                )
                st.divider()
                st.subheader("📚 Student-wise Subject Performance")

                student_list = marks_df["register_number"].unique()

                selected_student = st.selectbox(
                    "Select Student",
                    student_list
                )
                student_subjects = marks_df[
                    marks_df["register_number"] == selected_student
                ].copy()

                student_subjects["subject"] = (
                    student_subjects["subject"].astype(str).str.strip()
                )
                subject_colors = {
                    "Tamil": "#38BDF8",
                    "English": "#818CF8",
                    "Python": "#A78BFA",
                    "Computer Networks": "#22D3EE",
                    "Java": "#C084FC",
                    "Data Structure Analysis": "#6366F1"
                }

                chart_layers = []

                for subject, bar_color in subject_colors.items():

                    subject_data = student_subjects[
                        student_subjects["subject"] == subject
                    ]

                    layer = alt.Chart(subject_data).mark_bar(
                        color=bar_color,
                        cornerRadiusTopLeft=8,
                        cornerRadiusTopRight=8
                    ).encode(
                        x=alt.X(
                            "subject:N",
                            sort=[
                                "Tamil",
                                "English",
                                "Python",
                                "Computer Networks",
                                "Java",
                                "Data Structure Analysis"
                            ],
                            axis=alt.Axis(
                                title="Subjects",
                                labelAngle=-25,
                                labelColor="#D7E5FF",
                                titleColor="#FFFFFF"
                            )
                        ),
                        y=alt.Y(
                            "marks:Q",
                            scale=alt.Scale(domain=[0, 100]),
                            axis=alt.Axis(
                                title="Marks",
                                labelColor="#D7E5FF",
                                titleColor="#FFFFFF"
                            )
                        ),
                        tooltip=["subject", "marks"]
                    )

                    chart_layers.append(layer)

                subject_chart = alt.layer(*chart_layers).properties(
                    height=350,
                    background="transparent"
                ).configure_view(
                    strokeOpacity=0
                ).configure(
                    axis=alt.Axis(
                        gridColor="#344675",
                        domainColor="#657EFF",
                        tickColor="#657EFF"
                    )
                )

                st.altair_chart(
                    subject_chart,
                    use_container_width=True
                )
                st.divider()
                st.subheader("📅 Semester-wise Performance Report")

                semester_list = sorted(
                    marks_df["semester"].unique(),
                    key=lambda x: int(x)
                )

                selected_semester = st.selectbox(
                    "Select Semester",
                    semester_list,
                    key="admin_semester"
                )
                semester_marks = marks_df[
                    marks_df["semester"] == str(selected_semester)
                ].copy()

                semester_report = semester_marks.groupby(
                    "register_number"
                )["percentage"].mean().reset_index()

                semester_report = semester_report.merge(
                    users[["user_id", "name"]],
                    left_on="register_number",
                    right_on="user_id",
                    how="left"
                )

                semester_report = semester_report.rename(columns={
                    "register_number": "Register Number",
                    "name": "Student Name",
                    "percentage": "Average Percentage"
                })

                st.dataframe(
                    semester_report[
                        ["Register Number", "Student Name",
                         "Average Percentage"]
                    ],
                    use_container_width=True,
                    hide_index=True
                )
                st.subheader("📊 Semester Performance Chart")
                semester_chart = alt.Chart(semester_report).mark_bar(
                    cornerRadiusTopLeft=8,
                    cornerRadiusTopRight=8
                ).encode(
                    x=alt.X(
                        "Register Number:N",
                        scale=alt.Scale(
                            paddingInner=0.25,
                            paddingOuter=0.3
                        ),
                        axis=alt.Axis(
                            title="Register Number",
                            labelColor="#D7E5FF",
                            titleColor="#FFFFFF"
                        )
                    ),
                    y=alt.Y(
                        "Average Percentage:Q",
                        scale=alt.Scale(domain=[0, 100]),
                        axis=alt.Axis(
                            title="Average Percentage",
                            labelColor="#D7E5FF",
                            titleColor="#FFFFFF"
                        )
                    ),
                    color=alt.Color(
                        "Register Number:N",
                        scale=alt.Scale(
                            scheme="turbo"
                        ),
                        legend=None
                    ),
                    tooltip=[
                        "Register Number",
                        "Average Percentage"
                    ]
                ).properties(
                    height=350,
                    width=900,
                    background="transparent"
                ).configure_view(
                    strokeOpacity=0
                )

                st.altair_chart(
                    semester_chart,
                    use_container_width=True
                )

            else:
                st.info("No student marks available.")

        else:
            st.info("Marks file not found.")
        st.divider()

        st.markdown("### 📝 Mock Test Approval")

        mock_tests_file = DATA_DIR / "mock_tests.csv"

        if mock_tests_file.exists():

            admin_tests = pd.read_csv(
                mock_tests_file,
                dtype=str
            ).fillna("")

            if not admin_tests.empty:

                pending_tests = admin_tests[
                    admin_tests["status"].str.lower() == "pending"
                ]

                st.metric(
                    "Pending Mock Tests",
                    len(pending_tests)
                )

                if not pending_tests.empty:

                    st.markdown("#### ⏳ Tests Waiting for Approval")

                    st.dataframe(
                        pending_tests[
                            [
                                "test_id",
                                "test_title",
                                "subject",
                                "semester",
                                "staff_id",
                                "status"
                            ]
                        ],
                        use_container_width=True,
                        hide_index=True
                    )

                    st.markdown("#### ✅ Review Mock Tests")

                    for index, test in pending_tests.iterrows():

                        st.markdown(f"**{test['test_title']}**")
                        with st.expander("📖 View Questions & Answers"):

                            mock_questions_file = DATA_DIR / "mock_questions.csv"

                            if mock_questions_file.exists():

                                questions_df = pd.read_csv(
                                    mock_questions_file,
                                    dtype=str
                                ).fillna("")

                                test_questions = questions_df[
                                    questions_df["test_id"] == test["test_id"]
                                ]

                                if not test_questions.empty:

                                    for q_index, question in test_questions.iterrows():

                                        st.markdown(
                                            f"**Question {q_index + 1}:** "
                                            f"{question['question_text']}"
                                        )

                                        st.write(
                                            f"Maximum Marks: {question['marks']}"
                                        )

                                        st.write(
                                            f"Model Answer: {question['model_answer']}"
                                        )

                                        st.write(
                                            f"Important Keywords: {question['keywords']}"
                                        )

                                        st.divider()

                                else:
                                    st.info("No questions added to this test.")

                            else:
                                st.info("Questions file not found.")

                        col1, col2 = st.columns(2)

                        with col1:
                            if st.button(
                                "✅ Approve",
                                key=f"approve_{test['test_id']}",
                                use_container_width=True
                            ):

                                admin_tests.loc[
                                    admin_tests["test_id"] == test["test_id"],
                                    "status"
                                ] = "Approved"

                                admin_tests.to_csv(
                                    mock_tests_file,
                                    index=False
                                )

                                st.success("Mock Test Approved!")
                                st.rerun()

                        with col2:
                            if st.button(
                                "❌ Reject",
                                key=f"reject_{test['test_id']}",
                                use_container_width=True
                            ):

                                admin_tests.loc[
                                    admin_tests["test_id"] == test["test_id"],
                                    "status"
                                ] = "Rejected"

                                admin_tests.to_csv(
                                    mock_tests_file,
                                    index=False
                                )

                                st.warning("Mock Test Rejected!")
                                st.rerun()

                        st.divider()

                else:
                    st.success("No Pending Mock Tests.")

            else:
                st.info("No Mock Tests created yet.")

        else:
            st.info("No Mock Tests created yet.")
        render_admin_floating_chatbot()

    elif st.session_state["logged_role"].lower() == "staff":


        # PREMIUM STAFF SIDEBAR

        st.sidebar.markdown("""
        <style>

        /* SIDEBAR BACKGROUND */
        section[data-testid="stSidebar"] {
            background: linear-gradient(
                160deg,
                #020617 0%,
                #0B1645 50%,
                #241052 100%
            );
            border-right: 1px solid rgba(129,140,248,0.35);
        }

        /* SIDEBAR CONTENT */
        section[data-testid="stSidebar"] > div {
            padding: 25px 18px;
        }

        /* LOGO */
        .sidebar-logo {
            width: 65px;
            height: 65px;
            margin: 5px auto 15px auto;
            border-radius: 20px;
            background: linear-gradient(
                135deg, #2563EB, #7C3AED
            );
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 34px;
            box-shadow: 0 0 25px rgba(99,102,241,0.4);
        }

        /* TITLE */
        .sidebar-title {
            text-align: center;
            color: #FFFFFF;
            font-size: 23px;
            font-weight: 800;
            line-height: 1.4;
            margin-bottom: 5px;
        }

        .sidebar-subtitle {
            text-align: center;
            color: #A5B4FC;
            font-size: 12px;
            letter-spacing: 2px;
            margin-bottom: 35px;
        }

        /* SECTION LABEL */
        .sidebar-section {
            color: #818CF8;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 2px;
            margin: 20px 0 12px 8px;
        }

        /* ACTIVE NAVIGATION */
        .nav-active {
            background: linear-gradient(
                100deg, #2563EB, #6D28D9
            );
            color: white;
            padding: 15px;
            border-radius: 14px;
            font-size: 15px;
            font-weight: 700;
            margin-bottom: 12px;
            border: 1px solid rgba(191,219,254,0.35);
            box-shadow: 0 5px 18px rgba(37,99,235,0.3);
        }

        /* NORMAL NAVIGATION */
        .nav-item {
            color: #CBD5E1;
            padding: 14px;
            font-size: 15px;
            font-weight: 600;
            border-radius: 14px;
            margin-bottom: 10px;
            border: 1px solid transparent;
            transition: all 0.3s ease;
            cursor: pointer;
        }

        .nav-item:hover {
            background: linear-gradient(
                100deg,
                rgba(37,99,235,0.35),
                rgba(124,58,237,0.35)
            );
            color: #FFFFFF;
            border: 1px solid #818CF8;
            transform: translateX(6px);
            box-shadow: 0 4px 15px rgba(99,102,241,0.25);
        }
        /* ACTIVE STAFF NAVIGATION */
        section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
            background: linear-gradient(
                100deg, #2563EB, #6D28D9
            ) !important;
            color: white !important;
            border: 1px solid rgba(191,219,254,0.35) !important;
            border-radius: 14px !important;
            font-size: 15px !important;
            font-weight: 700 !important;
            box-shadow: 0 5px 18px rgba(37,99,235,0.3) !important;
        }
        /* LOGOUT BUTTON */
        div[data-testid="stSidebar"] div.stButton > button {
            background: linear-gradient(
                100deg, #1D4ED8, #6D28D9
            );
            color: white;
            border: 1px solid #818CF8;
            border-radius: 12px;
            padding: 12px;
            font-weight: 700;
            transition: all 0.3s ease;
        }

        div[data-testid="stSidebar"] div.stButton > button:hover {
            background: linear-gradient(
                100deg, #7C3AED, #2563EB
            ) !important;
            color: white !important;
            border: 1px solid #C4B5FD !important;
            box-shadow: 0 0 20px rgba(99,102,241,0.65) !important;
            outline: 2px solid rgba(129,140,248,0.25);
            outline-offset: 3px;
        }

        /* SIDEBAR FOOTER */
        .sidebar-footer {
            margin-top: 45px;
            padding: 16px 10px;
            border-top: 1px solid rgba(129,140,248,0.25);
            text-align: center;
            color: #A5B4FC;
            font-size: 11px;
            letter-spacing: 1px;
        }

        .sidebar-footer span {
            color: #818CF8;
            font-weight: 700;
        }

        </style>

        <div class="sidebar-logo">
            👥
        </div>

        <div class="sidebar-title">
            Student<br>Performance Portal
        </div>

        <div class="sidebar-subtitle">
            STAFF ACADEMIC PORTAL
        </div>

        <div class="sidebar-section">
            MAIN MENU
        </div>

        """, unsafe_allow_html=True)
                # ACTIVE PAGE
        current_staff_page = st.session_state.get(
            "staff_page", "dashboard"
        )

        # DASHBOARD BUTTON
        if st.sidebar.button(
            "🏠 Dashboard",
            use_container_width=True,
            key="staff_dashboard_nav",
            type=(
                "primary"
                if current_staff_page == "dashboard"
                else "secondary"
            )
        ):
            st.session_state["staff_page"] = "dashboard"
            st.rerun()

        # PREDICTION BUTTON
        if st.sidebar.button(
             "🔮 Prediction",
             use_container_width=True,
             key="staff_prediction_nav",
             type=(
                 "primary"
                 if current_staff_page == "prediction"
                 else "secondary"
                )
            ):
            st.session_state["staff_page"] = "prediction"
            st.rerun()

            # MOCK TEST BUTTON
        if st.sidebar.button(
            "📝 Mock Test",
            use_container_width=True,
            key="staff_mock_test_nav",
            type="primary" if st.session_state.get(
                "staff_page", "dashboard"
            ) == "mock_test" else "secondary"
        ):
            st.session_state["staff_page"] = "mock_test"
            st.rerun()
        st.sidebar.markdown(
            "<div class='sidebar-section'>ACCOUNT</div>",
            unsafe_allow_html=True
        )

        if st.sidebar.button(
            "Logout",
            use_container_width=True,
            key="staff_sidebar_logout"
        ):
            st.session_state["logged_in"] = False
            st.session_state.pop("logged_user", None)
            st.session_state.pop("logged_role", None)
            st.rerun()
        # STAFF PREDICTION PAGE

        if st.session_state.get("staff_page", "dashboard") == "prediction":

            st.markdown("""
                <div style="
                text-align: center;
                padding: 25px 20px;
                margin-bottom: 25px;
                background: linear-gradient(
                135deg,
                rgba(37,99,235,0.25),
                rgba(109,40,217,0.25)
                );
                border: 1px solid rgba(129,140,248,0.35);
                border-radius: 20px;
                box-shadow: 0 8px 30px rgba(0,0,0,0.20);
                ">
                <h1 style="
                color: #FFFFFF;
                font-size: 34px;
                font-weight: 800;
                margin-bottom: 10px;
                ">
                🔮 Student Performance Prediction
                </h1>

                <p style="
                color: #BFD7FF;
                font-size: 16px;
                margin: 0;
                ">
                Predict Student Academic Performance
                </p>
                </div>
            """, unsafe_allow_html=True)

            st.divider()

                        # LOAD STUDENT DATA

            prediction_users = pd.read_csv(
                USERS_FILE, dtype=str
            ).fillna("")

            prediction_students = prediction_users[
                prediction_users["role"].str.lower() == "student"
            ].copy()

            prediction_marks_file = DATA_DIR / "marks.csv"

            if prediction_marks_file.exists():
                prediction_marks = pd.read_csv(
                    prediction_marks_file
                ).fillna("")
            else:
                prediction_marks = pd.DataFrame()
            # LOAD MOCK TEST RESULTS

            mock_results_file = DATA_DIR / "mock_results.csv"
            mock_tests_file = DATA_DIR / "mock_tests.csv"

            if mock_results_file.exists() and mock_tests_file.exists():

                prediction_mock_results = pd.read_csv(
                    mock_results_file, dtype=str
                ).fillna("")

                prediction_mock_tests = pd.read_csv(
                    mock_tests_file, dtype=str
                ).fillna("")

            else:
                prediction_mock_results = pd.DataFrame()
                prediction_mock_tests = pd.DataFrame()

            st.markdown("""
                <div style="
                    background: linear-gradient(
                        135deg,
                        rgba(30,64,175,0.25),
                        rgba(76,29,149,0.25)
                    );
                    border: 1px solid rgba(129,140,248,0.35);
                    border-radius: 16px;
                    padding: 18px;
                    margin: 15px 0;
                ">
                    <h3 style="
                        color: white;
                        margin: 0;
                        text-align: center;
                    ">
                        🎓 Select Student
                    </h3>
                    <p style="
                        color: #BFD7FF;
                        text-align: center;
                        margin: 8px 0 0 0;
                    ">
                        Choose a register number to analyze performance
                    </p>
                </div>
            """, unsafe_allow_html=True)

            if prediction_students.empty:
                st.warning("No student records available.")

            else:
                selected_student = st.selectbox(
                    "Select Register Number",
                    prediction_students["user_id"].tolist(),
                    key="staff_prediction_student"
                )

                if not prediction_marks.empty:

                    prediction_marks["register_number"] = (
                        prediction_marks["register_number"]
                        .astype(str).str.strip()
                    )

                    student_prediction_data = prediction_marks[
                        prediction_marks["register_number"]
                        == str(selected_student)
                    ].copy()
                    # ADD MOCK TEST MARKS

                    if (
                        not prediction_mock_results.empty
                        and not prediction_mock_tests.empty
                    ):

                        student_mock_data = prediction_mock_results[
                            prediction_mock_results["student_id"]
                            .astype(str).str.strip()
                            == str(selected_student).strip()
                        ].copy()

                        if not student_mock_data.empty:
                            # GET LATEST SUBMISSION FOR EACH TEST

                            student_mock_data["submitted_at"] = (
                                student_mock_data["submitted_at"]
                                .astype(str)
                            )

                            latest_submission = (
                                student_mock_data.groupby("test_id")[
                                    "submitted_at"
                                ].transform("max")
                            )

                            student_mock_data = student_mock_data[
                                student_mock_data["submitted_at"]
                                == latest_submission
                            ].copy()

                            student_mock_data = student_mock_data.merge(
                                prediction_mock_tests[
                                    ["test_id", "test_title", "semester", "subject"]
                                ],
                                on="test_id",
                                how="left"
                            )

                            student_mock_data = student_mock_data.rename(
                                columns={
                                    "obtained_marks": "marks",
                                    "max_marks": "max_marks"
                                }
                            )
                            

                            student_mock_data = student_mock_data[
                                ["test_id", "test_title", "semester", "marks", "max_marks", "subject"]
                            ]

                            student_mock_data["marks"] = pd.to_numeric(
                                student_mock_data["marks"],
                                errors="coerce"
                            )

                            student_mock_data["max_marks"] = pd.to_numeric(
                                student_mock_data["max_marks"],
                                errors="coerce"
                            )

                            student_mock_data = student_mock_data.dropna(
                                subset=["marks", "max_marks"]
                            )

                            student_mock_data = student_mock_data[
                                student_mock_data["max_marks"] > 0
                            ]

                            student_mock_data["percentage"] = (
                                student_mock_data["marks"]
                                / student_mock_data["max_marks"]
                            ) * 100

                            student_prediction_data = pd.concat(
                                [
                                    student_prediction_data,
                                    student_mock_data
                                ],
                                ignore_index=True
                            )
                            
                    if not student_prediction_data.empty:

                        student_prediction_data["marks"] = pd.to_numeric(
                            student_prediction_data["marks"],
                            errors="coerce"
                        )

                        student_prediction_data["max_marks"] = pd.to_numeric(
                            student_prediction_data["max_marks"],
                            errors="coerce"
                        )

                        student_prediction_data = (
                            student_prediction_data.dropna(
                                subset=["marks", "max_marks"]
                            )
                        )

                        student_prediction_data = (
                            student_prediction_data[
                                student_prediction_data["max_marks"] > 0
                            ]
                        )

                        if not student_prediction_data.empty:

                            student_prediction_data["percentage"] = (
                                student_prediction_data["marks"]
                                / student_prediction_data["max_marks"]
                            ) * 100
                            student_prediction_data["percentage"] = (
                                student_prediction_data["percentage"].clip(0, 100)
                            )

                            semester_average = student_prediction_data.copy()

                            semester_average["semester"] = pd.to_numeric(
                                semester_average["semester"],
                                errors="coerce"
                            )
                            semester_average = semester_average.dropna(
                                subset=["semester", "percentage"]
                            )

                            semester_average = (
                                semester_average
                                .groupby("semester", as_index=False)["percentage"]
                                .mean()
                                .sort_values("semester")
                            )

                            semester_average["percentage"] = (
                                semester_average["percentage"].clip(0, 100)
                            )

                            st.markdown("""
                                <div style="
                                    text-align: center;
                                    padding: 15px;
                                    margin: 20px 0;
                                    background: linear-gradient(
                                        100deg,
                                        rgba(37,99,235,0.20),
                                        rgba(109,40,217,0.20)
                                    );
                                    border-radius: 14px;
                                    border: 1px solid rgba(129,140,248,0.30);
                                ">
                                    <h3 style="
                                        color: #FFFFFF;
                                        margin: 0;
                                        font-weight: 700;
                                    ">
                                        📈 Semester-wise Performance
                                    </h3>
                                </div>
                            """, unsafe_allow_html=True)

                            st.write("Semester Average Values:")
                            st.dataframe(semester_average)

                            semester_chart = alt.Chart(
                                semester_average
                            ).mark_bar(
                                cornerRadiusTopLeft=10,
                                cornerRadiusTopRight=10
                            ).encode(
                                x=alt.X(
                                    "semester:O",
                                    title="Semester",
                                    axis=alt.Axis(
                                        labelColor="white",
                                        titleColor="white"
                                    )
                                ),
                                y=alt.Y(
                                    "percentage:Q",
                                    title="Performance (%)",
                                    scale=alt.Scale(domain=[0, 100]),
                                    axis=alt.Axis(
                                        labelColor="white",
                                        titleColor="white"
                                    )
                                ),
                                color=alt.Color(
                                    "semester:O",
                                    scale=alt.Scale(
                                        range=[
                                            "#38BDF8",
                                            "#818CF8",
                                            "#A78BFA",
                                            "#22D3EE",
                                            "#C084FC",
                                            "#6366F1"
                                        ]
                                    ),
                                    legend=None
                                ),
                                tooltip=[
                                    "semester",
                                    alt.Tooltip(
                                        "percentage:Q",
                                        format=".2f"
                                    )
                                ]
                            ).properties(
                                height=380
                            ).configure_view(
                                stroke="transparent"
                            ).configure_axis(
                                gridColor="rgba(255,255,255,0.10)"
                            ).configure(
                                background="transparent"
                            )

                            st.altair_chart(
                                semester_chart,
                                use_container_width=True
                            )
                            # MOCK TEST PERFORMANCE CHART

                            if (
                                not prediction_mock_results.empty
                                and not prediction_mock_tests.empty
                                and not student_mock_data.empty
                            ):
                                st.markdown("""
                                    <div style="
                                        text-align: center;
                                        padding: 15px;
                                        margin: 25px 0 15px 0;
                                        background: linear-gradient(
                                            100deg,
                                            rgba(37,99,235,0.20),
                                            rgba(109,40,217,0.20)
                                        );
                                        border-radius: 14px;
                                        border: 1px solid rgba(129,140,248,0.30);
                                    ">
                                        <h3 style="
                                            color: #FFFFFF;
                                            margin: 0;
                                            font-weight: 700;
                                        ">
                                            📝 Mock Test Performance
                                        </h3>
                                    </div>
                                """, unsafe_allow_html=True)
                                mock_test_average = (
                                    student_mock_data
                                    .groupby(
                                        ["test_id", "test_title"],
                                        as_index=False
                                    )
                                    .agg(
                                        obtained_marks=("marks", "sum"),
                                        max_marks=("max_marks", "sum")
                                    )
                                )

                                mock_test_average["percentage"] = (
                                    mock_test_average["obtained_marks"]
                                    / mock_test_average["max_marks"]
                                ) * 100

                                mock_chart = alt.Chart(mock_test_average).mark_bar(
                                    cornerRadiusTopLeft=8,
                                    cornerRadiusTopRight=8
                                ).encode(
                                    x=alt.X(
                                        "test_title:N",
                                        title="Mock Test",
                                        axis=alt.Axis(
                                            labelColor="white",
                                            titleColor="white",
                                            labelAngle=-30
                                        )
                                    ),
                                    y=alt.Y(
                                        "percentage:Q",
                                        title="Performance (%)",
                                        scale=alt.Scale(domain=[0, 100]),
                                        axis=alt.Axis(
                                            labelColor="white",
                                            titleColor="white"
                                        )
                                    ),
                                    color=alt.value("#38BDF8"),
                                    tooltip=[
                                        "test_title",
                                        alt.Tooltip(
                                            "obtained_marks:Q",
                                            title="Obtained Marks"
                                        ),
                                        alt.Tooltip(
                                            "max_marks:Q",
                                            title="Maximum Marks"
                                        ),
                                        alt.Tooltip(
                                            "percentage:Q",
                                            title="Percentage",
                                            format=".2f"
                                        )
                                    ]
                                ).properties(
                                    height=350
                                ).configure_view(
                                    stroke="transparent"
                                ).configure_axis(
                                    gridColor="rgba(255,255,255,0.10)"
                                ).configure(
                                    background="transparent"
                                )

                                st.altair_chart(
                                    mock_chart,
                                    use_container_width=True
                                )

                            if len(semester_average) >= 2:

                                X = semester_average[["semester"]]
                                y = semester_average["percentage"]

                                prediction_model = LinearRegression()
                                prediction_model.fit(X, y)

                                next_semester = int(
                                    semester_average["semester"].max()
                                ) + 1

                                predicted_percentage = (
                                    prediction_model.predict(
                                        pd.DataFrame({
                                            "semester": [next_semester]
                                        })
                                    )[0]
                                )

                                predicted_percentage = max(
                                    0, min(100, predicted_percentage)
                                )

                                st.markdown("""<div style="
                                text-align: center;
                                padding: 18px;
                                margin: 25px 0 15px 0;
                                background: linear-gradient(
                                135deg,
                                rgba(37,99,235,0.25),
                                rgba(109,40,217,0.30)
                                );
                                border: 1px solid rgba(129,140,248,0.40);
                                border-radius: 18px;
                                box-shadow: 0 5px 20px rgba(37,99,235,0.15);
                                ">
                                <h2 style="
                                color: #FFFFFF;
                                margin: 0;
                                font-size: 25px;
                                font-weight: 800;
                                ">
                                🔮 Next Semester Prediction
                                </h2>
                                </div>
                                """, unsafe_allow_html=True)

                                st.markdown(f"""<div style="
                                background: linear-gradient(135deg, #1D4ED8, #6D28D9);
                                padding: 30px;
                                border-radius: 20px;
                                text-align: center;
                                margin: 15px 0;
                                box-shadow: 0 8px 25px rgba(37,99,235,0.30);
                                border: 1px solid rgba(191,219,254,0.35);
                                ">
                                <p style="color: #DBEAFE; font-size: 16px; font-weight: 600; margin-bottom: 10px;">
                                PREDICTED PERCENTAGE
                                </p>
                                <h1 style="color: white; font-size: 48px; font-weight: 900; margin: 0;">
                                {predicted_percentage:.2f}%
                                </h1>
                                <p style="color: #DDD6FE; font-size: 13px; margin-top: 10px;">
                                Next Semester Estimated Performance
                                </p>
                                </div>""", unsafe_allow_html=True)

                                if predicted_percentage >= 75:
                                    prediction_category = "Excellent"
                                elif predicted_percentage >= 50:
                                    prediction_category = "Good"
                                else:
                                    prediction_category = (
                                        "Needs Improvement"
                                    )

                                st.markdown(f"""<div style="
                                background: rgba(16,185,129,0.12);
                                border: 1px solid rgba(52,211,153,0.45);
                                border-radius: 15px;
                                padding: 18px;
                                text-align: center;
                                margin: 15px 0;
                                ">
                                <p style="
                                color: #A7F3D0;
                                font-size: 13px;
                                font-weight: 700;
                                letter-spacing: 1px;
                                margin: 0 0 8px 0;
                                ">
                                PREDICTED PERFORMANCE CATEGORY
                                </p>
                                <h2 style="
                                color: #34D399;
                                font-size: 25px;
                                font-weight: 800;
                                margin: 0;
                                ">
                                {prediction_category}
                                </h2>
                                </div>
                                """, unsafe_allow_html=True)
                           

                                st.markdown("""<div style="
background: rgba(59,130,246,0.10);
border: 1px solid rgba(96,165,250,0.35);
border-radius: 15px;
padding: 18px;
margin: 20px 0;
text-align: center;
">
<h4 style="color: #93C5FD; margin-bottom: 10px;">
ℹ️ About This Prediction
</h4>
<p style="color: #DBEAFE; font-size: 14px; margin: 0;">
This prediction uses Linear Regression based on previous semester averages. It is an estimate, not a guaranteed score.
</p>
</div>""", unsafe_allow_html=True)

                            else:
                                st.warning(
                                    "At least two semesters of marks "
                                    "are required for prediction."
                                )

                            st.markdown("""
                                <div style="
                                    text-align: center;
                                    padding: 16px;
                                    margin: 25px 0 15px 0;
                                    background: linear-gradient(
                                        100deg,
                                        rgba(37,99,235,0.20),
                                        rgba(109,40,217,0.20)
                                    );
                                    border-radius: 14px;
                                    border: 1px solid rgba(129,140,248,0.30);
                                ">
                                    <h3 style="
                                        color: #FFFFFF;
                                        margin: 0;
                                        font-weight: 700;
                                    ">
                                        📊 Student Marks Analysis
                                    </h3>
                                </div>
                            """, unsafe_allow_html=True)

                            # REGULAR STUDENT MARKS

                            st.subheader("📚 Regular Semester Marks")
                            if "test_id" not in student_prediction_data.columns:
                                student_prediction_data["test_id"] = pd.NA

                            regular_marks_data = student_prediction_data[
                                student_prediction_data["test_id"].isna()
                            ].copy()

                            if not regular_marks_data.empty:

                                st.dataframe(
                                    regular_marks_data[
                                        [
                                            "register_number",
                                            "subject",
                                            "semester",
                                            "marks",
                                            "max_marks",
                                            "percentage"
                                        ]
                                    ],
                                    use_container_width=True
                                )
                            else:
                                st.info("No regular marks available.")


                            # MOCK TEST RESULTS

                            st.subheader("📝 Mock Test Results")

                            mock_marks_data = student_prediction_data[
                                student_prediction_data["test_id"].notna()
                            ].copy()

                            if not mock_marks_data.empty:

                                st.dataframe(
                                    mock_marks_data[
                                        [
                                            "test_title",
                                            "subject",
                                            "semester",
                                            "marks",
                                            "max_marks",
                                            "percentage"
                                        ]
                                    ],
                                    use_container_width=True
                                )
                            else:
                                st.info("No mock test results available.")

                        else:
                            st.warning("No valid marks available.")

                    else:
                        st.warning("No marks found for this student.")

                else:
                    st.warning("Marks data is not available.")

            st.stop()
            render_staff_floating_chatbot()

                # STAFF MOCK TEST PAGE

        if st.session_state.get("staff_page", "dashboard") == "mock_test":

            st.markdown("""
                <h1 style='color:#FFFFFF;'>📝 Mock Test Management</h1>
                <p style='color:#BFD7FF;'>
                    Create and Manage Descriptive Mock Tests
                </p>
            """, unsafe_allow_html=True)

            st.divider()

            st.markdown("### 📝 Create New Mock Test")

            with st.form("create_mock_test_form"):

                test_title = st.text_input(
                    "Mock Test Title",
                    placeholder="Enter mock test title"
                )

                subject = st.selectbox(
                    "Select Subject",
                    [
                        "Tamil",
                        "English",
                        "Python",
                        "Computer Networks",
                        "Java",
                        "Data Structure Analysis"
                    ]
                )

                semester = st.selectbox(
                    "Select Semester",
                    [1, 2, 3, 4, 5, 6, 7, 8]
                )

                duration = st.number_input(
                    "Test Duration (Minutes)",
                    min_value=10,
                    max_value=180,
                    value=30,
                    step=5
                )

                create_test = st.form_submit_button(
                    "➕ Create Mock Test",
                    use_container_width=True
                )

                if create_test:

                    if test_title.strip():

                        mock_tests_file = DATA_DIR / "mock_tests.csv"

                        new_test = pd.DataFrame([{
                            "test_id": f"MT{int(time.time())}",
                            "test_title": test_title.strip(),
                            "subject": subject,
                            "semester": semester,
                            "duration": duration,
                            "staff_id": st.session_state["logged_user"],
                            "status": "Pending"
                        }])

                        if mock_tests_file.exists():
                            old_tests = pd.read_csv(
                                mock_tests_file
                            )

                            new_test = pd.concat(
                                [old_tests, new_test],
                                ignore_index=True
                            )

                        new_test.to_csv(
                            mock_tests_file,
                            index=False
                        )

                        st.success("Mock Test created successfully!")

                    else:
                        st.warning("Please enter Mock Test Title.")
            st.divider()

            st.markdown("### 📚 Add Descriptive Questions")
            mock_tests_file = DATA_DIR / "mock_tests.csv"
            if mock_tests_file.exists():
                all_tests = pd.read_csv(
                    mock_tests_file,
                    dtype=str
                ).fillna("")
                staff_tests = all_tests[
                    all_tests["staff_id"]
                    == st.session_state["logged_user"]
                ]

                if not staff_tests.empty:
                    selected_test = st.selectbox(
                        "Select Mock Test",
                        staff_tests["test_title"].tolist(),
                        key="select_mock_test"
                    )
                    st.markdown("#### ✍️ Enter Question Details")

                    with st.form("add_question_form"):
                        question_text = st.text_area(
                            "Question",
                            placeholder="Enter your descriptive question"
                        )
                        question_marks = st.number_input(
                            "Maximum Marks",
                            min_value=1,
                            max_value=10,
                            value=2
                        )

                        model_answer = st.text_area(
                            "Model Answer",
                            placeholder="Enter the correct model answer"
                        )

                        keywords = st.text_input(
                            "Important Keywords",
                            placeholder="Example: High-level, Easy to learn, OOP"
                        )

                        add_question = st.form_submit_button(
                            "➕ Add Question",
                            use_container_width=True
                        )
                        if add_question:

                            if question_text.strip() and model_answer.strip():

                                mock_questions_file = DATA_DIR / "mock_questions.csv"

                                selected_test_id = staff_tests[
                                    staff_tests["test_title"] == selected_test
                                ]["test_id"].iloc[0]

                                new_question = pd.DataFrame([{
                                    "question_id": f"Q{secrets.token_hex(4)}",
                                    "test_id": selected_test_id,
                                    "question_text": question_text.strip(),
                                    "marks": question_marks,
                                    "model_answer": model_answer.strip(),
                                    "keywords": keywords.strip()
                                }])

                                if mock_questions_file.exists():

                                    old_questions = pd.read_csv(
                                        mock_questions_file,
                                        dtype=str
                                    ).fillna("")

                                    new_question = pd.concat(
                                        [old_questions, new_question],
                                        ignore_index=True
                                    )

                                new_question.to_csv(
                                    mock_questions_file,
                                    index=False
                                )

                                st.success("Question added successfully!")

                            else:
                                st.warning(
                                    "Please enter both Question and Model Answer."
                                )
                        st.divider()

                        st.markdown("### 📋 Added Questions")

                        mock_questions_file = DATA_DIR / "mock_questions.csv"

                        if mock_questions_file.exists():

                            questions_df = pd.read_csv(
                                mock_questions_file,
                                dtype=str
                            ).fillna("")

                            selected_test_id = staff_tests[
                                staff_tests["test_title"] == selected_test
                            ]["test_id"].iloc[0]

                            test_questions = questions_df[
                                questions_df["test_id"] == selected_test_id
                            ]

                            if not test_questions.empty:

                                st.dataframe(
                                    test_questions[
                                        [
                                            "question_id",
                                            "question_text",
                                            "marks",
                                            "keywords"
                                        ]
                                    ],
                                    use_container_width=True,
                                    hide_index=True
                                )

                            else:
                                st.info("No questions added to this test yet.")

                        else:
                            st.info("No questions available yet.")
                else:
                    st.info("Create a Mock Test first.")

            else:
                st.info("No Mock Tests available yet.")

            st.stop()

        if st.session_state.get("staff_page", "dashboard") == "chatbot":
            st.markdown("""
            <style>

            /* STAFF CHATBOT HEADER */
            .staff-chatbot-heading {
                color: white;
                font-size: 32px;
                font-weight: 800;
                margin-bottom: 5px;
            }

            .staff-chatbot-subtitle {
                color: #BFD7FF;
                font-size: 15px;
            }

            /* CHAT MESSAGES */
            div[data-testid="stChatMessage"] {
                background: rgba(30, 41, 90, 0.65);
                border: 1px solid rgba(129, 140, 248, 0.25);
                border-radius: 16px;
                padding: 15px;
                margin-bottom: 12px;
            }

            /* QUICK QUESTION BUTTONS */
            div[data-testid="stButton"] button {
                border-radius: 12px;
                border: 1px solid #6366F1;
                font-weight: 600;
                transition: all 0.3s ease;
            }

            div[data-testid="stButton"] button:hover {
                background: linear-gradient(
                    100deg, #7C3AED, #2563EB
                );
                color: white;
                border-color: #C4B5FD;
            }

            /* CHAT INPUT */
            div[data-testid="stChatInput"] {
                border: 1px solid #6366F1;
                border-radius: 15px;
            }

            </style>
            """, unsafe_allow_html=True)
            st.markdown("""
                <div style="
                    background: linear-gradient(110deg, #101B55, #241052);
                    padding: 22px;
                    border-radius: 16px;
                    border: 1px solid rgba(129,140,248,0.35);
                    margin-bottom: 20px;
                ">
                    <h1 style="
                        color: white;
                        font-size: 30px;
                        font-weight: 800;
                        margin: 0;
                    ">
                        💬 Staff Academic Assistant
                    </h1>
                    <p style="
                        color: #BFD7FF;
                        font-size: 15px;
                        margin: 8px 0 0 0;
                    ">
                        Your Student Academic Analysis Assistant
                    </p>
                </div>
            """, unsafe_allow_html=True)

            st.markdown("""
                <div style="
                    background: rgba(37, 99, 235, 0.12);
                    border: 1px solid rgba(96, 165, 250, 0.35);
                    border-radius: 12px;
                    padding: 15px;
                    color: #BFDBFE;
                    margin-bottom: 20px;
                ">
                    👋 Welcome! Ask me about student marks,
                    performance, subjects and semesters.
                </div>
            """, unsafe_allow_html=True)
            # Load Student Details
            chat_users = pd.read_csv(
                USERS_FILE,
                dtype=str
            ).fillna("")

            chat_student_users = chat_users[
                chat_users["role"].str.lower() == "student"
            ].copy()

            # Load Student Marks
            chat_marks_file = DATA_DIR / "marks.csv"

            if chat_marks_file.exists():
                chat_marks_df = pd.read_csv(
                    chat_marks_file,
                    dtype=str
                ).fillna("")
            else:
                chat_marks_df = pd.DataFrame()

            # Chat History
            if "staff_chat_history" not in st.session_state:
                st.session_state["staff_chat_history"] = []

            # Clear Chat
            if st.button(
                "🗑️ Clear Chat",
                key="staff_clear_chat"
            ):
                st.session_state["staff_chat_history"] = []
                st.rerun()

            # Quick Questions
            st.markdown("""
                <h3 style="
                    color: #FFFFFF;
                    font-size: 21px;
                    font-weight: 750;
                    margin-top: 25px;
                    margin-bottom: 15px;
                ">
                    ⚡ Quick Questions
                </h3>
            """, unsafe_allow_html=True)

            col1, col2 = st.columns(2)

            if col1.button(
                "👨‍🎓 Total Students",
                use_container_width=True
            ):
                st.session_state["staff_quick_question"] = "What is the total students?"

            if col2.button(
                "📊 Total Records",
                use_container_width=True
            ):
                st.session_state["staff_quick_question"] = "What is the total records?"

            col3, col4 = st.columns(2)

            if col3.button(
                "📚 Subject Average",
                use_container_width=True
            ):
                st.session_state["staff_quick_question"] = "Show subject-wise average"

            if col4.button(
                "🏆 Top Student",
                use_container_width=True
            ):
                st.session_state["staff_quick_question"] = "Who is the top student?"

            # Display Chat History
            for message in st.session_state["staff_chat_history"]:
                with st.chat_message(message["role"]):
                    st.write(message["content"])

            # Chat Input
            user_question = st.chat_input(
                "Ask about student academic records..."
            )

            if (
                not user_question
                and "staff_quick_question" in st.session_state
            ):
                user_question = st.session_state.pop(
                    "staff_quick_question"
                )

            # Generate Response
            if user_question:

                st.session_state["staff_chat_history"].append({
                    "role": "user",
                    "content": user_question
                })

                with st.chat_message("user"):
                    st.write(user_question)

                with st.chat_message("assistant"):
                    with st.spinner("🤖 Assistant is typing..."):

                        bot_response = get_staff_chatbot_response(
                            user_question,
                            chat_marks_df,
                            chat_student_users
                        )

                    st.write(bot_response)

                st.session_state["staff_chat_history"].append({
                    "role": "assistant",
                    "content": bot_response
                })

            st.stop()
        st.markdown("""
        <h1 style='color:#FFFFFF;'>👥 Staff Dashboard</h1>
        <p style='color:#BFD7FF;'>Welcome to Staff Academic Portal</p>
        """, unsafe_allow_html=True)
        st.divider()
        st.subheader("👥 Staff Dashboard Overview")
        st.info("Welcome, Staff! You can view student academic records here.")
        st.divider()
        st.subheader("👨‍🎓 Student Details")

        users = pd.read_csv(USERS_FILE, dtype=str).fillna("")

        student_users = users[
            users["role"].str.lower() == "student"
        ]

        if not student_users.empty:
            st.dataframe(
                student_users[["user_id", "name", "email"]],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No student records found.")
        st.divider()
        st.subheader("➕ Add Student Marks")

        with st.form("add_marks_form"):

            register_number = st.text_input("Student Register Number")

            subject = st.selectbox(
                "Select Subject",
                [
                    "Tamil",
                    "English",
                    "Python",
                    "Computer Networks",
                    "Java",
                    "Data Structure Analysis"
                ]
            )

            semester = st.selectbox(
                "Select Semester",
                [1, 2, 3, 4, 5, 6, 7, 8]
            )

            marks = st.number_input(
                "Enter Marks",
                min_value=0,
                max_value=100,
                step=1
            )

            submit_marks = st.form_submit_button("Save Marks")

            if submit_marks:

                if register_number.strip():

                    marks_file = DATA_DIR / "marks.csv"

                    new_record = pd.DataFrame([{
                        "register_number": register_number.strip().upper(),
                        "subject": subject,
                        "semester": semester,
                        "marks": marks,
                        "max_marks": 100
                    }])

                    if marks_file.exists():
                        existing_marks = pd.read_csv(marks_file)
                        duplicate = existing_marks[
                            (existing_marks["register_number"].str.strip().str.upper()
                             == register_number.strip().upper())
                             & (existing_marks["subject"].str.strip().str.lower()
                                == subject.strip().lower())
                                & (existing_marks["semester"].astype(str)
                                   == str(semester))
                        ]
                        if not duplicate.empty:
                            st.warning("Marks already exist for this subject and semester!")
                            st.stop()
                        updated_marks = pd.concat(
                            [existing_marks, new_record],
                            ignore_index=True
                        )
                    else:
                        updated_marks = new_record

                    updated_marks.to_csv(marks_file, index=False)

                    st.success("Student marks saved successfully!")
                    st.rerun()

                else:
                    st.warning("Please enter Student Register Number.")
        st.divider()
        st.subheader("📚 All Student Marks")

        MARKS_FILE = DATA_DIR / "marks.csv"

        if MARKS_FILE.exists():
            marks_df = pd.read_csv(MARKS_FILE)

            subject_list = sorted(
                marks_df["subject"].dropna().unique()
            )

            selected_subject = st.selectbox(
                "Select Subject",
                subject_list,
                key="staff_subject_filter"
            )

            subject_marks = marks_df[
                marks_df["subject"] == selected_subject
            ]

            st.dataframe(
                subject_marks,
                use_container_width=True,
                hide_index=True
            )
            st.divider()
            st.subheader("📊 Student Performance Report")

            report_marks = marks_df.copy()

            report_marks["marks"] = pd.to_numeric(
                report_marks["marks"], errors="coerce"
            )

            report_marks["max_marks"] = pd.to_numeric(
                report_marks["max_marks"], errors="coerce"
            )

            report_marks = report_marks.dropna(
                subset=["marks", "max_marks"]
            )

            report_marks = report_marks[
                report_marks["max_marks"] > 0
            ]

            report_marks["percentage"] = (
                report_marks["marks"] /
                report_marks["max_marks"] * 100
            )

            staff_report = report_marks.groupby(
                "register_number"
            )["percentage"].mean().reset_index()

            staff_report = staff_report.merge(
                student_users[["user_id", "name"]],
                left_on="register_number",
                right_on="user_id",
                how="left"
            )

            staff_report = staff_report.rename(columns={
                "register_number": "Register Number",
                "name": "Student Name",
                "percentage": "Average Percentage"
            })

            staff_report["Performance"] = staff_report[
                "Average Percentage"
            ].apply(
                lambda x: "Excellent" if x >= 75
                else "Good" if x >= 60
                else "Needs Improvement"
            )

            st.dataframe(
                staff_report[
                    ["Register Number", "Student Name",
                     "Average Percentage", "Performance"]
                ],
                use_container_width=True,
                hide_index=True
            )
            staff_pdf = generate_performance_pdf(staff_report)

            st.download_button(
                label="📥 Download Student Performance Report (PDF)",
                data=staff_pdf,
                file_name="Staff_Student_Performance_Report.pdf",
                mime="application/pdf",
                use_container_width=True
            )
            staff_excel = generate_performance_excel(staff_report)

            st.download_button(
                label="📊 Download Student Performance Report (Excel)",
                data=staff_excel,
                file_name="Staff_Student_Performance_Report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )
            st.divider()
            st.subheader("📊 Performance Summary")

            performance_counts = (
                staff_report["Performance"]
                .value_counts()
                .reindex(
                    ["Excellent", "Good", "Needs Improvement"],
                    fill_value=0
                )
            )

            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric(
                    "Excellent",
                    int(performance_counts["Excellent"])
                )

            with col2:
                st.metric(
                    "Good",
                    int(performance_counts["Good"])
                )

            with col3:
                st.metric(
                    "Needs Improvement",
                    int(performance_counts["Needs Improvement"])
                )

                performance_chart_data = (
                performance_counts
                .rename_axis("Performance")
                .reset_index(name="Students")
            )

            performance_chart = alt.Chart(
                performance_chart_data
            ).mark_bar(
                cornerRadiusTopLeft=8,
                cornerRadiusTopRight=8
            ).encode(
                x=alt.X(
                    "Performance:N",
                    sort=["Excellent", "Good", "Needs Improvement"],
                    axis=alt.Axis(
                        title="Performance",
                        labelColor="#D7E5FF",
                        titleColor="#FFFFFF"
                    )
                ),
                y=alt.Y(
                    "Students:Q",
                    title="Number of Students",
                    axis=alt.Axis(
                        labelColor="#D7E5FF",
                        titleColor="#FFFFFF"
                    )
                ),
                color=alt.Color(
                    "Performance:N",
                    scale=alt.Scale(
                        domain=["Excellent", "Good", "Needs Improvement"],
                        range=["#34D399", "#38BDF8", "#F472B6"]
                    ),
                    legend=None
                ),
                tooltip=["Performance", "Students"]
            ).properties(
                height=300,
                background="transparent"
            ).configure_view(
                strokeOpacity=0
            )

            st.altair_chart(
                performance_chart,
                use_container_width=True
            )
            st.divider()
            st.subheader("📚 Student-wise Subject Performance")

            student_list = staff_report["Register Number"].unique()

            selected_student = st.selectbox(
                "Select Student",
                student_list,
                key="staff_selected_student"
            )

            student_subjects = report_marks[
                report_marks["register_number"] == selected_student
            ]

            student_subjects["marks"] = pd.to_numeric(
                student_subjects["marks"],
                errors="coerce"
            )

            student_subjects = student_subjects.dropna(
                subset=["marks"]
            )

            if not student_subjects.empty:

                subject_colors = {
                    "Tamil": "#38BDF8",
                    "English": "#818CF8",
                    "Python": "#A78BFA",
                    "Computer Networks": "#22D3EE",
                    "Java": "#C084FC",
                    "Data Structure Analysis": "#6366F1"
                }

                chart_layers = []

                for subject, bar_color in subject_colors.items():

                    subject_data = student_subjects[
                        student_subjects["subject"] == subject
                    ]

                    if not subject_data.empty:

                        layer = alt.Chart(subject_data).mark_bar(
                            color=bar_color,
                            cornerRadiusTopLeft=8,
                            cornerRadiusTopRight=8
                        ).encode(
                            x=alt.X(
                                "subject:N",
                                sort=[
                                    "Tamil",
                                    "English",
                                    "Python",
                                    "Computer Networks",
                                    "Java",
                                    "Data Structure Analysis"
                                ],
                                axis=alt.Axis(
                                    title="Subjects",
                                    labelColor="#D7E5FF",
                                    titleColor="#FFFFFF"
                                )
                            ),
                            y=alt.Y(
                                "marks:Q",
                                scale=alt.Scale(domain=[0, 100]),
                                axis=alt.Axis(
                                    title="Marks",
                                    labelColor="#D7E5FF",
                                    titleColor="#FFFFFF"
                                )
                            ),
                            tooltip=["subject", "marks"]
                        )

                        chart_layers.append(layer)

                if chart_layers:

                    subject_chart = alt.layer(*chart_layers).properties(
                        height=350,
                        background="transparent"
                    ).configure_view(
                        strokeOpacity=0
                    )

                    st.altair_chart(
                        subject_chart,
                        use_container_width=True
                    )

                else:
                    st.info("Chart data is not available.")

            else:
                st.info("Chart data is not available.")
            st.divider()
            st.subheader("📅 Semester-wise Performance Report")

            semester_list = sorted(
                report_marks["semester"].unique(),
                key=lambda x: int(x)
            )

            selected_semester = st.selectbox(
                "Select Semester",
                semester_list,
                key="staff_semester"
            )
            semester_marks = report_marks[
                report_marks["semester"].astype(str)
                == str(selected_semester)
            ].copy()

            student_users["user_id"] = (
                student_users["user_id"].astype(str).str.strip().str.upper()
            )

            semester_marks["register_number"] = (
                semester_marks["register_number"].astype(str).str.strip().str.upper()
            )
            semester_report = semester_marks.groupby(
                "register_number"
            )["percentage"].mean().reset_index()

            semester_report = semester_report.merge(
                student_users[["user_id", "name"]],
                left_on="register_number",
                right_on="user_id",
                how="left"
            )

            semester_report = semester_report.rename(columns={
                "register_number": "Register Number",
                "name": "Student Name",
                "percentage": "Average Percentage"
            })

            st.dataframe(
                semester_report[
                    ["Register Number", "Student Name",
                     "Average Percentage"]
                ],
                use_container_width=True,
                hide_index=True
            )
            st.subheader("📊 Semester Performance Chart")

            semester_chart = alt.Chart(semester_report).mark_bar(
                cornerRadiusTopLeft=8,
                cornerRadiusTopRight=8
            ).encode(
                x=alt.X(
                    "Register Number:N",
                    scale=alt.Scale(
                        paddingInner=0.25,
                        paddingOuter=0.3
                    ),
                    axis=alt.Axis(
                        title="Register Number",
                        labelColor="#D7E5FF",
                        titleColor="#FFFFFF"
                    )
                ),
                y=alt.Y(
                    "Average Percentage:Q",
                    scale=alt.Scale(domain=[0, 100]),
                    axis=alt.Axis(
                        title="Average Percentage",
                        labelColor="#D7E5FF",
                        titleColor="#FFFFFF"
                    )
                ),
                                color=alt.Color(
                    "Register Number:N",
                    scale=alt.Scale(
                        scheme="turbo"
                    ),
                    legend=None
                ),
                tooltip=[
                    "Register Number",
                    "Average Percentage"
                ]
            ).properties(
                height=350,
                width=900,
                background="transparent"
            ).configure_view(
                strokeOpacity=0
            )

            st.altair_chart(
                semester_chart,
                use_container_width=True
            )
            st.divider()
            st.subheader("✏️ Update Student Marks")

            update_reg = st.text_input("Enter Register Number", key="update_reg")
            update_subject = st.selectbox(
                "Select Subject to Update",
                [
                    "Tamil",
                    "English",
                    "Python",
                    "Computer Networks",
                    "Java",
                    "Data Structure Analysis"
                ],
                key="update_subject"
            )
            update_semester = st.selectbox(
                "Select Semester",
                [1, 2, 3, 4, 5, 6, 7, 8],
                key="update_semester"
            )
            new_marks = st.number_input(
                "Enter Correct Marks",
                min_value=0,
                max_value=100,
                step=1,
                key="new_marks"
            )

            if st.button("Update Marks"):
                match = (
                    (marks_df["register_number"].str.strip().str.upper()
                    == update_reg.strip().upper())
                    & (marks_df["subject"].str.strip().str.lower()
                       == update_subject.strip().lower())
                    & (marks_df["semester"].astype(str)
                       == str(update_semester))
                )

                if match.any():
                    marks_df.loc[match, "marks"] = new_marks
                    marks_df.to_csv(MARKS_FILE, index=False)
                    st.success("Student marks updated successfully!")
                    st.rerun()
                else:
                    st.warning("No matching student marks found.")
            st.divider()
            st.subheader("🗑️ Delete Student Marks")
            delete_reg = st.text_input(
                "Enter Register Number",
                key="delete_reg"
            )
            delete_subject = st.selectbox(
                "Select Subject to Delete",
                [
                    "Tamil",
                    "English",
                    "Python",
                    "Computer Networks",
                    "Java",
                    "Data Structure Analysis"
                ],
                key="delete_subject"
            )
            delete_semester = st.selectbox(
                "Select Semester",
                [1, 2, 3, 4, 5, 6, 7, 8],
                key="delete_semester"
            )
            if st.button("Delete Marks"):
                match = (
                    (marks_df["register_number"].str.strip().str.upper()
                     == delete_reg.strip().upper())
                     & (marks_df["subject"].str.strip().str.lower()
                        == delete_subject.strip().lower())
                        & (marks_df["semester"].astype(str)
                           == str(delete_semester))
                )
                if match.any():
                    marks_df = marks_df[~match]
                    marks_df.to_csv(MARKS_FILE, index=False)
                    st.success("Student marks deleted successfully!")
                    st.rerun()
                else:
                    st.warning("No matching student marks found.")
            st.divider()
            st.subheader("🔍 Search Student Marks")

            search_id = st.text_input("Enter Student Register Number")

            if st.button("Search Student"):
                if search_id.strip():
                    search_result = marks_df[
                        marks_df["register_number"].str.strip().str.upper()
                        == search_id.strip().upper()
                    ]
                    if not search_result.empty:
                        numeric_marks = pd.to_numeric(
                            search_result["marks"], errors="coerce"
                        ).dropna()
                        if not numeric_marks.empty:
                            avg = numeric_marks.mean()
                            if avg >= 75:
                                result = "Excellent"
                            elif avg >= 50:
                                result = "Good"
                            else:
                                result = "Needs Improvement"

                            col1, col2 = st.columns(2)

                            with col1:
                                st.metric("Average Marks", f"{avg:.2f}")

                            with col2:
                                st.metric("Performance", result)
                        st.dataframe(
                            search_result,
                            use_container_width=True,
                            hide_index=True
                        )
                    else:
                        st.warning("No marks found for this Student ID.")
                else:
                    st.warning("Please enter a Student Register Number.")
        else:
            st.info("Marks file not found.")
        render_staff_floating_chatbot()
        


    else:

        
        # PREMIUM STUDENT SIDEBAR

        
        st.sidebar.markdown("""
        <style>

        /* SIDEBAR BACKGROUND */
        section[data-testid="stSidebar"] {
            background: linear-gradient(
                160deg,
                #020617 0%,
                #0B1645 50%,
                #241052 100%
            );
            border-right: 1px solid rgba(129,140,248,0.35);
        }

        /* SIDEBAR CONTENT */
        section[data-testid="stSidebar"] > div {
            padding: 25px 18px;
        }

        /* LOGO */
        .sidebar-logo {
            width: 65px;
            height: 65px;
            margin: 5px auto 15px auto;
            border-radius: 20px;
            background: linear-gradient(
                135deg, #2563EB, #7C3AED
            );
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 34px;
            box-shadow: 0 0 25px rgba(99,102,241,0.4);
        }

        /* TITLE */
        .sidebar-title {
            text-align: center;
            color: #FFFFFF;
            font-size: 23px;
            font-weight: 800;
            line-height: 1.4;
            margin-bottom: 5px;
        }

        .sidebar-subtitle {
            text-align: center;
            color: #A5B4FC;
            font-size: 12px;
            letter-spacing: 2px;
            margin-bottom: 35px;
        }

        /* SECTION LABEL */
        .sidebar-section {
            color: #818CF8;
            font-size: 11px;
            font-weight: 800;
            letter-spacing: 2px;
            margin: 20px 0 12px 8px;
        }

        /* ACTIVE NAVIGATION */
        .nav-active {
            background: linear-gradient(
                100deg, #2563EB, #6D28D9
            );
            color: white;
            padding: 15px;
            border-radius: 14px;
            font-size: 15px;
            font-weight: 700;
            margin-bottom: 12px;
            border: 1px solid rgba(191,219,254,0.35);
            box-shadow: 0 5px 18px rgba(37,99,235,0.3);
        }

        /* NORMAL NAVIGATION */
        .nav-item {
            color: #CBD5E1;
            padding: 14px;
            font-size: 15px;
            font-weight: 600;
            border-radius: 14px;
            margin-bottom: 10px;
            border: 1px solid transparent;
            transition: all 0.3s ease;
            cursor: pointer;
        }

        .nav-item:hover {
            background: linear-gradient(
                100deg,
                rgba(37,99,235,0.35),
                rgba(124,58,237,0.35)
            );
            color: #FFFFFF;
            border: 1px solid #818CF8;
            transform: translateX(6px);
            box-shadow: 0 4px 15px rgba(99,102,241,0.25);
        }
        /* SIDEBAR BUTTON HOVER */
        section[data-testid="stSidebar"] div[data-testid="stButton"] button:hover {
            background: linear-gradient(
                100deg,
                #7C3AED,
                #2563EB
            ) !important;

            color: #FFFFFF !important;
            border: 1px solid #C4B5FD !important;
            box-shadow: 0 0 20px rgba(99,102,241,0.65) !important;
            transform: translateX(6px);
            transition: all 0.3s ease;
        }
        /* STAFF NAVIGATION BUTTON HOVER */
        section[data-testid="stSidebar"] div.stButton > button {
            background: transparent !important;
            color: #CBD5E1 !important;
            border: 1px solid transparent !important;
            border-radius: 14px !important;
            padding: 12px 14px !important;
            font-size: 15px !important;
            font-weight: 600 !important;
            transition: all 0.3s ease !important;
        }

        section[data-testid="stSidebar"] div.stButton > button:hover {
            background: linear-gradient(
                100deg,
                rgba(37,99,235,0.35),
                rgba(124,58,237,0.35)
            ) !important;
            color: #FFFFFF !important;
            border: 1px solid #818CF8 !important;
            transform: translateX(6px);
            box-shadow: 0 4px 15px rgba(99,102,241,0.35) !important;
        }

        /* LOGOUT BUTTON */
        div[data-testid="stSidebar"] div.stButton > button {
            background: linear-gradient(
                100deg,
                #1D4ED8,
                #6D28D9
            );
            color: white;
            border: 1px solid #818CF8;
            border-radius: 12px;
            padding: 12px;
            font-weight: 700;
            transition: all 0.3s ease;
        }

        /* LOGOUT HOVER */
        div[data-testid="stSidebar"] div.stButton > button:hover {
            background: linear-gradient(
                100deg,
                #7C3AED,
                #2563EB
            ) !important;
            color: white !important;
            border: 1px solid #C4B5FD !important;
            box-shadow: 0 0 20px rgba(99,102,241,0.65) !important;
            outline: 2px solid rgba(129,140,248,0.25);
            outline-offset: 3px;
        }

        /* SIDEBAR FOOTER */
        .sidebar-footer {
            margin-top: 45px;
            padding: 16px 10px;
            border-top: 1px solid rgba(129,140,248,0.25);
            text-align: center;
            color: #A5B4FC;
            font-size: 11px;
            letter-spacing: 1px;
        }

        .sidebar-footer span {
            color: #818CF8;
            font-weight: 700;
        }

        /* WELCOME BANNER */
        .welcome-banner {
            background: linear-gradient(
                110deg, #0751C8, #312E81, #581C87
            );
            border: 1px solid #6366F1;
            border-radius: 20px;
            padding: 30px;
            margin-bottom: 25px;
            box-shadow: 0 8px 25px rgba(0,0,0,0.25);
        }

        .welcome-banner h1 {
            color: white;
            font-size: 34px;
            margin-bottom: 8px;
        }

        .welcome-banner p {
            color: #D7E5FF;
            font-size: 16px;
            margin: 0;
        }

        </style>

        <div class="sidebar-logo">
            🎓
        </div>

        <div class="sidebar-title">
            Student<br>Performance Portal
        </div>

        <div class="sidebar-subtitle">
            ANALYZE • TRACK • EXCEL
        </div>

        <div class="sidebar-section">
            MAIN MENU
        </div>

        """, unsafe_allow_html=True)

        if st.sidebar.button(
            "🏠 Dashboard",
            use_container_width=True,
            key="student_dashboard_nav"
        ):
            st.session_state["student_page"] = "dashboard"
            st.rerun()

         # MOCK TEST BUTTON
        if st.sidebar.button(
            "📝 Mock Test",
            use_container_width=True,
            key="student_mock_test_nav"
        ):
            st.session_state["student_page"] = "mock_test"
            st.rerun()
        
        

        st.sidebar.markdown("""
            <div class="sidebar-footer">
                POWERED BY<br>
                <span>STUDENT PERFORMANCE PORTAL</span>
            </div>
        """, unsafe_allow_html=True)

        st.sidebar.markdown(
            "<div class='sidebar-section'>ACCOUNT</div>",
            unsafe_allow_html=True
        )

        if st.sidebar.button(
            " Logout",
            use_container_width=True,
            key="sidebar_logout"
        ):
            st.session_state["logged_in"] = False
            st.session_state.pop("logged_user", None)
            st.session_state.pop("logged_role", None)
            st.rerun()

                # STUDENT MOCK TEST PAGE

        if st.session_state.get("student_page", "dashboard") == "mock_test":

            st.markdown("""
                <h1 style='color:#FFFFFF;'>📝 Student Mock Test</h1>
                <p style='color:#BFD7FF;'>
                    Attempt Your Approved Mock Tests
                </p>
            """, unsafe_allow_html=True)

            st.divider()

            
            mock_tests_file = DATA_DIR / "mock_tests.csv"

            if mock_tests_file.exists():

                all_tests = pd.read_csv(
                    mock_tests_file,
                    dtype=str
                ).fillna("")

                approved_tests = all_tests[
                    all_tests["status"].str.lower() == "approved"
                ]

                if not approved_tests.empty:

                    st.success("Approved Mock Tests Available!")

                    test_options = {}

                    for _, test in approved_tests.iterrows():

                        label = (
                            f"{test['test_title']} | "
                            f"{test['subject']} | "
                            f"Semester {test['semester']}"
                        )

                        test_options[label] = test["test_id"]

                    selected_test = st.selectbox(
                        "Select Mock Test",
                        list(test_options.keys()),
                        key="student_approved_test"
                    )

                    selected_test_id = test_options[selected_test]

                    selected_test_data = approved_tests[
                        approved_tests["test_id"] == selected_test_id
                    ].iloc[0]

                    st.divider()

                    st.markdown("### 📋 Test Details")

                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric(
                            "Subject",
                            selected_test_data["subject"]
                        )

                    with col2:
                        st.metric(
                            "Semester",
                            selected_test_data["semester"]
                        )

                    with col3:
                        st.metric(
                            "Duration",
                            f"{selected_test_data['duration']} Min"
                        )

                    st.divider()

                    st.markdown("### ✍️ Questions")

                    mock_questions_file = DATA_DIR / "mock_questions.csv"

                    if mock_questions_file.exists():

                        questions_df = pd.read_csv(
                            mock_questions_file,
                            dtype=str
                        ).fillna("")

                        test_questions = questions_df[
                            questions_df["test_id"] == selected_test_id
                        ]

                        
                        if not test_questions.empty:

                            with st.form("student_mock_test_form"):

                                student_answers = {}

                                for q_index, question in test_questions.iterrows():

                                    st.markdown(
                                        f"**Question {q_index + 1}:** "
                                        f"{question['question_text']}"
                                    )

                                    st.caption(
                                        f"Maximum Marks: {question['marks']}"
                                    )

                                    student_answers[question["question_id"]] = st.text_area(
                                        "Your Answer",
                                        key=f"student_answer_{question['question_id']}",
                                        placeholder="Type your answer here..."
                                    )

                                    st.divider()

                                submit_test = st.form_submit_button(
                                    "🚀 Submit Mock Test",
                                    use_container_width=True
                                )

                                if submit_test:

                                    if all(
                                        answer.strip()
                                        for answer in student_answers.values()
                                    ):

                                        mock_answers_file = DATA_DIR / "mock_answers.csv"

                                        new_answers = []

                                        mock_questions_file = DATA_DIR / "mock_questions.csv"

                                        questions_df = pd.read_csv(
                                            mock_questions_file,
                                            dtype=str
                                        ).fillna("")

                                        test_questions = questions_df[
                                            questions_df["test_id"] == selected_test_id
                                        ]

                                        new_results = []

                                        total_obtained = 0
                                        total_maximum = 0

                                        for question_id, answer in student_answers.items():

                                            new_answers.append({
                                                "test_id": selected_test_id,
                                                "question_id": question_id,
                                                "student_id": st.session_state["logged_user"],
                                                "student_answer": answer.strip(),
                                                "submitted_at": time.strftime(
                                                    "%Y-%m-%d %H:%M:%S"
                                                )
                                            })

                                            question_data = test_questions[
                                                test_questions["question_id"] == question_id
                                            ]

                                            if not question_data.empty:

                                                question_data = question_data.iloc[0]

                                                student_normalized = answer.lower().strip()
                                                model_normalized = question_data["model_answer"].lower().strip()

                                                similarity_score = SequenceMatcher(
                                                    None,
                                                    student_normalized,
                                                    model_normalized
                                                ).ratio()

                                                keywords = [
                                                    word.strip().lower()
                                                    for word in question_data["keywords"].replace(";", ",").split(",")
                                                    if word.strip()
                                                ]

                                                matched_keywords = sum(
                                                    1 for word in keywords
                                                    if word in student_normalized
                                                )

                                                if keywords:
                                                    keyword_score = matched_keywords / len(keywords)
                                                    final_score = (
                                                        keyword_score * 0.70
                                                        + similarity_score * 0.30
                                                    )
                                                else:
                                                    keyword_score = 0
                                                    final_score = similarity_score

                                                # MARKS CALCULATION

                                                max_marks = int(
                                                    float(question_data["marks"])
                                                )

                                                if max_marks != 2:
                                                    st.error(
                                                        "Automatic evaluation supports 2-mark questions only."
                                                    )
                                                    st.stop()

                                                if final_score >= 0.70:
                                                    obtained_marks = 2

                                                elif final_score >= 0.30:
                                                    obtained_marks = 1

                                                else:
                                                    obtained_marks = 0

                                                total_obtained += obtained_marks
                                                total_maximum += max_marks
                                                new_results.append({
                                                    "test_id": selected_test_id,
                                                    "question_id": question_id,
                                                    "student_id": st.session_state["logged_user"],
                                                    "obtained_marks": obtained_marks,
                                                    "max_marks": max_marks,
                                                    "keyword_score": round(keyword_score * 100, 2) if keywords else 0,
                                                    "similarity_score": round(similarity_score * 100, 2),
                                                    "submitted_at": time.strftime(
                                                        "%Y-%m-%d %H:%M:%S"
                                                    )
                                                })
                                         # SAVE EVALUATION RESULTS
                                         
                                        mock_results_file = DATA_DIR / "mock_results.csv"
                                        results_df = pd.DataFrame(new_results)
                                        if mock_results_file.exists():
                                            old_results = pd.read_csv(
                                                mock_results_file,
                                                dtype=str
                                            ).fillna("")
                                            results_df = pd.concat(
                                                [old_results, results_df],
                                                ignore_index=True
                                            )
                                        results_df.to_csv(
                                            mock_results_file,
                                            index=False
                                        )
                                        answers_df = pd.DataFrame(new_answers)
                                        if mock_answers_file.exists():
                                            old_answers = pd.read_csv(
                                                mock_answers_file,
                                                dtype=str
                                            ).fillna("")
                                            answers_df = pd.concat(
                                                [old_answers, answers_df],
                                                ignore_index=True
                                                )
                                        answers_df.to_csv(
                                            mock_answers_file,
                                            index=False
                                            )
                                        st.success(
                                            f"Evaluation Completed! Total Marks: {total_obtained} / {total_maximum}"
                                            )
                                        st.success(
                                            "Mock Test submitted successfully!"
                                        )

                                    else:
                                        st.warning(
                                            "Please answer all questions before submitting."
                                        )

                        else:
                            st.info("No questions available in this test.")


                    else:
                        st.info("No questions available.")

                else:
                    st.info(
                        "No approved Mock Tests available right now."
                    )

            else:
                st.info("No Mock Tests available yet.")


            st.stop()

        # WELCOME HEADER
        if st.session_state.get("student_page", "dashboard") == "chatbot":

            st.markdown("""
            <style>
            /* Chatbot Header */
            .chatbot-heading {
                color: white;
                font-size: 32px;
                font-weight: 800;
                margin-bottom: 5px;
            }

            .chatbot-subtitle {
                color: #BFD7FF;
                font-size: 15px;
            }

            /* Chat Messages */
            div[data-testid="stChatMessage"] {
                background: rgba(30, 41, 90, 0.65);
                border: 1px solid rgba(129, 140, 248, 0.25);
                border-radius: 16px;
                padding: 15px;
                margin-bottom: 12px;
            }

            /* Quick Question Buttons */
            section[data-testid="stSidebar"] {
                border-right: 1px solid #3730A3;
            }

            div[data-testid="stButton"] button {
                border-radius: 12px;
                border: 1px solid #6366F1;
                font-weight: 600;
                transition: all 0.3s ease;
            }

            div[data-testid="stButton"] button:hover {
                background: linear-gradient(
                    100deg, #7C3AED, #2563EB
                );
                color: white;
                border-color: #C4B5FD;
            }

            /* Chat Input */
            div[data-testid="stChatInput"] {
                border: 1px solid #6366F1;
                border-radius: 15px;
            }

            </style>
            """, unsafe_allow_html=True)


            
            st.markdown("""
                <div style="
                    background: linear-gradient(
                        120deg, #101F55, #312E81, #4338CA
                    );
                    padding: 25px;
                    border-radius: 18px;
                    border: 1px solid rgba(165,180,252,0.35);
                    box-shadow: 0 8px 25px rgba(0,0,0,0.25);
                    margin-bottom: 20px;
                ">
                    <h1 style="
                        color: #FFFFFF;
                        font-size: 30px;
                        font-weight: 800;
                        margin-bottom: 8px;
                    ">
                        💬 Student Academic Assistant
                    </h1>
                    <p style="
                        color: #C7D2FE;
                        font-size: 15px;
                        margin-bottom: 0;
                    ">
                        Your Personal Academic Chatbot
                    </p>
                </div>
            """, unsafe_allow_html=True)

            st.markdown("""
                <div style="
                    background: rgba(37, 99, 235, 0.12);
                    border: 1px solid rgba(96, 165, 250, 0.35);
                    border-radius: 14px;
                    padding: 15px 18px;
                    color: #DBEAFE;
                    margin-bottom: 20px;
                ">
                    👋 Welcome! I'm your Academic Assistant.
                    Ask me about your marks, performance,
                    subjects and semester details.
                </div>
            """, unsafe_allow_html=True)
            # Chat History
            if "student_chat_history" not in st.session_state:
                st.session_state["student_chat_history"] = []
            
            if st.button(
                "🗑️ Clear Chat",
                key="student_clear_chat"
            ):
                st.session_state["student_chat_history"] = []
                st.rerun()
            
            st.markdown("""
                <h3 style="
                    color: #FFFFFF;
                    font-size: 21px;
                    font-weight: 750;
                    margin-top: 20px;
                    margin-bottom: 15px;
                ">
                    ⚡ Quick Questions
                </h3>
            """, unsafe_allow_html=True)
            col1, col2 = st.columns(2)

            if col1.button("📊 My Average", use_container_width=True):
                st.session_state["student_quick_question"] = "What is my average?"

            if col2.button("🏆 My Performance", use_container_width=True):
                st.session_state["student_quick_question"] = "How is my performance?"

            col3, col4 = st.columns(2)

            if col3.button("📚 Subject Marks", use_container_width=True):
                st.session_state["student_quick_question"] = "Show my subject marks"

            if col4.button("💡 Study Suggestions", use_container_width=True):
                st.session_state["student_quick_question"] = "Give me study suggestions"


            # Display Chat Messages
            for message in st.session_state["student_chat_history"]:
                with st.chat_message(message["role"]):
                    st.write(message["content"])

            # Chat Input
            user_question = st.chat_input("Ask about your academic performance...")
            if not user_question and "student_quick_question" in st.session_state:
                user_question = st.session_state.pop("student_quick_question")

            
            if user_question:
                st.session_state["student_chat_history"].append({
                    "role": "user",
                    "content": user_question
                })

                with st.chat_message("user"):
                    st.write(user_question)

                # Load logged-in student's marks only
                chat_marks_file = DATA_DIR / "marks.csv"

                if chat_marks_file.exists():
                    chat_marks_df = pd.read_csv(
                        chat_marks_file,
                        dtype=str
                    ).fillna("")

                    student_chat_marks = chat_marks_df[
                        chat_marks_df["register_number"]
                        .astype(str).str.strip().str.upper()
                        == st.session_state["logged_user"].strip().upper()
                    ]
                else:
                    student_chat_marks = pd.DataFrame(
                        columns=["subject", "marks", "max_marks", "semester"]
                    )
                with st.chat_message("assistant"):
                    with st.spinner("🤖 Assistant is typing..."):
                        bot_response = get_student_chatbot_response(
                            user_question,
                            student_chat_marks
                        )
                    st.write(bot_response)

                st.session_state["student_chat_history"].append({
                    "role": "assistant",
                    "content": bot_response
                })

            st.stop()

        else:
            st.session_state["student_page"] = "dashboard"
        st.markdown("""
        <div class="welcome-banner">
            <h1>🎓 Welcome Back!</h1>
            <p>Your Academic Journey, Our Priority</p>
        </div>
        """, unsafe_allow_html=True)

        st.subheader("📊 Academic Performance Overview")
        MARKS_FILE = DATA_DIR / "marks.csv"
        total_subjects = 0
        average_marks = 0
        performance = "Pending"
        if MARKS_FILE.exists():
            marks_df = pd.read_csv(MARKS_FILE, dtype=str).fillna("")
            student_marks = marks_df[
                marks_df["register_number"].str.strip().str.upper()
                == st.session_state["logged_user"].strip().upper()
            ]
            if not student_marks.empty:
                numeric_marks = pd.to_numeric(
                    student_marks["marks"], errors="coerce"
                ).dropna()
                total_subjects = student_marks["subject"].nunique()
                if not numeric_marks.empty:
                    average_marks = numeric_marks.mean()
                    if average_marks >= 75:
                        performance = "Excellent"
                    elif average_marks >= 50:
                        performance = "Good"
                    else:
                        performance = "Needs Improvement"
        st.markdown("""
        <style>
        .metric-card {
            background: linear-gradient(
                135deg, rgba(30,64,175,0.35),
                rgba(88,28,135,0.35)
            );
            border: 1px solid rgba(129,140,248,0.5);
            border-radius: 18px;
            padding: 22px;
            min-height: 125px;
            box-shadow: 0 5px 20px rgba(0,0,0,0.2);
        }

        .metric-title {
            color: #BFD7FF;
            font-size: 15px;
            font-weight: 600;
        }

        .metric-value {
            color: white;
            font-size: 29px;
            font-weight: 800;
            margin-top: 12px;
        }
        </style>
        """, unsafe_allow_html=True)

        card1, card2, card3 = st.columns(3)

        with card1:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-title">📚 Total Subjects</div>
                <div class="metric-value">{total_subjects}</div>
            </div>
            """, unsafe_allow_html=True)

        with card2:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-title">📈 Average Marks</div>
                <div class="metric-value">{average_marks:.2f}</div>
            </div>
            """, unsafe_allow_html=True)

        with card3:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-title">🏆 Performance</div>
                <div class="metric-value">{performance}</div>
            </div>
            """, unsafe_allow_html=True)

        st.divider()
        
        student_semester = "Not Available"

        MARKS_FILE = DATA_DIR / "marks.csv"

        if MARKS_FILE.exists():
            marks_df = pd.read_csv(MARKS_FILE, dtype=str).fillna("")

            student_marks = marks_df[
                marks_df["register_number"].str.strip().str.upper()
                == st.session_state["logged_user"].strip().upper()
            ]

            if not student_marks.empty:
                student_semester = str(student_marks["semester"].iloc[0]).zfill(2)

        st.subheader("👤 Student Profile")

        users = pd.read_csv(USERS_FILE, dtype=str).fillna("")

        current_user = users[
            users["user_id"].str.strip().str.upper()
            == st.session_state["logged_user"].strip().upper()
        ]

        if not current_user.empty:
            student_name = current_user.iloc[0]["name"]
            student_id = current_user.iloc[0]["user_id"]
            student_email = current_user.iloc[0]["email"]

            st.markdown("""
            <style>
            .profile-card {
                background: linear-gradient(
                    135deg,
                    rgba(30,64,175,0.35),
                    rgba(88,28,135,0.35)
                );
                border: 1px solid rgba(129,140,248,0.5);
                border-radius: 18px;
                padding: 24px;
                margin-bottom: 20px;
            }

            .profile-label {
                color: #A5B4FC;
                font-size: 13px;
                margin-bottom: 5px;
            }

            .profile-value {
                color: white;
                font-size: 22px;
                font-weight: 700;
                margin-bottom: 18px;
            }
            </style>
            """, unsafe_allow_html=True)

            st.markdown(f"""
            <div class="profile-card">
            <div class="profile-label">👤 STUDENT NAME</div>
            <div class="profile-value">{student_name}</div>
            <div class="profile-label">🆔 REGISTER NUMBER</div>
            <div class="profile-value">{student_id}</div>
            <div class="profile-label">📧 EMAIL ADDRESS</div>
            <div class="profile-value">{student_email}</div>
            <div class="profile-label">🎓 CURRENT SEMESTER</div>
            <div class="profile-value">{student_semester}</div>
            </div>
                        """, unsafe_allow_html=True)
        else:
            st.warning("Student details not found.")

        col1, col2 = st.columns(2)

        with col1:
            st.metric("User ID", st.session_state["logged_user"])

        with col2:
            st.metric("Role", st.session_state["logged_role"].title())

        st.divider()

        st.subheader("📚 Subject-wise Marks")
        MARKS_FILE = DATA_DIR / "marks.csv"
        if MARKS_FILE.exists():
            marks_df = pd.read_csv(MARKS_FILE)
            student_marks = marks_df[
                marks_df["register_number"].str.strip().str.upper()
                == st.session_state["logged_user"].strip().upper()
            ]
            if not student_marks.empty:
                
                styled_marks = (
                    student_marks.style
                    .set_properties(**{
                        "background-color": "#101B55",
                        "color": "#EAF2FF",
                        "border-color": "#3730A3",
                        "font-weight": "600",
                        "padding": "12px"
                    })
                    .set_table_styles([
                        {
                            "selector": "th",
                            "props": [
                                ("background-color", "#312E81"),
                                ("color", "white"),
                                ("font-weight", "bold"),
                                ("padding", "12px")
                            ]
                        }
                    ])
                )

                st.dataframe(
                    styled_marks,
                    use_container_width=True,
                    hide_index=True
                )

                USERS_FILE = DATA_DIR / "users.csv"

                users = pd.read_csv(USERS_FILE, dtype=str).fillna("")

                current_user = users[
                    users["user_id"].str.strip().str.upper()
                    == st.session_state["logged_user"].strip().upper()
                ]

                student_name = (
                    current_user.iloc[0]["name"]
                    if not current_user.empty
                    else st.session_state["logged_user"]
                )
                student_report = student_marks.copy()

                student_report["percentage"] = (
                    student_report["marks"] /
                    student_report["max_marks"] * 100
                )

                average_percentage = student_report["percentage"].mean()

                if average_percentage >= 75:
                    performance = "Excellent"
                elif average_percentage >= 60:
                    performance = "Good"
                else:
                    performance = "Needs Improvement"

                student_report = pd.DataFrame([{
                    "Register Number": st.session_state["logged_user"],
                    "Student Name": student_name,
                    "Average Percentage": average_percentage,
                    "Performance": performance
                }])

                st.markdown("""
                <style>
                div[data-testid="stDownloadButton"] button {
                    background: linear-gradient(
                        90deg, #2563EB, #6D28D9
                    );
                    color: white;
                    border: 1px solid #818CF8;
                    border-radius: 12px;
                    padding: 12px 20px;
                    font-weight: 700;
                    transition: 0.3s ease;
                }

                div[data-testid="stDownloadButton"] button:hover {
                    background: linear-gradient(
                        90deg, #1D4ED8, #581C87
                    );
                    color: white;
                    border: 1px solid #A5B4FC;
                }
                </style>
                """, unsafe_allow_html=True)

                student_pdf = generate_performance_pdf(student_report)

                st.download_button(
                    label="📥 Download My Performance Report (PDF)",
                    data=student_pdf,
                    file_name="My_Performance_Report.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
                student_excel = generate_performance_excel(student_report)

                st.download_button(
                    label="📊 Download My Performance Report (Excel)",
                    data=student_excel,
                    file_name="My_Performance_Report.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )
                st.divider()
                st.subheader("📊 Subject-wise Performance Chart")
                chart_data = student_marks.copy()
                chart_data["marks"] = pd.to_numeric(
                    chart_data["marks"], errors="coerce"
                )
                chart_data = chart_data.dropna(subset=["marks"])
                if not chart_data.empty:
                    subject_colors = {
                        "Tamil": "#38BDF8",
                        "English": "#818CF8",
                        "Python": "#A78BFA",
                        "Computer Networks": "#22D3EE",
                        "Java": "#C084FC",
                        "Data Structure Analysis": "#6366F1"
                    }
                    chart_layers = []

                    for subject, bar_color in subject_colors.items():

                        subject_data = chart_data[
                            chart_data["subject"] == subject
                        ]

                        if not subject_data.empty:

                            layer = alt.Chart(subject_data).mark_bar(
                                color=bar_color,
                                cornerRadiusTopLeft=8,
                                cornerRadiusTopRight=8
                            ).encode(
                                x=alt.X(
                                    "subject:N",
                                    sort=[
                                        "Tamil",
                                        "English",
                                        "Python",
                                        "Computer Networks",
                                        "Java",
                                        "Data Structure Analysis"
                                    ],
                                    axis=alt.Axis(
                                        title="Subjects",
                                        labelColor="#D7E5FF",
                                        titleColor="#FFFFFF"
                                    )
                                ),
                                y=alt.Y(
                                    "marks:Q",
                                    scale=alt.Scale(domain=[0, 100]),
                                    axis=alt.Axis(
                                        title="Marks",
                                        labelColor="#D7E5FF",
                                        titleColor="#FFFFFF"
                                    )
                                ),
                                tooltip=["subject", "marks"]
                            )

                            chart_layers.append(layer)

                    if chart_layers:

                        
                        subject_chart = alt.layer(*chart_layers).properties(
                            height=380,
                            background="transparent",
                        ).configure_view(
                            strokeOpacity=0
                        ).configure_axis(
                            gridColor="#334155",
                            gridOpacity=0.6,
                            domainColor="#64748B",
                            tickColor="#64748B",
                            labelFontSize=12,
                            titleFontSize=14,
                            titleFontWeight="bold"
                        )


                        st.altair_chart(
                            subject_chart,
                            use_container_width=True
                        )
                else:
                    st.info("Chart data is not available.")
                st.divider()

            else:
                st.info("No marks available for this student.")
        else:
            st.warning("Marks file not found.")
        render_student_floating_chatbot()

    st.stop()


if not st.session_state.get("forgot_password", False):

    # Header
        st.markdown("""
        <h1>🎓 Student Performance Portal</h1>
        <p style="color:#BFD7FF;">Analyze • Track • Excel</p>
        """, unsafe_allow_html=True)
        left, right = st.columns([1, 1.1], gap="large")
    # Remaining login page code...
# Left side

        with left:
            st.write("")
            st.write("")
            st.markdown("""
            <div class="campus-section">
            <div class="hero-title">
            Welcome <span class="gradient-text">Back!</span>
            </div>
            <div class="subtitle">
            Your Academic Journey,<br>
            Our Priority
            </div>
            </div>
            """, unsafe_allow_html=True)
            st.write("")
            st.write("")
            c1, c2, c3 = st.columns(3, gap="small")
            with c1:
                st.markdown("""
                <div class="feature-card">
                <div style="font-size:28px;">📈</div>
                <div style="font-weight:600;">Track<br>Performance</div>
                </div>
                """, unsafe_allow_html=True)
            with c2:
                st.markdown("""
                <div class="feature-card">
                <div style="font-size:28px;">👥</div>
                <div style="font-weight:600;">View<br>Attendance</div>
                </div>
                """, unsafe_allow_html=True)
            with c3:
                st.markdown("""
                <div class="feature-card">
                <div style="font-size:28px;">🏆</div>
                <div style="font-weight:600;">Check<br>Results</div>
                </div>
                """, unsafe_allow_html=True)
# Right side        
        with right:
            with st.container(border=True):
                st.markdown(
                "<h2 style='text-align:center;'>Login to Continue</h2>",
                unsafe_allow_html=True
                )
                st.markdown(
                "<p style='text-align:center;color:#D7E5FF;'>Select your role and enter your credentials</p>",
                unsafe_allow_html=True
                )
                role = st.radio(
                    "Select Role",
                    ["🎓 Student", "👥 Staff", "🛡️ Admin"],
                    horizontal=True,
                    label_visibility="visible"
                    )
                user_id = st.text_input(
                    "User ID",
                    placeholder="Enter User ID"
                    )
                password = st.text_input(
                    "Password",
                     type="password",
                     placeholder="Enter Password"
                    )
                remember = st.checkbox("Remember Me")
                login_clicked = st.button(
                    "Login",
                    use_container_width=True
                                )
                if login_clicked:
                    if not user_id.strip() or not password:
                        st.error("Please enter User ID and Password.")
                    elif not USERS_FILE.exists():
                        st.error("User data file not found.")
                    else:
                        users = pd.read_csv(
                        USERS_FILE,
                        dtype=str
                        ).fillna("")
                        entered_user_id = user_id.strip().upper()
                        users["user_id"] = (
                        users["user_id"].str.strip().str.upper()
                        )
                        matched_user = users[
                        users["user_id"] == entered_user_id
                        ]
                        if matched_user.empty:
                            st.error("Invalid User ID or Password.")
                        else:
                            stored_hash = matched_user.iloc[0]["password_hash"]
                            actual_role = matched_user.iloc[0]["role"].strip().lower()
                            selected_role = role.split()[-1].lower()
                            if not verify_password(password, stored_hash):
                                st.error("Invalid User ID or Password.")
                            elif actual_role != selected_role:
                                st.error("Selected role does not match your account.")
                            else:
                                st.session_state["logged_in"] = True
                                st.session_state["logged_user"] = entered_user_id
                                st.session_state["logged_role"] = actual_role
                                st.success("Login successful!")
                                st.rerun()
                if st.button("Forgot Password?", use_container_width=True):
                    st.session_state["forgot_password"] = True
                    st.rerun()

if st.session_state.get("forgot_password", False):

    st.title("🔐 Forgot Password")
    st.write("Reset your account password")

    user_id = st.text_input("User ID", key="reset_user_id")
    email = st.text_input("Registered Email", key="forgot_email")

    if st.button("Send OTP"):

        st.session_state["otp_sent"] = False
        st.session_state["otp_verified"] = False

        for key in [
            "reset_otp", "otp_expiry", "reset_target_user",
            "reset_email", "otp_user_id", "otp_email", "otp_attempts"
        ]:
            st.session_state.pop(key, None)

        if verify_user(user_id, email):

            st.session_state["reset_target_user"] = user_id.strip().upper()
            st.session_state["reset_email"] = email.strip().lower()

            otp = generate_otp(user_id, email)

            if send_email_otp(email, otp):
                st.session_state["otp_sent"] = True
                st.success("OTP sent to your registered email!")
            else:
                st.error("Email sending failed. Check Gmail settings.")

        else:
            st.error("Invalid User ID or Registered Email.")

    if st.session_state.get("otp_sent", False):

        st.success("OTP sent! Enter your OTP.")
        otp = st.text_input("Enter OTP", key="reset_otp_input")

        if st.button("Verify OTP"):

            if verify_otp(
                otp,
                st.session_state["reset_target_user"],
                st.session_state["reset_email"]
            ):
                st.session_state["otp_verified"] = True
                st.success("OTP verified successfully!")
            else:
                st.error("Invalid OTP, expired OTP, or maximum attempts reached.")

    if st.session_state.get("otp_verified", False):

        new_password = st.text_input(
            "New Password", type="password", key="new_password"
        )

        confirm_password = st.text_input(
            "Confirm New Password", type="password", key="confirm_password"
        )

        if st.button("Reset Password"):

            if not new_password or not confirm_password:
                st.error("Please fill both password fields.")

            elif new_password != confirm_password:
                st.error("Passwords do not match.")

            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")

            else:
                updated = update_password(
                    st.session_state["reset_target_user"],
                    new_password
                )

                if updated:
                    st.success("Password updated successfully!")
                    st.session_state["forgot_password"] = False
                    st.session_state["otp_sent"] = False
                    st.session_state["otp_verified"] = False

                    for key in [
                        "reset_otp", "otp_expiry", "reset_target_user",
                        "reset_email", "otp_user_id", "otp_email", "otp_attempts"
                    ]:
                        st.session_state.pop(key, None)

                    st.rerun()

                else:
                    st.error("Password update failed.")

    if st.button("Back to Login"):

        st.session_state["forgot_password"] = False
        st.session_state["otp_sent"] = False
        st.session_state["otp_verified"] = False

        for key in [
            "reset_otp", "otp_expiry", "reset_target_user",
            "reset_email", "otp_user_id", "otp_email", "otp_attempts"
        ]:
            st.session_state.pop(key, None)

        st.rerun()

# Footer
st.markdown("""
<div style="
text-align:center;
color:#BFD7FF;
padding:20px;">
© 2026 Student Performance Portal |
Empowering Students for a Better Tomorrow
</div>
""", unsafe_allow_html=True)