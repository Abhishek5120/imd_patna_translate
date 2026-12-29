import streamlit as st
import streamlit.components.v1 as components
import os
import io
import re
import sys
import json
import base64
import html
import torch
from pathlib import Path
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from IndicTransToolkit.processor import IndicProcessor
from huggingface_hub import snapshot_download
from docx import Document
from datetime import datetime
from auth import require_login, current_user, current_person_name
from feedback_store import append_row

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

# ====================== PAGE CONFIG ======================
st.set_page_config(
    page_title="IMD | Multi Language Translator",
    page_icon="🌧️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ====================== LOGIN GATE ======================
require_login()   # shows the login page and stops here until the user signs in

# ====================== MODEL CONFIG ======================
MODEL_ID = "coild-aikosh/coild-mul-mt"
MODEL_REVISION = "392f656cecfc4996ea45d79bf06dca7b4f45be82"

ENGLISH_MODEL_REPO = "helloboyn/imd-tri"
ENGLISH_MODEL_REVISION = None

from dotenv import load_dotenv

load_dotenv()

HF_TOKEN = os.environ.get("HF_TOKEN")

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE = torch.bfloat16 if DEVICE == "cuda" else torch.float32

# ====================== LOAD LOGOS ======================
def get_base64_image(image_path: str) -> str:
    path = Path(image_path)
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()

IMD_LOGO_B64 = get_base64_image("logo/imd_logo.png")
IIT_LOGO_B64 = get_base64_image("logo/iitplogo.png")

# ====================== LOAD HINDI-SOURCE MODEL FROM HUGGING FACE ======================
@st.cache_resource
def load_translator():
    with st.spinner(f"Loading IMD model from Hugging Face ({DEVICE.upper()})..."):
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_ID, trust_remote_code=True, token=HF_TOKEN, revision=MODEL_REVISION
        )
        model = AutoModelForSeq2SeqLM.from_pretrained(
            MODEL_ID, trust_remote_code=True, dtype=DTYPE, token=HF_TOKEN, revision=MODEL_REVISION
        ).to(DEVICE).eval()
        ip = IndicProcessor(inference=True)
    return tokenizer, model, ip

tokenizer, model, ip = load_translator()

# ====================== LOAD ENGLISH-SOURCE MODEL (lazy) — helloboyn/imd-tri ======================
@st.cache_resource
def load_english_translator():
    """Downloaded and loaded only the first time English source is translated."""
    with st.spinner("Loading IMD English model (imd-tri) from Hugging Face..."):
        kwargs = {"token": HF_TOKEN}
        if ENGLISH_MODEL_REVISION:
            kwargs["revision"] = ENGLISH_MODEL_REVISION

        try:
            path = snapshot_download(ENGLISH_MODEL_REPO, **kwargs)
        except Exception as e:
            raise RuntimeError(
                f"Could not download '{ENGLISH_MODEL_REPO}'. If the repo is private, "
                f"check that HF_TOKEN in your .env has read access. Details: {e}"
            )

        if os.path.exists(os.path.join(path, "imd_translate.py")):
            if path not in sys.path:
                sys.path.insert(0, path)
            from imd_translate import IMDTranslator
            return IMDTranslator(path)

        tok = AutoTokenizer.from_pretrained(path, trust_remote_code=True)
        mdl = AutoModelForSeq2SeqLM.from_pretrained(
            path, trust_remote_code=True, dtype=DTYPE
        ).to(DEVICE).eval()
        proc = IndicProcessor(inference=True)

        class _FallbackTranslator:
            def translate(self, texts, tgt_tag, src_tag="eng_Latn", beams=5):
                batch = proc.preprocess_batch(texts, src_lang=src_tag, tgt_lang=tgt_tag)
                enc = tok(
                    batch, truncation=True, max_length=256,
                    padding=True, return_tensors="pt",
                ).to(DEVICE)
                with torch.inference_mode():
                    out = mdl.generate(
                        **enc,
                        num_beams=beams,
                        use_cache=True,
                        max_new_tokens=max(256, min(int(enc["input_ids"].shape[1] * 2.2), 1024)),
                    )
                dec = tok.batch_decode(out, skip_special_tokens=True)
                dec = proc.postprocess_batch(dec, lang=tgt_tag)
                return [{"translation": d, "verified": True, "problems": {}} for d in dec]

        return _FallbackTranslator()

# ====================== LANGUAGE TAGS ======================
ALL_LANG_TAGS = {
    "Hindi": "hin_Deva",
    "English": "eng_Latn",
    "Maithili": "mai_Deva",
    "Urdu": "urd_Arab",
}

LANG_A_OPTIONS = ["Hindi", "English"]

LANG_B_OPTIONS_MAP = {
    "Hindi":   ["Maithili", "Urdu"],
    "English": ["Hindi", "Maithili", "Urdu"],
}

SUPPORTED_LANGS = {"Hindi", "English", "Maithili", "Urdu"}

# ====================== WORD LIMITS ======================
MAX_WORDS = 10000
DOC_MAX_WORDS = 20000

MAX_SEGMENT_WORDS = 80
BATCH_SIZE = 16 if DEVICE == "cuda" else 4
BEAM_SIZE = 5

_SENT_SPLIT = re.compile(r'(?<=[.!?।॥])\s+')


def split_long_line(line: str):
    """Split a long line at sentence ends (. ? ! ।) into chunks of <= MAX_SEGMENT_WORDS words."""
    if len(line.split()) <= MAX_SEGMENT_WORDS:
        return [line]
    chunks, cur = [], []
    for sent in _SENT_SPLIT.split(line):
        words = sent.split()
        while len(words) > MAX_SEGMENT_WORDS:
            if cur:
                chunks.append(" ".join(cur))
                cur = []
            chunks.append(" ".join(words[:MAX_SEGMENT_WORDS]))
            words = words[MAX_SEGMENT_WORDS:]
        if cur and len(cur) + len(words) > MAX_SEGMENT_WORDS:
            chunks.append(" ".join(cur))
            cur = []
        cur.extend(words)
    if cur:
        chunks.append(" ".join(cur))
    return chunks

# ====================== TRANSLATE: HINDI SOURCE (batched) ======================
def translate_batch_hindi(texts, src_tag, tgt_tag, beam_size=BEAM_SIZE):
    batch = ip.preprocess_batch(texts, src_lang=src_tag, tgt_lang=tgt_tag)
    enc = tokenizer(
        batch,
        truncation=True,
        max_length=256,
        padding=True,
        return_tensors="pt",
    ).to(DEVICE)
    max_new = max(256, min(int(enc["input_ids"].shape[1] * 2.2), 1024))
    with torch.inference_mode():
        generated = model.generate(
            **enc,
            num_beams=beam_size,
            max_new_tokens=max_new,
            use_cache=True,
        )
    decoded = tokenizer.batch_decode(generated, skip_special_tokens=True)
    return ip.postprocess_batch(decoded, lang=tgt_tag)

