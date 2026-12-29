"""
auth.py — Login gate for the IMD Multi Language Translator.

Usage (first lines of every page, right after st.set_page_config):

    from auth import require_login
    require_login()

How it works
------------
* Users, their password hashes and their person names live in .env as
  APP_USERS (see make_user.py). Entry format:  username:hash:Person%20Name
  (the name is URL-encoded; older entries without a name still work).
* After a successful sign-in a signed cookie (HMAC-SHA256 with AUTH_SECRET) is
  stored in the browser, so the user stays signed in when the HTML footer
  links (About / Feedback) reload the page.
* Visiting  /?logout=1  (the "Logout" footer link) signs the user out.
"""

import os
import time
import hmac
import base64
import hashlib
import secrets
from pathlib import Path
from urllib.parse import quote, unquote

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv, dotenv_values

# .env is looked up next to this file (the project folder), not the current
# working directory, so it is found however `streamlit run` is started.
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

# ====================== CONFIG ======================
COOKIE_NAME = "imd_translator_auth"
REMEMBER_DAYS = 7               # "Keep me signed in" duration
SESSION_HOURS = 12              # token lifetime when "Keep me signed in" is off
MAX_ATTEMPTS = 5                # wrong passwords before a short lock-out
LOCKOUT_SECONDS = 60
PBKDF2_ITERATIONS = 200_000

_AUTH_SECRET = os.environ.get("AUTH_SECRET", "")
if not _AUTH_SECRET:
    # Works, but every server restart signs everyone out. Set AUTH_SECRET in .env.
    _AUTH_SECRET = secrets.token_hex(32)
    print("[auth] WARNING: AUTH_SECRET not set in .env - using a temporary secret.")


