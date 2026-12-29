import streamlit as st
import base64
from pathlib import Path
from auth import require_login

st.set_page_config(
    page_title="About | IMD Multi Language Translator",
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
            Any language &nbsp;<span class="tag">⇄</span>&nbsp; Any language
        </div>
        <div class="logo-box">
            <img src="data:image/png;base64,{IIT_LOGO_B64}" class="logo-iit" alt="IIT Patna">
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="section-eyebrow">About this Tool</div>', unsafe_allow_html=True)

# Back to translator
if st.button("← Back to Translator", use_container_width=False):
    st.switch_page("app.py")   # or just use the link below

st.markdown("""
<div class="about-card">

**India Meteorological Department – Meteorological Centre, Patna**

The Patna Meteorological Observatory was one of the earliest observatories established by the British Corps of Engineers in **1867**. After the formal creation of the India Meteorological Department in **1875**, responsibility for all meteorological work (including Patna) was transferred to IMD.  

Meteorological Centre, Patna has been functioning from its present location at Civil Aerodrome, Patna since **1949**. Other historic observatories under its network include Gaya (1869), Purnia (1874) and Bhagalpur (1950).  

In September 2020 the World Meteorological Organization (WMO) conferred the status of **Centennial Observing Station** on the Patna Observatory in recognition of more than 100 years of continuous meteorological records.

**Vision of IMD**  
To provide efficient weather and climate services for the safety of life and property and to contribute towards national development.

**Mission (selected points)**  
- Issue timely weather forecasts and meteorological information for agriculture, irrigation, aviation, power, disaster management and other weather-sensitive sectors.  
- Warn against severe weather phenomena (thunderstorms, heavy rainfall, heat/cold waves, etc.).  
- Provide quantitative precipitation forecasts for flood management to the Central Water Commission and state agencies.

Meteorological Centre Patna and its sub-offices (Gaya, Purnia, Bhagalpur, Valmikinagar) deliver public weather services for the entire state of Bihar and also support neighbouring states for flood-related requirements.

---

**Development Partner – Indian Institute of Technology Patna**

This Multi-Language Translator was developed by the **AI–NLP–ML Research Group**, Department of Computer Science & Engineering, **IIT Patna**, for the India Meteorological Department (Bihar).  

IIT Patna (established 2008) is a premier institute of national importance. Its AI-NLP-ML group is well-known for research in neural machine translation and Indian languages, and has previously collaborated with industry and government on large-scale language technology projects.

The present tool enables seamless translation of official meteorological content among Hindi, Maithili, Urdu and other languages of the region, supporting IMD’s mandate of last-mile delivery of weather information in the languages people actually use.

</div>
""", unsafe_allow_html=True)

# ====================== FOOTER ======================
st.markdown("""
<div class="footer">
    <div class="footer-title">India Meteorological Department</div>
    <div>
        <a href="/">Translator</a> |
        <a href="https://mausam.imd.gov.in/patna/" target="_blank">IMD Patna</a> |
        <a href="https://mausam.imd.gov.in/" target="_blank">IMD India</a> |
        <a href="https://www.iitp.ac.in/" target="_blank">IIT Patna</a> |
        <a href="https://www.iitp.ac.in/~ai-nlp-ml/" target="_blank">AI-NLP-ML Group</a> |
        <a href="/Feedback" target="_self">Feedback</a> |
        <a href="/?logout=1" target="_self">Logout</a>
    </div>
    <div class="fine">
        © 2026 Meteorological Centre, Patna | India Meteorological Department<br>
        Multi-Language Content Translation Tool developed by IIT Patna for IMD Bihar
    </div>
</div>
""", unsafe_allow_html=True)