# ====================== TRANSLATE: ENGLISH SOURCE (imd-tri, batched) ======================
def translate_batch_english(texts, tgt_tag, notes):
    translator = load_english_translator()
    results = translator.translate(texts, tgt_tag)
    out = []
    for r in results:
        if not r.get("verified", True):
            notes.append(r.get("problems", {}))
        out.append(r.get("translation", ""))
    if len(out) < len(texts):
        out.extend([""] * (len(texts) - len(out)))
    return out

# ====================== MAIN TRANSLATE (routing + chunking + batching) ======================
def translate_text(
    text: str,
    src_lang: str,
    src_tag: str,
    tgt_tag: str,
    beam_size: int = BEAM_SIZE,
    progress=None,
) -> str:
    if not text or not text.strip():
        return ""

    notes = []
    structure, segments = [], []
    for para in text.strip().split("\n\n"):
        para_lines = []
        for line in para.strip().split("\n"):
            if not line.strip():
                para_lines.append([])
                continue
            idxs = []
            for chunk in split_long_line(line.strip()):
                idxs.append(len(segments))
                segments.append(chunk)
            para_lines.append(idxs)
        structure.append(para_lines)

    total = len(segments)
    results = [""] * total
    for start in range(0, total, BATCH_SIZE):
        chunk = segments[start:start + BATCH_SIZE]
        if src_lang == "English":
            translated = translate_batch_english(chunk, tgt_tag, notes)
        else:
            translated = translate_batch_hindi(chunk, src_tag, tgt_tag, beam_size)
        results[start:start + len(chunk)] = translated[:len(chunk)]

        if progress is not None and total:
            done = start + len(chunk)
            progress.progress(done / total, text=f"Translating… {done}/{total} segments")

    paragraphs = []
    for para_lines in structure:
        paragraphs.append(
            "\n".join(" ".join(results[i] for i in idxs) for idxs in para_lines)
        )

    st.session_state.translation_notes = notes
    return "\n\n".join(paragraphs)

# ====================== WORD / CHARACTER COUNT ======================
def count_stats(text: str):
    if not text or not text.strip():
        return 0, 0
    words = len(text.strip().split())
    chars = len(text)
    return words, chars

# ====================== LANGUAGE DETECTION (Hindi vs English) ======================
def detect_language(text: str):
    if not text or not text.strip():
        return None
    devanagari = sum(1 for ch in text if "\u0900" <= ch <= "\u097F")
    latin = sum(1 for ch in text if ("a" <= ch <= "z") or ("A" <= ch <= "Z"))
    if devanagari == 0 and latin == 0:
        return None
    return "Hindi" if devanagari >= latin else "English"

def set_src_mode(mode: str):
    st.session_state.src_mode = mode

def clear_uploaded_doc():
    st.session_state.uploaded_doc_name = None
    st.session_state.uploaded_doc_text = ""
    st.session_state.uploaded_doc_key = None
    st.session_state.uploader_reset_id = st.session_state.get("uploader_reset_id", 0) + 1

def clear_input_area():
    st.session_state.text_a = ""
    clear_uploaded_doc()

def clear_output_area():
    st.session_state.text_b = ""
    st.session_state.last_translation = None
    st.session_state.translation_notes = []
    st.session_state.tb_edit_mode = False
    st.session_state.tb_preview_open = False
    st.session_state.popup_edit_mode = False
    st.session_state.popup_draft_text = ""
    st.session_state.popup_before_edit = ""
    st.session_state.popup_message = None
    st.session_state.tb_message = None
    st.session_state.translate_success = False

def open_output_preview():
    st.session_state.tb_preview_open = True
    st.session_state.popup_edit_mode = False
    st.session_state.popup_draft_text = st.session_state.get("text_b", "")
    st.session_state.popup_before_edit = st.session_state.get("text_b", "")
    st.session_state.popup_message = None

def close_output_preview():
    st.session_state.tb_preview_open = False
    st.session_state.popup_edit_mode = False
    st.session_state.popup_message = None

# ====================== DOCUMENT UPLOAD / DOWNLOAD HELPERS ======================
def _join_wrapped_lines(page_text: str) -> str:
    paras = re.split(r"\n\s*\n", page_text)
    out = []
    for p in paras:
        joined = " ".join(l.strip() for l in p.splitlines() if l.strip())
        if joined:
            out.append(joined)
    return "\n\n".join(out)

def extract_text_from_upload(uploaded_file) -> str:
    name = uploaded_file.name.lower()
    try:
        uploaded_file.seek(0)
        if name.endswith(".docx"):
            doc = Document(uploaded_file)
            paragraphs = [p.text for p in doc.paragraphs]
            return "\n\n".join(paragraphs).strip()
        elif name.endswith(".pdf"):
            pdf_bytes = uploaded_file.read()
            if fitz is not None:
                paras = []
                with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf_doc:
                    for page in pdf_doc:
                        for b in page.get_text("blocks"):
                            if b[6] != 0:
                                continue
                            block = " ".join(
                                l.strip() for l in b[4].splitlines() if l.strip()
                            )
                            if block:
                                paras.append(block)
                return "\n\n".join(paras).strip()
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(pdf_bytes))
            pages = [_join_wrapped_lines(page.extract_text() or "") for page in reader.pages]
            return "\n\n".join(p for p in pages if p).strip()
        elif name.endswith(".txt"):
            raw = uploaded_file.read()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="ignore")
            return raw.strip()
        else:
            return ""
    except Exception:
        return ""

def build_translated_docx(text: str, title: str) -> bytes:
    doc = Document()
    doc.add_heading(title, level=1)
    for para in text.split("\n\n"):
        doc.add_paragraph(para.strip())
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

def render_preview_paragraphs(text: str, lang: str) -> str:
    is_urdu = lang == "Urdu"
    dir_attr = 'dir="rtl"' if is_urdu else 'dir="ltr"'
    font_css = (
        "font-family: 'Noto Nastaliq Urdu', serif; font-size: 19px; line-height: 2.1;"
        if is_urdu else
        "font-family: 'Noto Sans Devanagari', 'IBM Plex Sans', sans-serif; font-size: 16px; line-height: 1.75;"
    )
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paras:
        paras = [text.strip()]
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paras)
    return f'<div class="preview-body" {dir_attr} style="{font_css}">{body}</div>'

