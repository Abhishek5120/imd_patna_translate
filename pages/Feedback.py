import os
import re
import csv
import base64
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from auth import require_login, current_user, current_person_name
from feedback_store import append_row

load_dotenv()

st.set_page_config(
    page_title="Feedback | IMD Multi Language Translator",
    page_icon="🌧️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

require_login()

def get_base64_image(image_path: str) -> str:
    path = Path(image_path)
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()

IMD_LOGO_B64 = get_base64_image("logo/imd_logo.png")
IIT_LOGO_B64 = get_base64_image("logo/iitplogo.png")

# ====================== SHARED CSS (identical to About page) ======================
st.markdown("""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">

<style>
:root{
    --ink:#0D3B4C;
    --ink-soft:#4A6B6A;
    --sky:#F0F7F6;
}

#MainMenu{visibility:hidden;}
footer{visibility:hidden;}
header{visibility:hidden;}
[data-testid="stToolbar"] {display: none !important;}
[data-testid="stDecoration"] {display: none !important;}

*, *::before, *::after {
    box-sizing: border-box;
}

html, body {
    overflow-x: hidden;
    max-width: 100vw;
    font-family:'IBM Plex Sans', sans-serif;
}

.stApp{
    overflow-x: hidden;
    max-width: 100vw;
    background:
        radial-gradient(ellipse 900px 500px at 15% -10%, rgba(26,155,142,0.08), transparent),
        var(--sky);
}

.stMainBlockContainer,
.block-container,
div[data-testid="stMainBlockContainer"] {
    padding-top: 1.2rem !important;
    padding-bottom: 1.5rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
    max-width: 1400px;
    margin-left: auto;
    margin-right: auto;
}

/* NAVBAR */
.navbar{
    position:relative;
    overflow:hidden;
    background: linear-gradient(115deg, #082A35 0%, var(--ink) 55%, #145C68 100%);
    padding: 22px 34px;
    border-radius: 0 0 20px 20px;
    color:#F3F7FB;
    display:flex;
    justify-content:space-between;
    align-items:center;
    margin-bottom: 28px;
    box-shadow: 0 10px 30px rgba(13,59,76,0.28);
    transition: all 0.3s ease;
}
.navbar-left{
    display:flex;
    align-items:center;
    gap:18px;
}
.navbar-left h1{
    margin:0;
    font-family:'Fraunces', serif;
    font-weight:600;
    font-size: 26px;
    line-height: 1.2;
}
.navbar-left p{
    margin: 4px 0 0 0;
    font-size: 13.5px;
    color:#A8D5D0;
}
.navbar-right{
    display: flex !important;
    align-items: center !important;
    gap: 18px !important;
    text-align: right !important;
    font-family:'IBM Plex Mono', monospace;
    font-size: 11.5px;
    color:#8FC9C2;
    line-height:1.7;
}
.navbar-right .tag{
    display:inline-block;
    border:1px solid rgba(255,255,255,0.3);
    border-radius:5px;
    padding:1px 7px;
    margin-left:6px;
    white-space: nowrap;
}

.logo-box {
    background: rgba(255,255,255,0.95);
    border-radius: 12px;
    padding: 5px 7px;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 4px 12px rgba(0,0,0,0.2);
    flex-shrink: 0;
}
.logo-imd {
    height: 68px;
    width: auto;
    object-fit: contain;
    display: block;
}
.logo-iit {
    height: 58px;
    width: auto;
    object-fit: contain;
    display: block;
}

.section-eyebrow{
    font-family:'IBM Plex Mono', monospace;
    font-size: 12px;
    color: var(--ink-soft);
    letter-spacing: 1.5px;
    text-transform: uppercase;
    margin: 0 4px 14px 4px;
}

.about-card {
    background: white;
    border-radius: 14px;
    padding: 28px 32px;
    box-shadow: 0 8px 24px rgba(13,59,76,0.07);
    margin-bottom: 24px;
    line-height: 1.7;
    color: #1a2e2d;
    font-size: 15px;
    word-break: break-word;
}

.about-card h3 {
    font-family: 'Fraunces', serif;
    color: #0D3B4C;
    margin-top: 1.6em;
    margin-bottom: 0.5em;
}

.about-card h3:first-child {
    margin-top: 0;
}

.footer{
    background: linear-gradient(100deg, #082A35, var(--ink));
    color: #DCE7F2;
    text-align: center;
    padding: 22px 18px;
    border-radius: 20px 20px 0 0;
    margin-top: 40px;
    font-size: 13.5px;
}
.footer .footer-title{
    font-family:'Fraunces', serif;
    font-size: 15px;
    color:#FFFFFF;
    margin-bottom: 6px;
}
.footer a{
    color:#8FC9C2;
    text-decoration:none;
    margin: 0 12px;
    transition: color 0.2s ease;
}
.footer a:hover{
    color:#FFFFFF;
}
.footer .fine{
    margin-top: 10px;
    font-size: 12px;
    color:#7BA8A3;
    line-height: 1.5;
}

/* Back button style */
div[data-testid="stButton"] > button {
    background-color: #006666 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    padding: 8px 18px !important;
    font-size: 14px !important;
    transition: all 0.2s ease !important;
}
div[data-testid="stButton"] > button:hover {
    background-color: #008080 !important;
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 16px rgba(0,102,102,0.3) !important;
}

/* =======================================================
   RESPONSIVE MEDIA QUERIES
   ======================================================= */

/* --- Tablet (max-width: 991px) --- */
@media (max-width: 991px) {
    .stMainBlockContainer,
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        padding-left: 1.25rem !important;
        padding-right: 1.25rem !important;
        padding-top: 1rem !important;
    }
    .navbar {
        padding: 18px 24px;
        margin-bottom: 22px;
    }
    .navbar-left h1 {
        font-size: 21px;
    }
    .navbar-left p {
        font-size: 12.5px;
    }
    .logo-imd {
        height: 56px;
    }
    .logo-iit {
        height: 48px;
    }
    .navbar-right {
        font-size: 11px;
        gap: 12px !important;
    }
    .about-card {
        padding: 22px 24px;
    }
}

/* --- Mobile (max-width: 768px) --- */
@media (max-width: 768px) {
    .stMainBlockContainer,
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
        padding-top: 0.8rem !important;
    }

    .navbar {
        flex-direction: column !important;
        align-items: stretch !important;
        gap: 14px !important;
        padding: 16px 16px !important;
        border-radius: 0 0 16px 16px !important;
        margin-bottom: 18px !important;
    }
    .navbar-left {
        justify-content: flex-start !important;
        gap: 14px !important;
    }
    .navbar-left h1 {
        font-size: 18px !important;
    }
    .navbar-left p {
        font-size: 12px !important;
    }
    .navbar-right {
        display: flex !important;
        justify-content: space-between !important;
        align-items: center !important;
        text-align: left !important;
        border-top: 1px solid rgba(255,255,255,0.15) !important;
        padding-top: 12px !important;
        gap: 12px !important;
        font-size: 11px !important;
    }
    .logo-imd {
        height: 48px !important;
    }
    .logo-iit {
        height: 40px !important;
    }
    .logo-box {
        padding: 4px 6px !important;
        border-radius: 8px !important;
    }

    .about-card {
        padding: 18px 16px;
        border-radius: 12px;
        font-size: 14px;
        line-height: 1.6;
        margin-bottom: 18px;
    }
    .about-card h3 {
        font-size: 18px;
        margin-top: 1.3em;
    }

    div[data-testid="stButton"] > button {
        width: 100% !important;
        padding: 10px 16px !important;
        font-size: 14px !important;
    }

    .footer {
        padding: 18px 12px;
        margin-top: 30px;
        font-size: 12.5px;
        border-radius: 16px 16px 0 0;
    }
    .footer a {
        margin: 0 6px;
        display: inline-block;
        padding: 3px 0;
    }
    .footer .fine {
        font-size: 11px;
    }
}

/* --- Small Mobile (max-width: 480px) --- */
@media (max-width: 480px) {
    .stMainBlockContainer,
    .block-container,
    div[data-testid="stMainBlockContainer"] {
        padding-left: 0.6rem !important;
        padding-right: 0.6rem !important;
        padding-top: 0.5rem !important;
    }

    .navbar {
        padding: 12px 12px !important;
        gap: 10px !important;
    }
    .navbar-left {
        gap: 10px !important;
    }
    .navbar-left h1 {
        font-size: 15.5px !important;
    }
    .navbar-left p {
        font-size: 11px !important;
    }
    .navbar-right {
        font-size: 10px !important;
        padding-top: 8px !important;
        gap: 8px !important;
    }
    .logo-imd {
        height: 40px !important;
    }
    .logo-iit {
        height: 34px !important;
    }

    .about-card {
        padding: 14px 12px;
        font-size: 13px;
    }
    .about-card h3 {
        font-size: 16px;
    }
    .footer .footer-title {
        font-size: 13.5px;
    }
}
</style>
""", unsafe_allow_html=True)

# ====================== FEEDBACK-PAGE-ONLY CSS (form widgets & survey) ======================
st.markdown("""
<style>
div.st-key-survey_card,
div.st-key-feedback_card{
    background: white;
    border-radius: 14px;
    padding: 28px 32px;
    box-shadow: 0 8px 24px rgba(13,59,76,0.07);
    margin-bottom: 24px;
}
.fb-head h3{
    font-family: 'Fraunces', serif;
    color: #0D3B4C;
    margin: 0 0 6px 0;
    padding: 0;
    font-size: 22px;
}
.fb-head p{ color:#4A6B6A; font-size:14px; margin:0 0 16px 0; line-height: 1.5; }

/* Survey card styling */
.survey-question-block {
    background: #F8FBFA;
    border: 1px solid #DCECE9;
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 16px;
    transition: all 0.2s ease;
}
.survey-question-block:hover {
    border-color: #008080;
    box-shadow: 0 4px 12px rgba(0, 102, 102, 0.08);
}
.survey-q-title {
    font-size: 15px;
    font-weight: 600;
    color: #0D3B4C;
    margin-bottom: 10px;
    line-height: 1.45;
}
.survey-status-bar {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: #E8F5F3;
    color: #006666;
    border: 1px solid #B6E0DB;
    border-radius: 20px;
    padding: 6px 16px;
    font-size: 13px;
    font-weight: 500;
    margin-bottom: 18px;
}
.survey-status-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #00A884;
    display: inline-block;
}

/* Radio button horizontal styling in survey card */
div.st-key-survey_card div[data-testid="stRadio"] > div[role="radiogroup"] {
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 12px !important;
    margin-top: 2px !important;
}
div.st-key-survey_card div[data-testid="stRadio"] label {
    background: #FFFFFF;
    border: 1.5px solid #D0E4E2;
    border-radius: 8px;
    padding: 6px 14px 6px 10px;
    cursor: pointer;
    transition: all 0.15s ease;
    margin: 0 !important;
}
div.st-key-survey_card div[data-testid="stRadio"] label:hover {
    border-color: #008080;
    background: #F0F7F6;
}
div.st-key-survey_card div[data-testid="stRadio"] label:has(input:checked) {
    border-color: #006666 !important;
    background: #E6F3F2 !important;
    font-weight: 600 !important;
}

div.st-key-feedback_card label p{
    color:#0D3B4C !important; font-weight:500 !important; font-size:13.5px !important;
}
div.st-key-feedback_card div[data-baseweb="input"],
div.st-key-feedback_card div[data-baseweb="textarea"],
div.st-key-feedback_card div[data-baseweb="select"]{
    border:1.5px solid #D0E4E2 !important; border-radius:10px !important; background:#FCFDFE !important;
}
div.st-key-feedback_card div[data-baseweb="input"]:focus-within,
div.st-key-feedback_card div[data-baseweb="textarea"]:focus-within,
div.st-key-feedback_card div[data-baseweb="select"]:focus-within{
    border-color:#008080 !important; box-shadow:0 0 0 3px rgba(0,128,128,0.2) !important;
}
div.st-key-feedback_card div[data-testid="stForm"]{ border:none !important; padding:0 !important; }
div[data-testid="stFormSubmitButton"] button{
    background-color:#006666 !important; color:#FFFFFF !important; border:none !important;
    border-radius:10px !important; font-weight:600 !important; padding:8px 28px !important;
}
div[data-testid="stFormSubmitButton"] button:hover{
    background-color:#008080 !important; transform:translateY(-2px) !important;
    box-shadow:0 6px 16px rgba(0,102,102,0.3) !important;
}
/* teal checkbox tick (works on old BaseWeb and new React-Aria checkboxes) */
div[data-testid="stCheckbox"] label:has(input:checked) > span:first-child,
div[data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type{
    background-color:#006666 !important; border-color:#006666 !important;
}
.fb-example-head{ color:#0D3B4C; font-weight:600; font-size:14px; margin:6px 0 -4px 0; }
.fb-required{ color:#C0392B; }
.fb-note{ font-size:12.5px; color:#4A6B6A; margin-top:6px; }
@media (max-width: 768px){
    div.st-key-survey_card,
    div.st-key-feedback_card{ padding:18px 16px; border-radius:12px; }
    .survey-question-block { padding: 12px 14px; }
}
@media (max-width: 480px){
    div.st-key-survey_card,
    div.st-key-feedback_card{ padding:14px 12px; }
    .survey-question-block { padding: 10px 12px; }
}
</style>
""", unsafe_allow_html=True)

# ====================== NAVBAR ======================
st.markdown(f"""
<div class="navbar">
    <div class="navbar-left">
        <div class="logo-box">
            <img src="data:image/png;base64,{IMD_LOGO_B64}" class="logo-imd" alt="IMD">
        </div>
        <div>
            <h1>India Meteorological Department</h1>
            <p>IMD Bihar &nbsp;|&nbsp; Multi Language Translator</p>
        </div>
    </div>
    <div class="navbar-right">
        <div>
            Official Content Translation Tool<br>
            Hindi|English &nbsp;<span class="tag">⇄</span>&nbsp; Regional language
        </div>
        <div class="logo-box">
            <img src="data:image/png;base64,{IIT_LOGO_B64}" class="logo-iit" alt="IIT Patna">
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="section-eyebrow">Feedback</div>', unsafe_allow_html=True)

if st.button("← Back to Translator", use_container_width=False):
    st.switch_page("app.py")

# ====================== EMAIL / STORAGE CONFIG (.env) ======================
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
FEEDBACK_FROM = os.environ.get("FEEDBACK_FROM", SMTP_USER)
FEEDBACK_TO = [e.strip() for e in os.environ.get("FEEDBACK_TO", "").split(",") if e.strip()]
FEEDBACK_LOG = Path(os.environ.get("FEEDBACK_LOG", "contribution_log.csv"))
SURVEY_LOG = Path(os.environ.get("FEEDBACK_SURVEY_LOG", "feedback_survey.csv"))

EMAIL_ENABLED = bool(SMTP_HOST and FEEDBACK_FROM and FEEDBACK_TO and SMTP_PASSWORD)

FEEDBACK_TYPES = ["Translation quality", "Bug / error", "Feature request", "General feedback"]
LANG_PAIRS = [
    "Not specific",
    "Hindi → Maithili", "Hindi → Urdu", "Hindi → Bhojpuri", 
    "English → Hindi", "English → Maithili", "English → Urdu",
    "English → Bhojpuri", 
]
RATINGS = ["1 - Poor", "2 - Fair", "3 - Good", "4 - Very good", "5 - Excellent"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ====================== EVALUATION SURVEY CONFIG ======================
SURVEY_OPTIONS = [
    "a) Excellent",
    "b) Very Good",
    "c) Good",
    "d) Moderate",
    "e) Poor",
]

SURVEY_QUESTIONS = [
    {
        "id": "q1_usefulness",
        "key": "survey_q1",
        "num": 1,
        "text": "1) What is your opinion about the usefulness of the IITP-IMD for your needs?",
        "short_title": "Usefulness for needs",
    },
    {
        "id": "q2_translation_quality",
        "key": "survey_q2",
        "num": 2,
        "text": "2) What do you feel about overall Translation Quality of IITP-IMD Software?",
        "short_title": "Overall Translation Quality",
    },
    {
        "id": "q3_full_meaning",
        "key": "survey_q3",
        "num": 3,
        "text": "3) What is your view about the availability of full meaning of input text in the translation by IITP-IMD?",
        "short_title": "Availability of full meaning",
    },
    {
        "id": "q4_fluency_and_use",
        "key": "survey_q4",
        "num": 4,
        "text": "4) How would you rate the fluency and use of translation output of IITP-IMD in real-life work?",
        "short_title": "Fluency and real-life use",
    },
    {
        "id": "q5_time_taken",
        "key": "survey_q5",
        "num": 5,
        "text": "5) What are your views about the time taken for translation by IITP-IMD?",
        "short_title": "Time taken for translation",
    },
]

SURVEY_FIELDNAMES = [
    "submitted_at",
    "login_user",
    "q1_usefulness",
    "q2_translation_quality",
    "q3_full_meaning",
    "q4_fluency_and_use",
    "q5_time_taken",
]


def load_user_survey_response(user: str) -> dict:
    """Loads the last recorded evaluation response for the given user from CSV."""
    if not SURVEY_LOG.exists():
        return {}
    try:
        with open(SURVEY_LOG, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            last_match = {}
            for r in reader:
                if r.get("login_user") == user:
                    last_match = r
            return last_match
    except Exception as exc:
        print(f"[survey] error loading responses: {exc}")
        return {}


def save_or_update_survey(user: str, q1, q2, q3, q4, q5, timestamp: str) -> bool:
    """
    Saves a new survey row or updates an existing row for the current user in CSV.
    Uses safe atomic file write to prevent any data loss or corruption.
    """
    rows = []
    found = False
    if SURVEY_LOG.exists():
        try:
            with open(SURVEY_LOG, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    if r.get("login_user") == user:
                        updated = dict(r)
                        updated["submitted_at"] = timestamp
                        if q1 is not None:
                            updated["q1_usefulness"] = q1
                        if q2 is not None:
                            updated["q2_translation_quality"] = q2
                        if q3 is not None:
                            updated["q3_full_meaning"] = q3
                        if q4 is not None:
                            updated["q4_fluency_and_use"] = q4
                        if q5 is not None:
                            updated["q5_time_taken"] = q5
                        rows.append(updated)
                        found = True
                    else:
                        rows.append(r)
        except Exception as exc:
            print(f"[survey] error reading existing CSV: {exc}")

    if not found:
        rows.append({
            "submitted_at": timestamp,
            "login_user": user or "",
            "q1_usefulness": q1 or "",
            "q2_translation_quality": q2 or "",
            "q3_full_meaning": q3 or "",
            "q4_fluency_and_use": q4 or "",
            "q5_time_taken": q5 or "",
        })

    try:
        tmp_path = SURVEY_LOG.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=SURVEY_FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
        tmp_path.replace(SURVEY_LOG)
        return True
    except Exception as exc:
        print(f"[survey] error writing CSV: {exc}")
        return False


def save_feedback_locally(row: dict):
    """Backup copy of every submission, so nothing is lost if email fails.
    Written through feedback_store, which keeps the existing CSV columns and rows intact."""
    append_row(row, FEEDBACK_LOG)


def send_feedback_email(row: dict, cc_sender: bool):
    if not (SMTP_HOST and FEEDBACK_FROM and FEEDBACK_TO):
        raise RuntimeError("Email is not configured (SMTP_HOST / FEEDBACK_FROM / FEEDBACK_TO in .env).")

    msg = EmailMessage()
    msg["Subject"] = f"[IMD Translator Feedback] {row['type']} | {row['rating']} | {row['name']}"
    msg["From"] = FEEDBACK_FROM
    msg["To"] = ", ".join(FEEDBACK_TO)
    msg["Reply-To"] = row["email"]
    if cc_sender:
        msg["Cc"] = row["email"]

    lines = [
        "New feedback from the IMD Multi Language Translator",
        "",
        f"Submitted at : {row['submitted_at']}",
        f"Signed-in as : {row['login_user']}",
        f"Name         : {row['name']}",
        f"Email        : {row['email']}",
        f"Office       : {row['office'] or '-'}",
        f"Type         : {row['type']}",
        f"Language pair: {row['language_pair']}",
        f"Rating       : {row['rating']}",
        "",
        "Correct translation:",
        row["message"],
    ]
    if row.get("source_text"):
        lines += ["", "Source text:", row["source_text"]]
    if row.get("received_translation"):
        lines += ["", "Translation received:", row["received_translation"]]

    survey_items = [
        ("1) Usefulness for needs", st.session_state.get("survey_q1")),
        ("2) Overall Translation Quality", st.session_state.get("survey_q2")),
        ("3) Full meaning preservation", st.session_state.get("survey_q3")),
        ("4) Fluency and real-life use", st.session_state.get("survey_q4")),
        ("5) Translation time taken", st.session_state.get("survey_q5")),
    ]
    if any(val for _, val in survey_items):
        lines += ["", "Evaluation Survey Ratings:"]
        for label, val in survey_items:
            lines.append(f"  - {label}: {val or 'Not rated'}")

    msg.set_content("\n".join(lines))

    recipients = FEEDBACK_TO + ([row["email"]] if cc_sender else [])
    if SMTP_PORT == 465:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as server:
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg, to_addrs=recipients)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as server:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls()
                server.ehlo()
            if SMTP_USER:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg, to_addrs=recipients)


# ====================== SECTION 1: SYSTEM EVALUATION SURVEY ======================
active_user = current_user() or "anonymous"

def on_survey_change():
    """Triggered automatically once an option is chosen on any survey question."""
    user = current_user() or "anonymous"
    q1 = st.session_state.get("survey_q1")
    q2 = st.session_state.get("survey_q2")
    q3 = st.session_state.get("survey_q3")
    q4 = st.session_state.get("survey_q4")
    q5 = st.session_state.get("survey_q5")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ok = save_or_update_survey(user, q1, q2, q3, q4, q5, now_str)
    if ok:
        st.session_state["survey_saved_at"] = now_str
        st.session_state["survey_just_updated"] = True


def on_reset_survey():
    """Triggered before script re-run to safely clear survey selections in session state."""
    user = current_user() or "anonymous"
    for q in ["survey_q1", "survey_q2", "survey_q3", "survey_q4", "survey_q5"]:
        st.session_state[q] = None
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_or_update_survey(user, "", "", "", "", "", now_str)
    st.session_state["survey_saved_at"] = None

# Pre-load existing answers for this user from CSV if first time visiting
init_key = f"_survey_init_{active_user}"
if init_key not in st.session_state:
    saved = load_user_survey_response(active_user)
    st.session_state["survey_q1"] = saved.get("q1_usefulness") or None
    st.session_state["survey_q2"] = saved.get("q2_translation_quality") or None
    st.session_state["survey_q3"] = saved.get("q3_full_meaning") or None
    st.session_state["survey_q4"] = saved.get("q4_fluency_and_use") or None
    st.session_state["survey_q5"] = saved.get("q5_time_taken") or None
    st.session_state["survey_saved_at"] = saved.get("submitted_at") or None
    st.session_state[init_key] = True

with st.container(key="survey_card"):
    st.markdown("""
    <div class="fb-head">
        <h3>IITP-IMD System Evaluation</h3>
        <p>Please share your opinion on the performance and usability of the IITP-IMD Translation Software across the 5 evaluation criteria below. Once an option is chosen, your response is saved/updated in the CSV file automatically.</p>
    </div>
    """, unsafe_allow_html=True)

    if st.session_state.get("survey_just_updated"):
        st.toast("Feedback response saved/updated in CSV file!", icon="💾")
        st.session_state.pop("survey_just_updated", None)

    saved_time = st.session_state.get("survey_saved_at")
    if saved_time:
        st.markdown(
            f'<div class="survey-status-bar"><span class="survey-status-dot"></span> Response saved/updated in <code>feedback_survey.csv</code> at: <strong>{saved_time}</strong> &nbsp;|&nbsp; User: <strong>{active_user}</strong></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="survey-status-bar" style="background:#F0F4F8; color:#3B5A6F; border-color:#CBD9E4;"><span class="survey-status-dot" style="background:#8FA4B5;"></span> Choose an option below. Responses are automatically saved/updated in <code>feedback_survey.csv</code> once an option is selected. &nbsp;|&nbsp; User: <strong>{active_user}</strong></div>',
            unsafe_allow_html=True,
        )

    for item in SURVEY_QUESTIONS:
        st.markdown(
            f'<div class="survey-question-block"><div class="survey-q-title">{item["text"]}</div>',
            unsafe_allow_html=True,
        )
        st.radio(
            label=item["text"],
            options=SURVEY_OPTIONS,
            key=item["key"],
            index=None,
            horizontal=True,
            on_change=on_survey_change,
            label_visibility="collapsed",
        )
        st.markdown('</div>', unsafe_allow_html=True)

    col_btn1, col_btn2 = st.columns([1.5, 1])
    with col_btn1:
        if st.button("💾 Save / Confirm Survey Responses", key="btn_save_survey"):
            on_survey_change()
            st.success("Your evaluation responses have been saved/updated in the CSV file!")
            st.rerun()
    with col_btn2:
        st.button("↺ Reset Survey Choices", key="btn_reset_survey", on_click=on_reset_survey)


# ====================== SECTION 2: VIEW & EXPORT LOGS ======================
if SURVEY_LOG.exists() or FEEDBACK_LOG.exists():
    with st.expander("📋 View & Export Feedback Records"):
        tab1, tab2 = st.tabs(["⭐ System Evaluation Survey Log", "💬 Translation Contribution Log"])
        with tab1:
            if SURVEY_LOG.exists():
                try:
                    import pandas as pd
                    df_survey = pd.read_csv(SURVEY_LOG)
                    st.caption(f"Total recorded evaluation responses: {len(df_survey)}")
                    st.dataframe(df_survey, use_container_width=True)
                    st.download_button(
                        label="📥 Download feedback_survey.csv",
                        data=SURVEY_LOG.read_bytes(),
                        file_name="feedback_survey.csv",
                        mime="text/csv",
                        key="download_survey_log",
                    )
                except Exception as exc:
                    st.caption(f"Could not load survey log preview: {exc}")
            else:
                st.caption("No survey responses recorded yet.")

        with tab2:
            if FEEDBACK_LOG.exists():
                try:
                    import pandas as pd
                    df_fb = pd.read_csv(FEEDBACK_LOG)
                    st.caption(f"Total recorded translation contributions: {len(df_fb)}")
                    st.dataframe(df_fb, use_container_width=True)
                    st.download_button(
                        label="📥 Download contribution_log.csv",
                        data=FEEDBACK_LOG.read_bytes(),
                        file_name="contribution_log.csv",
                        mime="text/csv",
                        key="download_feedback_log",
                    )
                except Exception as exc:
                    st.caption(f"Could not load contribution log preview: {exc}")
            else:
                st.caption("No translation contributions recorded yet.")


# ====================== FOOTER ======================
st.markdown("""
<div class="footer">
    <div class="footer-title">India Meteorological Department</div>
    <div>
        <a href="/" target="_self">Translator</a> |
        <a href="/About" target="_self">About</a> |
        <a href="https://mausam.imd.gov.in/patna/" target="_blank">IMD Patna</a> |
        <a href="https://mausam.imd.gov.in/" target="_blank">IMD India</a> |
        <a href="https://www.iitp.ac.in/" target="_blank">IIT Patna</a> |
        <a href="https://www.iitp.ac.in/~ai-nlp-ml/" target="_blank">AI-NLP-ML Group</a> |
        <a href="/?logout=1" target="_self">Logout</a>
    </div>
    <div class="fine">
        © 2026 Meteorological Centre, Patna | India Meteorological Department<br>
        Multi-Language Content Translation Tool developed by IIT Patna for IMD Bihar
    </div>
</div>
""", unsafe_allow_html=True)