# ====================== USERS / PASSWORDS ======================
def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Returns 'iterations.salt_hex.hash_hex' (no characters that need escaping in .env)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{iterations}.{salt.hex()}.{digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        iterations, salt_hex, hash_hex = stored.split(".")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except Exception:
        return False


def encode_person_name(name: str) -> str:
    """Person names may contain spaces, commas or Devanagari, so they are URL-encoded in .env."""
    return quote((name or "").strip(), safe="")


def _load_accounts() -> dict:
    """APP_USERS=user1:hash1:Person%20Name,user2:hash2   ->  {user: (hash, person_name)}"""
    accounts = {}
    raw = os.environ.get("APP_USERS", "")
    # Re-read .env on every call, so newly added users work without a restart.
    if ENV_PATH.exists():
        raw = dotenv_values(ENV_PATH).get("APP_USERS") or raw
    raw = raw.strip().strip("'\"")
    for entry in raw.split(","):
        entry = entry.strip()
        if ":" in entry:
            parts = entry.split(":", 2)
            username = parts[0].strip().lower()
            pw_hash = parts[1].strip()
            person = unquote(parts[2]).strip() if len(parts) > 2 else ""
            accounts[username] = (pw_hash, person)
    return accounts


def _load_users() -> dict:
    """{user: password_hash} (person names left out)."""
    return {u: h for u, (h, _) in _load_accounts().items()}


def person_name_for(username: str) -> str:
    """Person name recorded for a username at ID creation ('' if none)."""
    return _load_accounts().get((username or "").lower(), ("", ""))[1]


# ====================== SIGNED COOKIE TOKEN ======================
def _sign(payload: str, pw_hash: str) -> str:
    # The stored password hash is part of the signature, so changing a user's
    # password (or removing the user) invalidates their existing cookies.
    key = (_AUTH_SECRET + pw_hash).encode("utf-8")
    return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _make_token(username: str, lifetime_seconds: int) -> str:
    users = _load_users()
    exp = int(time.time()) + lifetime_seconds
    payload = f"{username}|{exp}"
    raw = f"{payload}|{_sign(payload, users.get(username, ''))}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _read_token(token: str):
    """Returns the username if the token is valid and unexpired, else None."""
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        username, exp, sig = raw.rsplit("|", 2)
        users = _load_users()
        if username not in users or int(exp) < time.time():
            return None
        if hmac.compare_digest(sig, _sign(f"{username}|{exp}", users[username])):
            return username
    except Exception:
        pass
    return None


def _get_cookie(name: str):
    try:
        return st.context.cookies.get(name)  # Streamlit >= 1.37
    except Exception:
        return None


def _run_hidden_js(js: str, key: str):
    """Runs a small script in a hidden container (takes no space on the page)."""
    with st.container(key=key):
        st.markdown(
            f"<style>div.st-key-{key}{{display:none !important;}}</style>",
            unsafe_allow_html=True,
        )
        components.html(f"<script>{js}</script>", height=0)


def _set_cookie_js(token: str, max_age):
    age = f"; max-age={int(max_age)}" if max_age else ""
    return (
        f"window.parent.document.cookie = '{COOKIE_NAME}={token}; path=/{age}; SameSite=Strict';"
    )


def _clear_cookie_js():
    return f"window.parent.document.cookie = '{COOKIE_NAME}=; path=/; max-age=0; SameSite=Strict';"


# ====================== PUBLIC API ======================
def current_user():
    return st.session_state.get("auth_user")


def current_person_name() -> str:
    """Person name of the signed-in user ('' if the ID was created without one)."""
    user = current_user()
    if not user:
        return ""
    if "auth_person_name" not in st.session_state:
        st.session_state.auth_person_name = person_name_for(user)
    return st.session_state.auth_person_name


def require_login():
    """Call at the top of every page. Shows the login page and stops if not signed in."""
    # ---- Logout (footer link: /?logout=1) ----
    if st.query_params.get("logout"):
        for k in ("auth_user", "auth_person_name", "_auth_cookie"):
            st.session_state.pop(k, None)
        st.session_state._logged_out = True       # ignore the old cookie in this session
        st.session_state._clear_cookie = True
        st.session_state._just_logged_out = True
        st.query_params.clear()

    # ---- Already signed in during this session ----
    if st.session_state.get("auth_user"):
        pending = st.session_state.pop("_auth_cookie", None)
        if pending:
            token, max_age = pending
            _run_hidden_js(_set_cookie_js(token, max_age), "imd_auth_cookie")
        return

    # ---- Signed in earlier (valid cookie in the browser) ----
    if not st.session_state.get("_logged_out"):
        cookie = _get_cookie(COOKIE_NAME)
        user = _read_token(cookie) if cookie else None
        if user:
            st.session_state.auth_user = user
            st.session_state.auth_person_name = person_name_for(user)
            return

    _render_login_page()
    st.stop()


# ====================== LOGIN PAGE UI ======================
def _b64_image(path: str) -> str:
    p = Path(path)
    return base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


_LOGIN_CSS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">

<style>
:root{
    --ink:#0D3B4C; --ink-soft:#4A6B6A; --sky:#F0F7F6; --line:#D0E4E2;
}
#MainMenu{visibility:hidden;} footer{visibility:hidden;} header{visibility:hidden;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"]{display:none !important;}

html, body, [class*="css"]{ font-family:'IBM Plex Sans', sans-serif; }
.stApp{
    background:
        radial-gradient(ellipse 900px 500px at 15% -10%, rgba(26,155,142,0.08), transparent),
        var(--sky);
}
.stMainBlockContainer, .block-container, div[data-testid="stMainBlockContainer"]{
    padding-top:1.2rem !important; padding-bottom:1rem !important;
    padding-left:1.5rem !important; padding-right:1.5rem !important;
}

/* ---- Navbar (same as translator) ---- */
.navbar{
    position:relative; overflow:hidden;
    background: linear-gradient(115deg, #082A35 0%, var(--ink) 55%, #145C68 100%);
    padding:22px 34px; border-radius:0 0 20px 20px; color:#F3F7FB;
    display:flex; justify-content:space-between; align-items:center;
    margin-bottom:28px; box-shadow:0 10px 30px rgba(13,59,76,0.28);
}
.navbar-left{ display:flex; align-items:center; gap:18px; }
.navbar-left h1{ margin:0; font-family:'Fraunces', serif; font-weight:600; font-size:26px; }
.navbar-left p{ margin:4px 0 0 0; font-size:13.5px; color:#A8D5D0; }
.navbar-right{
    display:flex; align-items:center; gap:18px; text-align:right;
    font-family:'IBM Plex Mono', monospace; font-size:11.5px; color:#8FC9C2; line-height:1.7;
}
.navbar-right .tag{ display:inline-block; border:1px solid rgba(255,255,255,0.3); border-radius:5px; padding:1px 7px; margin-left:6px; }
.logo-box{
    background:rgba(255,255,255,0.95); border-radius:12px; padding:5px 7px;
    display:flex; align-items:center; justify-content:center;
    box-shadow:0 4px 12px rgba(0,0,0,0.2); flex-shrink:0;
}
.logo-imd{ height:68px; width:auto; object-fit:contain; }
.logo-iit{ height:58px; width:auto; object-fit:contain; }

.section-eyebrow{
    font-family:'IBM Plex Mono', monospace; font-size:12px; color:var(--ink-soft);
    letter-spacing:1.5px; text-transform:uppercase; margin:0 4px 14px 4px;
}

/* ---- Login card ---- */
div[data-testid="stForm"]{
    background:#FFFFFF; border:1px solid var(--line) !important; border-radius:16px !important;
    padding:26px 28px 18px 28px !important; box-shadow:0 8px 24px rgba(13,59,76,0.07);
}
.login-head{ text-align:center; margin-bottom:6px; }
.login-icon{
    width:52px; height:52px; border-radius:50%; background:#E1F5EE; color:#006666;
    display:inline-flex; align-items:center; justify-content:center; font-size:24px;
}
.login-head h2{
    font-family:'Fraunces', serif; color:var(--ink); font-weight:600;
    font-size:22px; margin:10px 0 2px 0; padding:0;
}
.login-head p{ font-size:13px; color:var(--ink-soft); margin:0; }
div[data-testid="stForm"] label p{ color:var(--ink) !important; font-weight:500 !important; font-size:13.5px !important; }
div[data-testid="stForm"] div[data-baseweb="input"]{
    border:1.5px solid var(--line) !important; border-radius:10px !important; background:#FCFDFE !important;
}
div[data-testid="stForm"] div[data-baseweb="input"]:focus-within{
    border-color:#008080 !important; box-shadow:0 0 0 3px rgba(0,128,128,0.2) !important;
}
div[data-testid="stFormSubmitButton"] button{
    width:100%; background:#006666 !important; color:#FFFFFF !important; border:none !important;
    border-radius:12px !important; font-weight:600 !important; padding:10px 0 !important;
}
div[data-testid="stFormSubmitButton"] button:hover{
    background:#008080 !important; transform:translateY(-2px);
    box-shadow:0 8px 20px rgba(0,102,102,0.35) !important;
}
/* teal checkbox tick (works on old BaseWeb and new React-Aria checkboxes) */
div[data-testid="stCheckbox"] label:has(input:checked) > span:first-child,
div[data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type{
    background-color:#006666 !important; border-color:#006666 !important;
}
.login-note{ text-align:center; font-size:12px; color:var(--ink-soft); margin-top:10px; }

/* ---- Footer (same as translator) ---- */
.footer{
    background:linear-gradient(100deg, #082A35, var(--ink)); color:#DCE7F2; text-align:center;
    padding:22px 18px; border-radius:20px 20px 0 0; margin-top:40px; font-size:13.5px;
}
.footer .footer-title{ font-family:'Fraunces', serif; font-size:15px; color:#FFFFFF; margin-bottom:6px; }
.footer a{ color:#8FC9C2; text-decoration:none; margin:0 12px; }
.footer .fine{ margin-top:10px; font-size:12px; color:#7BA8A3; }

@media (max-width: 768px){
    .stMainBlockContainer, .block-container, div[data-testid="stMainBlockContainer"]{
        padding-left:0.75rem !important; padding-right:0.75rem !important;
    }
    .navbar{ flex-direction:column !important; align-items:center !important; text-align:center !important; gap:14px !important; padding:18px 16px !important; }
    .navbar-left{ flex-direction:column !important; gap:10px !important; }
    .navbar-left h1{ font-size:19px !important; line-height:1.25 !important; }
    .navbar-left p{ font-size:12.5px !important; }
    .navbar-right{ flex-direction:column !important; gap:10px !important; text-align:center !important; font-size:10.5px !important; }
    .logo-imd{ height:52px !important; } .logo-iit{ height:46px !important; }
    div[data-testid="stForm"]{ padding:20px 18px 14px 18px !important; }
}
</style>
"""


def _render_login_page():
    st.markdown(_LOGIN_CSS, unsafe_allow_html=True)

    if st.session_state.pop("_clear_cookie", False):
        _run_hidden_js(_clear_cookie_js(), "imd_auth_clear")

    imd_logo = _b64_image("imd_logo.png")
    iit_logo = _b64_image("iitplogo.png")
    st.markdown(f"""
    <div class="navbar">
        <div class="navbar-left">
            <div class="logo-box"><img src="data:image/png;base64,{imd_logo}" class="logo-imd" alt="IMD"></div>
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
            <div class="logo-box"><img src="data:image/png;base64,{iit_logo}" class="logo-iit" alt="IIT Patna"></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown('<div class="section-eyebrow">Secure Sign-in</div>', unsafe_allow_html=True)

    _, mid, _ = st.columns([1, 1.05, 1])
    with mid:
        if st.session_state.pop("_just_logged_out", False):
            st.info("You have been signed out.")

        users = _load_users()
        if not users:
            if not ENV_PATH.exists():
                detail = f"No .env file found at {ENV_PATH}"
            elif "APP_USERS" not in dotenv_values(ENV_PATH):
                detail = f"{ENV_PATH} has no APP_USERS line"
            else:
                detail = f"APP_USERS in {ENV_PATH} is empty or not in the form user:hash"
            st.error(
                f"No users are configured. {detail}. "
                "Run  python make_user.py  in the project folder to add one."
            )

        locked_for = int(st.session_state.get("_lock_until", 0) - time.time())

        with st.form("login_form", clear_on_submit=False):
            st.markdown("""
            <div class="login-head">
                <div class="login-icon">🔒</div>
                <h2>Sign in to continue</h2>
                <p>Authorised IMD Bihar personnel only</p>
            </div>
            """, unsafe_allow_html=True)
            username = st.text_input("Username", placeholder="Enter your username")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            remember = st.checkbox(f"Keep me signed in for {REMEMBER_DAYS} days", value=True)
            submitted = st.form_submit_button("Sign in →", use_container_width=True)

        st.markdown(
            '<div class="login-note">Need access? Contact the Meteorological Centre, Patna.</div>',
            unsafe_allow_html=True,
        )

        if submitted:
            uname = (username or "").strip().lower()
            if locked_for > 0:
                st.error(f"Too many failed attempts. Try again in {locked_for} seconds.")
            elif not uname or not password:
                st.warning("Enter your username and password.")
            elif uname in users and _verify_password(password, users[uname]):
                lifetime = REMEMBER_DAYS * 86400 if remember else SESSION_HOURS * 3600
                st.session_state.auth_user = uname
                st.session_state.auth_person_name = person_name_for(uname)
                st.session_state._auth_cookie = (
                    _make_token(uname, lifetime),
                    lifetime if remember else None,   # None = cookie ends when browser closes
                )
                st.session_state._fail_count = 0
                st.session_state._logged_out = False
                st.rerun()
            else:
                fails = st.session_state.get("_fail_count", 0) + 1
                st.session_state._fail_count = fails
                if fails >= MAX_ATTEMPTS:
                    st.session_state._lock_until = time.time() + LOCKOUT_SECONDS
                    st.session_state._fail_count = 0
                    st.error(f"Too many failed attempts. Try again in {LOCKOUT_SECONDS} seconds.")
                else:
                    st.error("Incorrect username or password.")

    st.markdown("""
    <div class="footer">
        <div class="footer-title">India Meteorological Department</div>
        <div>
            <a href="https://mausam.imd.gov.in/patna/" target="_blank">IMD Patna</a> |
            <a href="https://mausam.imd.gov.in/" target="_blank">IMD India</a> |
            <a href="https://www.iitp.ac.in/" target="_blank">IIT Patna</a> |
            <a href="https://www.iitp.ac.in/~ai-nlp-ml/" target="_blank">AI-NLP-ML Group</a>
        </div>
        <div class="fine">
            © 2026 Meteorological Centre, Patna | India Meteorological Department<br>
            Multi-Language Content Translation Tool developed by IIT Patna for IMD Bihar
        </div>
    </div>
    """, unsafe_allow_html=True)