def persist_correction(corrected: str, before_edit: str, entry_source: str, message_key: str):
    info = st.session_state.get("last_translation")
    cleaned = (corrected or "").strip()
    if not info:
        st.session_state[message_key] = ("error", "No model translation found to correct. Translate the text first.")
        return False
    if not cleaned:
        st.session_state[message_key] = ("warning", "The corrected translation is empty.")
        return False
    if cleaned == (before_edit or "").strip():
        st.session_state[message_key] = ("warning", "No changes made. Edit the translation, or press Cancel.")
        return False

    row = {
        "submitted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "login_user": current_user() or "",
        "name": current_person_name(),
        "type": "Translation correction",
        "language_pair": f"{info['src_lang']} → {info['tgt_lang']}",
        "message": f"Corrected in the {entry_source}",
        "source_text": info["source_text"],
        "received_translation": info["model_output"],
        "corrected_translation": cleaned,
        "entry_source": entry_source,
        "source_language": info["src_lang"],
        "target_language": info["tgt_lang"],
        "input_type": info["input_type"],
        "model": info["model"],
        "translated_at": info["translated_at"],
        "unverified_lines": info["unverified_lines"],
    }
    try:
        append_row(row)
    except Exception as exc:
        print(f"[correction] could not write CSV: {exc}")
        st.session_state[message_key] = ("error", "Could not save the correction. Please try again.")
        return False

    st.session_state.temp_text_b = cleaned
    st.session_state.tb_edit_mode = False
    st.session_state[message_key] = ("success", "Thank you! Your corrected translation has been saved.")
    st.session_state.tb_message = ("success", "Thank you! Your corrected translation has been saved.")
    return True

# ====================== TRANSLATION POPUP MODAL ======================
@st.dialog("Formatted Translation Preview", width="large")
def show_translation_popup(translated_text: str, src_lang: str, tgt_lang: str, can_contribute: bool):
    is_editing = st.session_state.get("popup_edit_mode", False)
    active_text = st.session_state.get("popup_draft_text", translated_text) if is_editing else translated_text
    words_p, chars_p = count_stats(active_text)
    para_count = len([p for p in active_text.split("\n\n") if p.strip()])
    line_count = len([l for l in active_text.splitlines() if l.strip()])

    meta_col, cancel_col = st.columns([4.5, 1], vertical_alignment="center")
    with meta_col:
        st.markdown(
            f"""
            <div class="preview-meta">
                <span class="preview-badge">{html.escape(src_lang)} → {html.escape(tgt_lang)}</span>
                <span>{words_p} words · {chars_p} chars · {para_count} para(s) · {line_count} line(s)</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with cancel_col:
        if is_editing:
            if st.button("Cancel", key="popup_btn_cancel_inline", use_container_width=True):
                st.session_state.popup_edit_mode = False
                st.session_state.popup_draft_text = st.session_state.get("popup_before_edit", translated_text)
                st.session_state.popup_message = None
                st.rerun()

    if is_editing:
        edited_popup = st.text_area(
            "Edit Translated Text",
            value=st.session_state.get("popup_draft_text", translated_text),
            height=300,
            key="popup_text_area",
            label_visibility="collapsed",
        )
        st.session_state.popup_draft_text = edited_popup
    else:
        st.markdown(
            f"""
            <div class="preview-card">
                {render_preview_paragraphs(translated_text, tgt_lang)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    # In-place swap inside the modal footer: Contribution <-> Save in slot 1
    c_action, c_close = st.columns([1, 0.45], gap="small")
    with c_action:
        if is_editing:
            if st.button("💾 Save", key="popup_btn_save_swap", use_container_width=True):
                saved = persist_correction(
                    st.session_state.get("popup_draft_text", translated_text),
                    st.session_state.get("popup_before_edit", translated_text),
                    entry_source="preview_popup",
                    message_key="popup_message",
                )
                if saved:
                    st.session_state.popup_edit_mode = False
                    st.session_state.popup_draft_text = st.session_state.get("popup_draft_text", translated_text).strip()
                    st.rerun()
        else:
            if st.button(
                "📝 Contribution",
                key="popup_btn_contribution",
                disabled=not can_contribute,
                use_container_width=True,
                help="Edit this translation directly inside the popup",
            ):
                st.session_state.popup_before_edit = translated_text
                st.session_state.popup_draft_text = translated_text
                st.session_state.popup_edit_mode = True
                st.session_state.popup_message = None
                st.rerun()
    with c_close:
        if st.button("✖ Close", key="popup_btn_close", use_container_width=True):
            close_output_preview()
            st.rerun()

    popup_msg = st.session_state.get("popup_message")
    if popup_msg:
        kind, msg_text = popup_msg
        {"success": st.success, "warning": st.warning, "error": st.error}[kind](msg_text)

# ====================== COPY TO CLIPBOARD BUTTON ======================
def copy_button(text_to_copy: str, widget_key: str, uniform: bool = False):
    safe_text = json.dumps(text_to_copy or "")
    if uniform:
        wrap_style = "display:flex; justify-content:center; align-items:center; height:100vh;"
        size_style = ("width:100%; height:34px; padding:0 10px; box-sizing:border-box; "
                      "border:1px solid rgba(0,102,102,0.18); line-height:1; "
                      "display:flex; align-items:center; justify-content:center;")
        font_link = ('<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@600'
                     '&display=swap" rel="stylesheet">')
    else:
        wrap_style = "display:flex; justify-content:flex-end; align-items:center; height:34px; gap:6px;"
        size_style = "height:34px; border:none; padding:0 14px; display:flex; align-items:center;"
        font_link = ('<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@600'
                     '&display=swap" rel="stylesheet">')
    components.html(
        f"""
        {font_link}
        <style>
            html, body {{
                margin: 0;
                padding: 0;
                overflow: hidden;
                background: transparent;
            }}
        </style>
        <div style="{wrap_style}">
            <button id="copy-btn-{widget_key}" style="
                {size_style}
                background:#006666;
                color:#fff;
                border-radius:9px;
                font-size:12.5px;
                font-weight:600;
                cursor:pointer;
                font-family:'IBM Plex Sans', sans-serif;
                transition: background 0.18s ease;
                white-space: nowrap;
            ">📋 Copy</button>
        </div>
        <script>
            (function() {{
                const btn = document.getElementById("copy-btn-{widget_key}");
                if (!btn) return;
                const originalLabel = btn.innerHTML;

                function fallbackCopy(text) {{
                    let successful = false;
                    try {{
                        const textArea = document.createElement("textarea");
                        textArea.value = text;
                        textArea.style.position = "fixed";
                        textArea.style.top = "0";
                        textArea.style.left = "0";
                        textArea.style.opacity = "0";
                        document.body.appendChild(textArea);
                        textArea.focus();
                        textArea.select();
                        successful = document.execCommand("copy");
                        document.body.removeChild(textArea);
                    }} catch (err) {{
                        successful = false;
                    }}

                    if (!successful) {{
                        try {{
                            const parentDoc = window.parent.document;
                            const textArea = parentDoc.createElement("textarea");
                            textArea.value = text;
                            textArea.style.position = "fixed";
                            textArea.style.top = "0";
                            textArea.style.left = "0";
                            textArea.style.opacity = "0";
                            parentDoc.body.appendChild(textArea);
                            textArea.focus();
                            textArea.select();
                            successful = parentDoc.execCommand("copy");
                            parentDoc.body.removeChild(textArea);
                        }} catch (err) {{
                            successful = false;
                        }}
                    }}
                    return successful;
                }}

                function showStatus(msg) {{
                    btn.innerHTML = msg;
                    setTimeout(function() {{ btn.innerHTML = originalLabel; }}, 1500);
                }}

                btn.addEventListener("click", function() {{
                    let text = {safe_text};
                    if (!text || text.trim() === "") {{
                        try {{
                            const parentDoc = window.parent.document;
                            const label = "{widget_key}" === "text_a" ? "Text A" : "Text B";
                            const ta = parentDoc.querySelector('textarea[aria-label="' + label + '"]');
                            if (ta && ta.value) {{
                                text = ta.value;
                            }}
                        }} catch (e) {{}}
                    }}

                    if (!text || text.trim() === "") {{
                        showStatus("⚠️ Empty");
                        return;
                    }}

                    if (navigator.clipboard && window.isSecureContext) {{
                        navigator.clipboard.writeText(text).then(function() {{
                            showStatus("✅ Copied");
                        }}).catch(function() {{
                            if (fallbackCopy(text)) {{
                                showStatus("✅ Copied");
                            }} else {{
                                showStatus("⚠️ Failed");
                            }}
                        }});
                    }} else {{
                        if (fallbackCopy(text)) {{
                            showStatus("✅ Copied");
                        }} else {{
                            showStatus("⚠️ Failed");
                        }}
                    }}
                }});

                btn.addEventListener("mouseover", function() {{ btn.style.background = "#007A7A"; btn.style.borderColor = "#007A7A"; }});
                btn.addEventListener("mouseout", function() {{ btn.style.background = "#006666"; btn.style.borderColor = "rgba(0,102,102,0.18)"; }});
            }})();
        </script>
        """,
        height=36,
    )

# ====================== TRANSLATION ACTION ======================
def run_translation(source_text, from_lang, to_lang, target_state_key):
    if from_lang == to_lang:
        st.warning("Choose two different languages.")
        return
    if from_lang not in SUPPORTED_LANGS or to_lang not in SUPPORTED_LANGS:
        unsupported = [l for l in (from_lang, to_lang) if l not in SUPPORTED_LANGS]
        st.error(
            f"{' and '.join(unsupported)} is not supported by the currently loaded model checkpoint. "
            f"Add its tag to ALL_LANG_TAGS once your model actually supports it."
        )
        return
    if not source_text.strip():
        st.warning("Please enter some text to translate.")
        return
    has_doc_src = bool(st.session_state.get("uploaded_doc_text", "").strip())
    active_limit = DOC_MAX_WORDS if has_doc_src else MAX_WORDS
    word_count, _ = count_stats(source_text)
    if word_count > active_limit:
        st.error(f"⚠️ Text has {word_count} words. Please limit input to {active_limit} words per translation.")
        return
    try:
        progress = st.progress(0.0, text=f"Translating {from_lang} → {to_lang}…")
        translated = translate_text(
            source_text,
            src_lang=from_lang,
            src_tag=ALL_LANG_TAGS[from_lang],
            tgt_tag=ALL_LANG_TAGS[to_lang],
            progress=progress,
        )
        progress.empty()
    except Exception as e:
        st.error(f"Translation failed: {e}")
        return
    st.session_state[target_state_key] = translated
    if from_lang == "English":
        model_used = ENGLISH_MODEL_REPO + (f"@{ENGLISH_MODEL_REVISION}" if ENGLISH_MODEL_REVISION else "")
    else:
        model_used = f"{MODEL_ID}@{MODEL_REVISION}"
    st.session_state.last_translation = {
        "source_text": source_text.strip(),
        "model_output": translated,
        "src_lang": from_lang,
        "tgt_lang": to_lang,
        "translated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "input_type": (f"document: {st.session_state.get('uploaded_doc_name')}"
                       if has_doc_src else "typed text"),
        "model": model_used,
        "unverified_lines": len(st.session_state.get("translation_notes", [])),
    }
    st.session_state.tb_edit_mode = False
    st.session_state.tb_preview_open = False
    st.session_state.popup_edit_mode = False
    st.session_state.popup_message = None
    st.session_state.tb_message = None
    st.session_state.translate_success = True
    st.rerun()

# ====================== OUTPUT FEEDBACK / CORRECTION ======================
def start_output_edit():
    st.session_state.tb_before_edit = st.session_state.get("text_b", "")
    st.session_state.tb_edit_mode = True
    st.session_state.tb_message = None

def cancel_output_edit():
    st.session_state.text_b = st.session_state.get("tb_before_edit", st.session_state.get("text_b", ""))
    st.session_state.tb_edit_mode = False
    st.session_state.tb_message = None

def save_output_correction():
    corrected = st.session_state.get("text_b") or ""
    before_edit = st.session_state.get("tb_before_edit", corrected)
    persist_correction(
        corrected,
        before_edit,
        entry_source="translator_panel",
        message_key="tb_message",
    )

# ====================== SESSION STATE ======================
if "text_a" not in st.session_state:
    st.session_state.text_a = ""
if "text_b" not in st.session_state:
    st.session_state.text_b = ""
if "lang_a_select" not in st.session_state:
    st.session_state.lang_a_select = "Hindi"
if "lang_b_select" not in st.session_state:
    st.session_state.lang_b_select = "Maithili"
if "src_mode" not in st.session_state:
    st.session_state.src_mode = "Detect"
if "uploaded_doc_name" not in st.session_state:
    st.session_state.uploaded_doc_name = None
if "uploaded_doc_text" not in st.session_state:
    st.session_state.uploaded_doc_text = ""
if "uploaded_doc_key" not in st.session_state:
    st.session_state.uploaded_doc_key = None
if "uploader_reset_id" not in st.session_state:
    st.session_state.uploader_reset_id = 0
if "translation_notes" not in st.session_state:
    st.session_state.translation_notes = []
if "tb_edit_mode" not in st.session_state:
    st.session_state.tb_edit_mode = False
if "tb_preview_open" not in st.session_state:
    st.session_state.tb_preview_open = False
if "popup_edit_mode" not in st.session_state:
    st.session_state.popup_edit_mode = False
if "popup_draft_text" not in st.session_state:
    st.session_state.popup_draft_text = ""
if "popup_before_edit" not in st.session_state:
    st.session_state.popup_before_edit = ""
if "popup_message" not in st.session_state:
    st.session_state.popup_message = None
if "last_translation" not in st.session_state:
    st.session_state.last_translation = None
if "tb_message" not in st.session_state:
    st.session_state.tb_message = None
if "translate_success" not in st.session_state:
    st.session_state.translate_success = False

for temp_key, real_key in [
    ("temp_text_a", "text_a"),
    ("temp_text_b", "text_b"),
    ("temp_lang_a", "lang_a_select"),
    ("temp_lang_b", "lang_b_select"),
]:
    if temp_key in st.session_state:
        st.session_state[real_key] = st.session_state.pop(temp_key)

# ====================== CSS ======================
st.markdown("""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Noto+Serif+Devanagari:wght@600;700&family=Noto+Sans+Devanagari:wght@400;500;600&family=Noto+Nastaliq+Urdu:wght@500;700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">

<style>
:root{
    --ink:#0D3B4C;
    --ink-soft:#4A6B6A;
    --sky:#F0F7F6;
    --monsoon:#1A9B8E;
    --vermillion:#E07A5F;
    --turmeric:#E9C46A;
    --paper:#FFFFFF;
    --line:#D0E4E2;
}

#MainMenu{visibility:hidden;}
footer{visibility:hidden;}
header{visibility:hidden;}

.stMainBlockContainer,
.block-container,
div[data-testid="stMainBlockContainer"] {
    padding-top: 1.2rem !important;
    padding-bottom: 1rem !important;
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
}

html, body, [class*="css"]{
    font-family:'IBM Plex Sans', sans-serif;
}

.stApp{
    background:
        radial-gradient(ellipse 900px 500px at 15% -10%, rgba(26,155,142,0.08), transparent),
        var(--sky);
}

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
}
.navbar-left{
    display:flex;
    align-items:center;
    gap:16px;
}
.navbar-left h1{
    margin:0;
    font-family:'Fraunces', serif;
    font-weight:600;
    font-size: 26px;
}
.navbar-left p{
    margin: 4px 0 0 0;
    font-size: 13.5px;
    color:#A8D5D0;
}
.navbar-right{
    text-align:right;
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
}

.section-eyebrow{
    font-family:'IBM Plex Mono', monospace;
    font-size: 12px;
    color: var(--ink-soft);
    letter-spacing: 1.5px;
    text-transform: uppercase;
    margin: 0 4px 14px 4px;
}

div[data-testid="stVerticalBlockBorderWrapper"]{
    box-shadow: 0 8px 24px rgba(13,59,76,0.07);
    border-radius: 12px !important;
}

.stTextArea textarea{
    border-radius: 12px !important;
    border: 1.5px solid var(--line) !important;
    font-size: 15.5px !important;
    background: #FCFDFE !important;
}
.stTextArea textarea:focus{
    border-color: #008080 !important;
    box-shadow: 0 0 0 3px rgba(0,128,128,0.25) !important;
}

div[data-testid="stButton"] > button,
div[data-testid="stButton"] button {
    background-color: #006666 !important;
    background: #006666 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 12px !important;
    font-weight: 600 !important;
}

div[data-testid="stButton"] > button:hover,
div[data-testid="stButton"] button:hover {
    background-color: #008080 !important;
    background: #008080 !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 12px rgba(0,102,102,0.22) !important;
}

.st-emotion-cache-zh2fnc {
    width: auto !important;
}

div[data-testid="stSelectbox"] div[data-baseweb="select"] {
    border: 1.8px solid #008080 !important;
    border-radius: 10px !important;
    background-color: #ffffff !important;
}

div[data-testid="stSelectbox"] div[data-baseweb="select"]:hover {
    border-color: #006666 !important;
}

div[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    color: #006666 !important;
    font-weight: 500 !important;
}

div[data-testid="stSelectbox"] div[data-baseweb="select"]:focus-within {
    border-color: #006666 !important;
    box-shadow: 0 0 0 3px rgba(0,102,102,0.25) !important;
}

.logo-box {
    background: rgba(255,255,255,0.95);
    border-radius: 12px;
    padding: 5px 7px;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 4px 12px rgba(0,0,0,0.2);
}
.logo-imd {
    height: 68px;
    width: auto;
    object-fit: contain;
}
.logo-iit {
    height: 58px;
    width: auto;
    object-fit: contain;
}
.navbar-left {
    gap: 18px !important;
}
.navbar-right {
    display: flex !important;
    align-items: center !important;
    gap: 18px !important;
    text-align: right !important;
}

div[data-testid="stSelectbox"] {
    width: 50% !important;
    max-width: 50% !important;
    margin-left: auto !important;
    margin-right: auto !important;
}
.st-emotion-cache-vbnxax{
border: 1.8px solid #008080 !important;
}
div[data-testid="stSelectbox"] > div {
    width: 100% !important;
}
div[data-testid="stSelectbox"] div[data-baseweb="select"] {
    width: 100% !important;
}

div[data-testid="stSelectbox"] > label {
    display: none !important;
}

/* ---------- Google-Translate-style language tabs ---------- */
div.st-key-lang_tabs{
    border-bottom: 1px solid #dadce0;
    margin-bottom: 4px;
}
div.st-key-lang_tabs div[data-testid="stButton"] button{
    background: transparent !important;
    background-color: transparent !important;
    color: #5f6368 !important;
    border: none !important;
    border-bottom: 3px solid transparent !important;
    border-radius: 0 !important;
    box-shadow: none !important;
    transform: none !important;
    font-size: 14.5px !important;
    font-weight: 500 !important;
    padding: 10px 6px !important;
    min-height: 0 !important;
    white-space: nowrap !important;
}
div.st-key-lang_tabs div[data-testid="stButton"] button p{
    color: inherit !important;
}
div.st-key-lang_tabs div[data-testid="stButton"] button:hover{
    background: #f1f3f4 !important;
    background-color: #f1f3f4 !important;
    color: #202124 !important;
    box-shadow: none !important;
    transform: none !important;
}

.stat-line{
    font-family:'IBM Plex Mono', monospace;
    font-size: 12.5px;
    color: var(--ink-soft);
    padding: 0 6px;
    height: 34px;
    display: flex;
    align-items: center;
    white-space: nowrap;
}
.stat-over{
    color: #C0392B !important;
    font-weight: 600;
}

.doc-chip-inline{
    font-family:'IBM Plex Mono', monospace;
    font-size: 12.5px;
    color: var(--monsoon);
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 100%;
    height: 34px;
    display: flex;
    align-items: center;
    justify-content: flex-end;
}

div[data-testid="stFileUploader"] section[data-testid="stFileUploaderDropzone"]{
    padding: 0 !important;
    min-height: 0 !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    justify-content: flex-start !important;
}
div[data-testid="stFileUploaderDropzoneInstructions"]{
    display: none !important;
}
div[data-testid="stFileUploader"] button{
    background: #006666 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 9px !important;
    padding: 0 14px !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    height: 34px !important;
    min-height: 34px !important;
    white-space: nowrap !important;
    transition: background 0.18s ease !important;
}
div[data-testid="stFileUploader"] button:hover{
    background: #007A7A !important;
}
div[data-testid="stFileUploader"] button svg{
    fill: #FFFFFF !important;
}

div.st-key-btn_clear_doc{
    display: flex !important;
    align-items: center !important;
    height: 34px !important;
}
div.st-key-btn_clear_doc button{
    background: #FFFFFF !important;
    color: #C0392B !important;
    border: 1.5px solid #E6B0AA !important;
    border-radius: 6px !important;
    padding: 0 7px !important;
    min-height: 24px !important;
    height: 24px !important;
    font-size: 11.5px !important;
    line-height: 1 !important;
    box-shadow: none !important;
    transform: none !important;
}
div.st-key-btn_clear_doc button:hover{
    background: #FDEDEC !important;
    color: #922B21 !important;
    border-color: #C0392B !important;
    box-shadow: none !important;
    transform: none !important;
}

div[data-testid="stDownloadButton"] button{
    background: #006666 !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 9px !important;
    padding: 6px 14px !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    height: 34px !important;
    min-height: 34px !important;
    white-space: nowrap !important;
    transition: background 0.18s ease !important;
}
div[data-testid="stDownloadButton"] button:hover{
    background: #007A7A !important;
}

.format-info{
    display: flex;
    align-items: center;
    height: 34px;
}
.format-info span{
    cursor: help;
    font-size: 11.5px;
    font-family:'IBM Plex Mono', monospace;
    color: var(--ink-soft);
    border-bottom: 1px dotted var(--ink-soft);
    white-space: nowrap;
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
}
.footer .fine{
    margin-top: 10px;
    font-size: 12px;
    color:#7BA8A3;
}

/* ---------- MOBILE FIXES ---------- */
.logo-box{ flex-shrink: 0 !important; }
.logo-imd, .logo-iit{ max-width: none !important; }

div.st-key-lang_tabs div[data-testid="stHorizontalBlock"]{
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 0.25rem !important;
}
div.st-key-lang_tabs div[data-testid="stColumn"],
div.st-key-lang_tabs div[data-testid="column"]{
    min-width: 0 !important;
    width: auto !important;
    flex: 0 1 auto !important;
}
div.st-key-lang_tabs div[data-testid="stButton"] button{
    padding: 10px 8px !important;
    font-size: 14px !important;
}

@media (max-width: 768px){
    .stMainBlockContainer,
    .block-container,
    div[data-testid="stMainBlockContainer"]{
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
    }
    .navbar{
        flex-direction: column !important;
        align-items: center !important;
        text-align: center !important;
        gap: 14px !important;
        padding: 18px 16px !important;
    }
    .navbar-left{
        flex-direction: column !important;
        gap: 10px !important;
    }
    .navbar-left h1{ font-size: 19px !important; line-height: 1.25 !important; }
    .navbar-left p{ font-size: 12.5px !important; }
    .navbar-right{
        flex-direction: column !important;
        gap: 10px !important;
        text-align: center !important;
        font-size: 10.5px !important;
    }
    .logo-imd{ height: 52px !important; }
    .logo-iit{ height: 46px !important; }
    div[data-testid="stSelectbox"]{
        width: 80% !important;
        max-width: 80% !important;
    }
}

/* ---------- Output box: read-only by default, editable after "Contribution" ---------- */
textarea[aria-label="Text B"]:disabled{
    color: #1a2e2d !important;
    -webkit-text-fill-color: #1a2e2d !important;
    opacity: 1 !important;
    cursor: default !important;
}
div[data-baseweb="textarea"]:has(textarea[aria-label="Text B"]:disabled),
div[data-baseweb="base-input"]:has(textarea[aria-label="Text B"]:disabled){
    background: #FCFDFE !important;
    opacity: 1 !important;
    cursor: default !important;
}
textarea[aria-label="Text B"]:not(:disabled){
    border-color: #E9C46A !important;
    box-shadow: 0 0 0 3px rgba(233,196,106,0.35) !important;
    background: #FFFDF5 !important;
}

/* ---------- Modern Output Toolbar & In-Place Action Swap ---------- */
.edit-pill{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 30px;
    padding: 0 11px;
    border-radius: 999px;
    background: #FFF8E6;
    border: 1px solid #E9C46A;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 11.5px;
    font-weight: 600;
    color: #8A6D1E;
    white-space: nowrap;
    margin-bottom: 6px;
}

div.st-key-btn_download_translated_docx button,
div.st-key-btn_tb_preview button,
div.st-key-btn_tb_feedback button,
div.st-key-btn_tb_save button,
div.st-key-btn_tb_cancel_inline button,
div.st-key-popup_btn_cancel_inline button,
div.st-key-popup_btn_save_swap button,
div.st-key-popup_btn_contribution button,
div.st-key-popup_btn_close button{
    width: 100% !important;
    height: 34px !important;
    min-height: 34px !important;
    padding: 0 10px !important;
    box-sizing: border-box !important;
    border-radius: 9px !important;
    border: 1px solid rgba(0, 102, 102, 0.18) !important;
    background: #006666 !important;
    color: #FFFFFF !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    line-height: 1 !important;
    white-space: nowrap !important;
    box-shadow: 0 1px 2px rgba(13, 59, 76, 0.08) !important;
    transform: none !important;
    transition: background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease, opacity 0.18s ease !important;
}
div.st-key-btn_download_translated_docx button p,
div.st-key-btn_tb_preview button p,
div.st-key-btn_tb_feedback button p,
div.st-key-btn_tb_save button p,
div.st-key-btn_tb_cancel_inline button p,
div.st-key-popup_btn_cancel_inline button p,
div.st-key-popup_btn_save_swap button p,
div.st-key-popup_btn_contribution button p,
div.st-key-popup_btn_close button p{
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    line-height: 1 !important;
    margin: 0 !important;
    color: inherit !important;
}
div.st-key-btn_download_translated_docx button:hover,
div.st-key-btn_tb_preview button:hover,
div.st-key-btn_tb_feedback button:hover,
div.st-key-popup_btn_contribution button:hover,
div.st-key-popup_btn_close button:hover{
    background: #007A7A !important;
    border-color: #007A7A !important;
    color: #FFFFFF !important;
    box-shadow: 0 2px 6px rgba(0, 102, 102, 0.18) !important;
    transform: none !important;
}
div.st-key-btn_tb_feedback button:disabled,
div.st-key-btn_tb_preview button:disabled,
div.st-key-popup_btn_contribution button:disabled{
    opacity: 0.45 !important;
    cursor: not-allowed !important;
    background: #006666 !important;
}

/* Save takes the exact Contribution slot with a distinct emerald/teal accent */
div.st-key-btn_tb_save button,
div.st-key-popup_btn_save_swap button{
    background: #0F766E !important;
    border-color: #0F766E !important;
    color: #FFFFFF !important;
    animation: slotFadeIn 0.16s ease-out;
}
div.st-key-btn_tb_save button:hover,
div.st-key-popup_btn_save_swap button:hover{
    background: #0D9488 !important;
    border-color: #0D9488 !important;
    color: #FFFFFF !important;
    transform: none !important;
}

/* Subtle ghost Cancel beside the edit badge / modal header */
div.st-key-btn_tb_cancel_inline button,
div.st-key-popup_btn_cancel_inline button{
    height: 28px !important;
    min-height: 28px !important;
    border-radius: 999px !important;
    background: #FFFFFF !important;
    color: #4A6B6A !important;
    border: 1px solid #C8DEDC !important;
    font-size: 11.5px !important;
    box-shadow: none !important;
    margin-bottom: 6px;
}
div.st-key-btn_tb_cancel_inline button:hover,
div.st-key-popup_btn_cancel_inline button:hover{
    background: #F0F7F6 !important;
    color: #0D3B4C !important;
    border-color: #006666 !important;
    transform: none !important;
}

@keyframes slotFadeIn{
    from { opacity: 0.45; }
    to   { opacity: 1; }
}

div.st-key-btn_clear_input button,
div.st-key-btn_clear_output button{
    width: 100% !important;
    height: 34px !important;
    min-height: 34px !important;
    padding: 0 8px !important;
    box-sizing: border-box !important;
    border-radius: 9px !important;
    border: 1.5px solid #D0E4E2 !important;
    background: #FFFFFF !important;
    color: #006666 !important;
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    line-height: 1 !important;
    white-space: nowrap !important;
    box-shadow: none !important;
    transform: none !important;
    transition: background 0.18s ease, border-color 0.18s ease !important;
}
div.st-key-btn_clear_input button:hover,
div.st-key-btn_clear_output button:hover{
    background: #F0F7F6 !important;
    border-color: #006666 !important;
    color: #006666 !important;
    box-shadow: none !important;
    transform: none !important;
}
div.st-key-btn_clear_input button:disabled,
div.st-key-btn_clear_output button:disabled{
    opacity: 0.4 !important;
    cursor: not-allowed !important;
}

/* ---------- Preview Popup Styling ---------- */
.preview-card{
    border: 1.5px solid #B7D8D4;
    border-radius: 12px;
    background: #FCFDFE;
    padding: 16px 20px;
    max-height: 55vh;
    overflow-y: auto;
    margin-bottom: 14px;
}
.preview-meta{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 10px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 12px;
    color: var(--ink-soft);
    flex-wrap: wrap;
}
.preview-badge{
    background: #E8F5F3;
    color: #006666;
    padding: 3px 10px;
    border-radius: 999px;
    font-weight: 600;
}
.preview-body p{
    margin: 0 0 12px 0;
    color: #102A33;
}
.preview-body p:last-child{
    margin-bottom: 0;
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

st.markdown('<div class="section-eyebrow">Translation Panel</div>', unsafe_allow_html=True)

# ====================== LANGUAGE PICKER ROW ======================
col1, col2, col3 = st.columns([1, 0.22, 1], gap="small", vertical_alignment="center")

with col1:
    detected = detect_language(
        st.session_state.uploaded_doc_text or st.session_state.text_a
    )
    mode = st.session_state.src_mode
    src_lang = (detected or "Hindi") if mode == "Detect" else mode
    st.session_state.lang_a_select = src_lang

    detect_label = (
        f"{detected} - Detected" if (mode == "Detect" and detected) else "Detect language"
    )

    st.markdown(
        f"""<style>
        div.st-key-lang_tabs div.st-key-tab_{mode.lower()} div[data-testid="stButton"] button,
        div.st-key-lang_tabs div.st-key-tab_{mode.lower()} div[data-testid="stButton"] button:hover {{
            color: #1a73e8 !important;
            border-bottom: 3px solid #1a73e8 !important;
            background: transparent !important;
        }}
        </style>""",
        unsafe_allow_html=True,
    )

    with st.container(key="lang_tabs"):
        t1, t2, t3, _pad = st.columns([1.6, 0.8, 0.8, 1.2], gap="small")
        with t1:
            st.button(detect_label, key="tab_detect",
                      on_click=set_src_mode, args=("Detect",))
        with t2:
            st.button("Hindi", key="tab_hindi",
                      on_click=set_src_mode, args=("Hindi",))
        with t3:
            st.button("English", key="tab_english",
                      on_click=set_src_mode, args=("English",))

valid_b_options = LANG_B_OPTIONS_MAP[st.session_state.lang_a_select]

if st.session_state.lang_b_select not in valid_b_options:
    st.session_state.lang_b_select = valid_b_options[0]

with col3:
    lang_b_label = st.selectbox(
        "Language B",
        options=valid_b_options,
        key="lang_b_select",
        label_visibility="collapsed"
    )

# ====================== TWO TEXT BOXES ======================
col_a, col_b = st.columns(2, gap="medium")

with col_a:
    with st.container(border=True):
        text_a = st.text_area(
            "Text A", height=260, placeholder="Enter text here...",
            key="text_a", label_visibility="collapsed"
        )
        words_a, chars_a = count_stats(text_a)
        over_limit = words_a > MAX_WORDS
        limit_class = "stat-line stat-over" if over_limit else "stat-line"

        stat_col, upload_col, info_col, copy_col, clear_in_col = st.columns(
            [1.45, 1.05, 0.60, 0.60, 0.40], vertical_alignment="center"
        )

        with stat_col:
            st.markdown(
                f'<div class="{limit_class}">📝 {words_a} / {MAX_WORDS} words &nbsp;•&nbsp; {chars_a} characters</div>',
                unsafe_allow_html=True
            )

        with upload_col:
            uploaded_doc = st.file_uploader(
                "Upload document",
                type=["docx", "txt", "pdf"],
                key=f"doc_uploader_{st.session_state.uploader_reset_id}",
                label_visibility="collapsed",
            )
            if uploaded_doc is not None:
                st.markdown(
                    '<style>'
                    'div[data-testid="stElementContainer"]:has(div[data-testid="stFileUploader"]),'
                    'div[data-testid="stFileUploader"]{display:none !important;}'
                    '</style>',
                    unsafe_allow_html=True
                )
                chip_col, del_col = st.columns([0.80, 0.20], gap="small", vertical_alignment="center")
                with chip_col:
                    st.markdown(
                        f'<div class="doc-chip-inline" title="{uploaded_doc.name}">📄 {uploaded_doc.name}</div>',
                        unsafe_allow_html=True
                    )
                with del_col:
                    st.button(
                        "✖",
                        key="btn_clear_doc",
                        on_click=clear_uploaded_doc,
                        help="Remove uploaded file",
                    )

        with info_col:
            st.markdown(
                '<div class="format-info">'
                f'<span title="Max size: 200MB per file&#10;Accepted formats: DOCX, TXT, PDF&#10;'
                f'Max {DOC_MAX_WORDS} words per document&#10;Scanned (image) PDFs are not supported">'
                'ⓘ format info</span>'
                '</div>',
                unsafe_allow_html=True
            )

        with copy_col:
            source_to_copy = st.session_state.uploaded_doc_text if st.session_state.uploaded_doc_text else text_a
            copy_button(source_to_copy, "text_a")

        with clear_in_col:
            st.button(
                "🔄",
                key="btn_clear_input",
                on_click=clear_input_area,
                help="Clear input text and uploaded document",
                disabled=not (text_a.strip() or st.session_state.uploaded_doc_text.strip()),
                use_container_width=True,
            )

        prev_doc_name = st.session_state.uploaded_doc_name
        if uploaded_doc is not None:
            doc_key = (uploaded_doc.name, uploaded_doc.size)
            if st.session_state.uploaded_doc_key != doc_key:
                st.session_state.uploaded_doc_name = uploaded_doc.name
                st.session_state.uploaded_doc_text = extract_text_from_upload(uploaded_doc)
                st.session_state.uploaded_doc_key = doc_key
        else:
            st.session_state.uploaded_doc_name = None
            st.session_state.uploaded_doc_text = ""
            st.session_state.uploaded_doc_key = None
        if prev_doc_name != st.session_state.uploaded_doc_name:
            st.rerun()

        if uploaded_doc is not None:
            doc_words, _ = count_stats(st.session_state.uploaded_doc_text)
            if doc_words == 0:
                st.warning(
                    "⚠️ No text could be extracted from this file. It may be a scanned (image) PDF. "
                    "Please upload a DOCX/TXT file or a PDF that contains selectable text."
                )
            elif doc_words > DOC_MAX_WORDS:
                st.error(
                    f"⚠️ Document has {doc_words} words — limit is {DOC_MAX_WORDS} words. "
                    f"Please split it into smaller parts."
                )
            else:
                st.caption(
                    f"📄 Document: {doc_words} words. The document will be translated "
                    f"(text typed in the box is ignored while a file is uploaded)."
                )

        if over_limit:
            st.error(
                f"⚠️ {words_a} words entered — limit is {MAX_WORDS} words per translation. "
                f"Please shorten the text or split it into smaller parts."
            )

with col_b:
    with st.container(border=True):
        editing = st.session_state.tb_edit_mode
        text_b = st.text_area(
            "Text B", height=260,
            placeholder="Translation appears here...",
            key="text_b", label_visibility="collapsed",
            disabled=not editing,
        )
        words_b, chars_b = count_stats(text_b)
        has_output = bool(text_b.strip())
        can_give_feedback = has_output and bool(st.session_state.last_translation)

        if editing:
            edit_bar_left, edit_bar_right = st.columns([4.2, 0.8], vertical_alignment="center")
            with edit_bar_left:
                st.markdown(
                    '<div class="edit-pill">✏️ Editing translation — Save replaces Contribution</div>',
                    unsafe_allow_html=True,
                )
            with edit_bar_right:
                st.button(
                    "Cancel",
                    key="btn_tb_cancel_inline",
                    on_click=cancel_output_edit,
                    use_container_width=True,
                )

        stat_col, download_col, preview_col, copy_col, action_col, clear_out_col = st.columns(
            [1.0, 0.72, 0.72, 0.62, 0.84, 0.42], vertical_alignment="center"
        )
        with stat_col:
            st.markdown(
                f'<div class="stat-line">📝 {words_b}w &nbsp;•&nbsp; {chars_b}c</div>',
                unsafe_allow_html=True,
            )
        with download_col:
            if has_output:
                translated_docx_bytes = build_translated_docx(
                    text_b, title=f"Translated Document ({st.session_state.lang_b_select})"
                )
                st.download_button(
                    label="⬇️ Docx",
                    data=translated_docx_bytes,
                    file_name=f"translated_{st.session_state.lang_b_select.lower()}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key="btn_download_translated_docx",
                    use_container_width=True,
                )
            else:
                st.empty()
        with preview_col:
            st.button(
                "👁 Preview",
                key="btn_tb_preview",
                on_click=open_output_preview,
                disabled=not has_output,
                use_container_width=True,
                help="Open formatted translation in a popup",
            )
        with copy_col:
            copy_button(text_b, "text_b", uniform=True)
        with action_col:
            if editing:
                st.button(
                    "💾 Save",
                    key="btn_tb_save",
                    on_click=save_output_correction,
                    use_container_width=True,
                    help="Save your corrected translation",
                )
            else:
                st.button(
                    "📝 Contribution",
                    key="btn_tb_feedback",
                    on_click=start_output_edit,
                    disabled=not can_give_feedback,
                    use_container_width=True,
                    help="Correct this translation and save it for evaluation",
                )
        with clear_out_col:
            st.button(
                "🔄",
                key="btn_clear_output",
                on_click=clear_output_area,
                help="Clear translated output",
                disabled=not has_output,
                use_container_width=True,
            )

        if st.session_state.tb_preview_open and has_output:
            meta_info = st.session_state.get("last_translation") or {}
            src_label = meta_info.get("src_lang", st.session_state.lang_a_select)
            tgt_label = meta_info.get("tgt_lang", st.session_state.lang_b_select)
            show_translation_popup(text_b, src_label, tgt_label, can_give_feedback)

        msg = st.session_state.get("tb_message")
        if msg:
            kind, text = msg
            {"success": st.success, "warning": st.warning, "error": st.error}[kind](text)

# ====================== TRANSLATE BUTTON ======================
lang_a = st.session_state.lang_a_select
lang_b = st.session_state.lang_b_select

has_doc = bool(st.session_state.uploaded_doc_text.strip())
active_source_text = st.session_state.uploaded_doc_text if has_doc else st.session_state.text_a
active_word_limit = DOC_MAX_WORDS if has_doc else MAX_WORDS
active_word_count, _ = count_stats(active_source_text)
input_over_limit = active_word_count > active_word_limit
input_is_empty = active_word_count == 0

_, center_col, _ = st.columns([1, 1.2, 1])

with center_col:
    if input_over_limit:
        btn_help = f"{'Document' if has_doc else 'Text'} exceeds the {active_word_limit}-word limit ({active_word_count} words)"
    else:
        btn_help = f"Translate from {lang_a} to {lang_b}"

    translate_a_to_b = st.button(
        f"Translate to {lang_b} →",
        key="btn_a_to_b",
        help=btn_help,
        use_container_width=True,
        disabled=input_over_limit or input_is_empty,
    )

    if st.session_state.translate_success:
        st.success("Translation completed successfully!")
        st.session_state.translate_success = False

# ====================== VERIFICATION WARNING ======================
if st.session_state.translation_notes:
    st.warning(
        f"⚠️ {len(st.session_state.translation_notes)} line(s) could not be verified "
        "by the English model. Please review the translation before official use."
    )

# ====================== ACTIONS ======================
if translate_a_to_b:
    run_translation(active_source_text, lang_a, lang_b, "temp_text_b")

# ====================== FOOTER ======================
st.markdown("""
<div class="footer">
    <div class="footer-title">India Meteorological Department</div>
    <div>
        <a href="/About" target="_self">About</a> |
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