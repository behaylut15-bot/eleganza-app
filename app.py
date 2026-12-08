import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import datetime
import gspread
import json
import base64
import io
import re
from PIL import Image
from google.oauth2 import service_account
from fpdf import FPDF
from kenat import Kenat
import os
import urllib.request
from collections import defaultdict

st.set_page_config(
    page_title="eleganza HOMES | Evolved Elegance ERP",
    page_icon="🛋️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- EASY LOGO MANAGEMENT ---
# Logo is embedded directly below as default fallback AND automatically saved/loaded from "logo.png".
# You can also replace "logo.png" in the app folder or upload a new logo under "⚙️ Opening Balances & Setup".
LOGO_PATHS = ["logo.png", "logo.jpg", "logo.jpeg", "eleganza_logo.png"]
EMBEDDED_LOGO_B64 = ""

# --- OFFICIAL ELEGANZA BRAND & LUXURY EDITORIAL PALETTE ---
BLACK_BG = "#090A0C"
CARD_BLACK = "#111317"
ELEVATED_BLACK = "#181B21"
BORDER_DARK = "#262A33"

CHARCOAL_HEX = "#111317"
SAGE_HEX = "#10B981"       # Crisp Emerald Accent for Charts & Profit Values
CASHMERE_HEX = "#D4AF37"   # Signature Eleganza Champagne Gold Accent
STONE_HEX = "#9CA3AF"      # Refined Muted Neutral for Subtitles
IVORY_HEX = "#F8FAFC"      # Warm Editorial Alabaster White
AMBER_HEX = "#F59E0B"
RED_HEX = "#EF4444"

# --- CONSTANTS & HEADERS ---
SHOWROOM_REQ_SHEET = "Showroom_Requests"
SHOWROOM_REQ_HEADERS = [
    "SR_ID", "Date_EC", "Requested_By", "Customer_Or_Purpose",
    "Item_Code", "Item_Name", "Measure", "Requested_Qty",
    "Available_At_Request", "Status", "Handled_By", "Notes"
]

_REQ_HDRS = [
    "Request_ID", "Submitted_Date", "Submitted_By", "Supplier_Preference",
    "Item_Code", "Item_Name", "Measure", "Requested_Qty", "Est_Unit_Cost", "Status", "Notes"
]
REP_SHEET = "Purchase_Reports"
REQ_SHEET = "Purchase_Requests"
OPENING_BAL_SHEET = "Opening_Balances"
OPENING_BAL_HEADERS = [
    "Entry_Type", "Reference_Key", "Display_Name", "Date_EC",
    "Qty", "Unit_Value", "Total_Amount", "Currency", "Updated_By", "Notes"
]
SUP_CREDIT_SHEET = "Supplier_Credit_Ledger"
SUP_CREDIT_HEADERS = [
    "Tx_ID", "Date_EC", "Supplier_Name", "Tx_Type", "Ref_No",
    "Amount", "Account", "Notes"
]
PROFORMA_SHEET = "Proforma_Invoices"
PROFORMA_HEADERS = [
    "Proforma_No", "Date_EC", "Customer_Name", "Customer_Phone",
    "Item_Code", "Item_Name", "Qty", "Unit_Price", "Line_Total", "Grand_Total", "Validity_Days", "Notes"
]
REP_HEADERS = [
    "Report_ID", "Submitted_Date", "Supplier_Name",
    "Payment_Type", "Item_Code", "Item_Name", "Measure",
    "Qty", "Unit_Cost", "Total", "Status", "Approver", "Approved_Date", "Notes"
]
STOCK_MGMT_HEADERS = [
    "ITEM CODE", "ITEM NAME", "CATEGORY", "Measure", "MIN STOCK",
    "STOCK IN", "STOCK OUT", "STOCK AVAILABLE", "price", "total price", "STATUS", "Image_URL"
]
ACCOUNTS = ["Company Account", "SAMI", "JO"]
ETH_MONTHS = [
    "Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit",
    "Megabit", "Miazia", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"
]

# --- AUTO-DOWNLOAD FONTS FOR PDF ---
try:
    if not os.path.exists("DejaVuSans.ttf"):
        urllib.request.urlretrieve("https://unpkg.com/dejavu-fonts-ttf@2.37/ttf/DejaVuSans.ttf", "DejaVuSans.ttf")
    if not os.path.exists("DejaVuSans-Bold.ttf"):
        urllib.request.urlretrieve("https://unpkg.com/dejavu-fonts-ttf@2.37/ttf/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf")
    font_ready = os.path.exists("DejaVuSans.ttf") and os.path.exists("DejaVuSans-Bold.ttf")
except Exception:
    font_ready = os.path.exists("DejaVuSans.ttf") and os.path.exists("DejaVuSans-Bold.ttf")


def _find_local_logo():
    if "uploaded_brand_logo" in st.session_state and st.session_state.uploaded_brand_logo:
        return st.session_state.uploaded_brand_logo
    for p in LOGO_PATHS:
        if os.path.exists(p):
            try:
                with open(p, "rb") as f:
                    data = f.read()
                if data:
                    return data
            except Exception:
                continue
    if EMBEDDED_LOGO_B64:
        try:
            return base64.b64decode(EMBEDDED_LOGO_B64)
        except Exception:
            return None
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def _process_logo_cached(raw_bytes: bytes, mode: str):
    if not raw_bytes:
        return None
    try:
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        datas = img.getdata()
        new_data = []
        for r, g, b, a in datas:
            if a < 20:
                new_data.append((255, 255, 255, 0))
                continue
            brightness = (r + g + b) / 3.0
            # Remove warm off-white / alabaster logo background cleanly
            if brightness > 224:
                new_data.append((255, 255, 255, 0))
            else:
                alpha = int(min(255, max(0, (226 - brightness) * (255.0 / 150.0))))
                if mode == "dark_ui":
                    new_data.append((248, 250, 252, alpha))
                else:
                    new_data.append((38, 42, 47, alpha))
        out_img = Image.new("RGBA", img.size)
        out_img.putdata(new_data)
        bb = out_img.getbbox()
        if bb:
            pad = 6
            out_img = out_img.crop((
                max(0, bb[0] - pad),
                max(0, bb[1] - pad),
                min(out_img.width, bb[2] + pad),
                min(out_img.height, bb[3] + pad)
            ))
        buf = io.BytesIO()
        out_img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return raw_bytes


def get_processed_logo_bytes(mode="dark_ui"):
    """
    Converts your Eleganza Homes logo (including warm off-white background #F2F1EC) into:
    - 'dark_ui': Crisp ivory/white transparent PNG for dark UI headers/sidebars
    - 'light_pdf': Crisp charcoal transparent PNG for white/ivory PDF headers
    """
    raw_bytes = _find_local_logo()
    if not raw_bytes:
        return None
    return _process_logo_cached(raw_bytes, mode)


def get_logo_b64(mode="dark_ui"):
    b = get_processed_logo_bytes(mode)
    return base64.b64encode(b).decode("utf-8") if b else ""


def normalize_image_url(raw_url):
    if not raw_url or pd.isna(raw_url):
        return ""
    s = str(raw_url).strip()
    if not s or s.lower() in ("nan", "none", "null"):
        return ""
    m_file = re.search(r"drive\.google\.com/file/d/([a-zA-Z0-9_-]+)", s)
    if m_file:
        return f"https://lh3.googleusercontent.com/d/{m_file.group(1)}"
    m_open = re.search(r"(?:drive\.google\.com/open\?id=|drive\.google\.com/uc\?.*id=)([a-zA-Z0-9_-]+)", s)
    if m_open:
        return f"https://lh3.googleusercontent.com/d/{m_open.group(1)}"
    return s


def get_sheet_image_from_row(row):
    if row is None:
        return ""
    for col_candidate in ["Image_URL", "IMAGE_URL", "Image URL", "IMAGE URL", "Image", "IMAGE"]:
        if col_candidate in row and pd.notna(row.get(col_candidate)):
            val = str(row.get(col_candidate)).strip()
            if val and val.lower() not in ("nan", "none", "null"):
                return val
    return ""


def resolve_item_image(sku, name="", category="", sheet_img="", custom_imgs=None):
    sheet_img_clean = normalize_image_url(sheet_img)
    if sheet_img_clean.startswith("http") or sheet_img_clean.startswith("data:image"):
        return sheet_img_clean

    custom_imgs = custom_imgs or {}
    sku_clean = str(sku).strip()
    if sku_clean in custom_imgs and custom_imgs[sku_clean]:
        return normalize_image_url(custom_imgs[sku_clean])

    cat_l = str(category or "").lower()
    name_l = str(name or "").lower()
    if "lighting" in cat_l or "chandelier" in name_l or "lamp" in name_l:
        return "https://images.unsplash.com/photo-1513519245088-0e12902e5a38?auto=format&fit=crop&w=600&q=80"
    elif "decor" in cat_l or "accessory" in cat_l or "vase" in name_l:
        return "https://images.unsplash.com/photo-1583847268964-b28dc8f51f92?auto=format&fit=crop&w=600&q=80"
    elif "bedroom" in cat_l or "bed" in name_l:
        return "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?auto=format&fit=crop&w=600&q=80"
    return "https://images.unsplash.com/photo-1555041469-a586c61ea9bc?auto=format&fit=crop&w=600&q=80"


def _download_image_bytes_raw(img_src):
    if not img_src:
        return None
    try:
        s = normalize_image_url(img_src)
        if s.startswith("data:image") and "," in s:
            b64_part = s.split(",", 1)[1]
            return base64.b64decode(b64_part)
        if os.path.exists(s):
            with open(s, "rb") as f:
                return f.read()
        if s.startswith("http://") or s.startswith("https://"):
            req = urllib.request.Request(s, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                return resp.read()
    except Exception:
        return None
    return None


@st.cache_data(ttl=300, show_spinner=False)
def image_source_to_bytes(img_src):
    return _download_image_bytes_raw(img_src)


# --- ELEGANZA HOMES LUXURY EDITORIAL UI THEME ---
st.markdown(f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {{
        font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
        font-size: 13.5px !important;
    }}
    .stApp {{
        background: radial-gradient(circle at top right, #14171F 0%, {BLACK_BG} 55%) !important;
        color: {IVORY_HEX} !important;
    }}
    header[data-testid="stHeader"] {{
        background-color: transparent !important;
    }}
    .brand-header {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        background: linear-gradient(135deg, rgba(24,27,33,0.96) 0%, rgba(15,17,22,0.98) 100%);
        padding: 16px 26px;
        border-radius: 16px;
        border: 1px solid rgba(212, 175, 55, 0.25);
        border-left: 4px solid {CASHMERE_HEX};
        margin-bottom: 20px;
        box-shadow: 0 12px 32px rgba(0,0,0,0.65), inset 0 1px 0 rgba(255,255,255,0.06);
        backdrop-filter: blur(10px);
    }}
    .brand-left {{
        display: flex;
        align-items: center;
        gap: 16px;
    }}
    .brand-title {{
        font-family: 'Cormorant Garamond', Georgia, serif !important;
        font-size: 25px !important;
        font-weight: 700 !important;
        color: {IVORY_HEX} !important;
        letter-spacing: 3.2px;
        margin: 0 !important;
        line-height: 1.05;
    }}
    .brand-sub {{
        font-size: 10.5px !important;
        color: {STONE_HEX};
        letter-spacing: 1.8px;
        text-transform: uppercase;
        margin-top: 4px;
        font-weight: 600;
    }}
    .brand-date-pill {{
        background: rgba(212, 175, 55, 0.08);
        border: 1px solid rgba(212, 175, 55, 0.35);
        color: {IVORY_HEX};
        padding: 7px 15px;
        border-radius: 24px;
        font-size: 11.5px !important;
        font-weight: 600;
        text-align: right;
    }}
    div[data-testid="stMetric"] {{
        background: linear-gradient(180deg, {ELEVATED_BLACK} 0%, {CARD_BLACK} 100%) !important;
        padding: 15px 18px;
        border-radius: 14px;
        border: 1px solid {BORDER_DARK};
        border-top: 2px solid rgba(212, 175, 55, 0.55);
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.45);
        transition: transform 0.2s ease, border-color 0.2s ease;
    }}
    div[data-testid="stMetric"]:hover {{
        transform: translateY(-2px);
        border-color: rgba(212, 175, 55, 0.65);
    }}
    div[data-testid="stMetric"] label {{
        color: {STONE_HEX} !important;
        font-size: 10.5px !important;
        font-weight: 700 !important;
        text-transform: uppercase;
        letter-spacing: 0.9px;
    }}
    div[data-testid="stMetricValue"] {{
        color: {IVORY_HEX} !important;
        font-size: 19px !important;
        font-weight: 700 !important;
    }}
    div[data-baseweb="tab-list"] {{
        gap: 6px !important;
        background: {CARD_BLACK} !important;
        padding: 7px;
        border-radius: 12px;
        border: 1px solid {BORDER_DARK};
        flex-wrap: wrap;
        box-shadow: 0 4px 16px rgba(0,0,0,0.4);
    }}
    .stTabs [data-baseweb="tab"] {{
        border-radius: 9px !important;
        padding: 7px 13px !important;
        color: {STONE_HEX} !important;
        background-color: transparent !important;
        font-weight: 500;
        font-size: 12.5px !important;
        transition: all 0.15s ease;
    }}
    .stTabs [data-baseweb="tab"]:hover {{
        color: {IVORY_HEX} !important;
        background-color: rgba(255,255,255,0.04) !important;
    }}
    .stTabs [aria-selected="true"] {{
        background: linear-gradient(135deg, rgba(212, 175, 55, 0.18) 0%, rgba(212, 175, 55, 0.06) 100%) !important;
        color: {CASHMERE_HEX} !important;
        font-weight: 700 !important;
        border: 1px solid rgba(212, 175, 55, 0.6) !important;
    }}
    section[data-testid="stSidebar"] {{
        background: linear-gradient(180deg, #0D0F13 0%, #090A0C 100%) !important;
        border-right: 1px solid {BORDER_DARK};
    }}
    .user-badge {{
        background: linear-gradient(135deg, rgba(212, 175, 55, 0.14), rgba(24, 27, 33, 0.9));
        color: {IVORY_HEX};
        padding: 12px;
        border-radius: 12px;
        text-align: center;
        font-weight: 700;
        margin-bottom: 14px;
        border: 1px solid rgba(212, 175, 55, 0.45);
    }}
    .treasury-card {{
        background: linear-gradient(180deg, {ELEVATED_BLACK} 0%, {CARD_BLACK} 100%);
        border: 1px solid {BORDER_DARK};
        border-top: 3px solid {CASHMERE_HEX};
        border-radius: 14px;
        padding: 16px;
        margin-bottom: 12px;
        box-shadow: 0 6px 20px rgba(0,0,0,0.45);
    }}
    .catalog-card {{
        background: linear-gradient(180deg, {ELEVATED_BLACK} 0%, {CARD_BLACK} 100%);
        border: 1px solid {BORDER_DARK};
        border-radius: 14px;
        padding: 14px;
        text-align: center;
        margin-bottom: 16px;
        box-shadow: 0 8px 22px rgba(0,0,0,0.55);
    }}
    .lock-banner {{
        background: linear-gradient(90deg, rgba(16, 185, 129, 0.12), rgba(24, 27, 33, 0.95));
        border: 1px solid rgba(16, 185, 129, 0.4);
        border-left: 4px solid {SAGE_HEX};
        border-radius: 12px;
        padding: 12px 16px;
        margin-bottom: 14px;
    }}
    div[data-testid="stExpander"] {{
        background-color: {CARD_BLACK} !important;
        border: 1px solid {BORDER_DARK} !important;
        border-radius: 12px !important;
    }}
    button[kind="primary"] {{
        background: linear-gradient(135deg, #D4AF37 0%, #B89024 100%) !important;
        color: #090A0C !important;
        font-weight: 700 !important;
        border: none !important;
        border-radius: 9px !important;
    }}
    </style>
""", unsafe_allow_html=True)


# --- ETHIOPIAN CALENDAR & DATA HELPERS ---
def _kenat_to_ethiopian(date_obj):
    dt = date_obj.date() if hasattr(date_obj, "date") else date_obj
    k = Kenat(dt)
    if hasattr(k, "get_ethiopian"):
        res = k.get_ethiopian()
        if isinstance(res, dict):
            return {"year": int(res["year"]), "month": int(res["month"]), "day": int(res["day"])}
        if hasattr(res, "year"):
            return {"year": int(res.year), "month": int(res.month), "day": int(res.day)}
    for attr in ("ethiopian", "eth_date"):
        if hasattr(k, attr):
            val = getattr(k, attr)
            if isinstance(val, dict):
                return {"year": int(val["year"]), "month": int(val["month"]), "day": int(val["day"])}
            if hasattr(val, "year"):
                return {"year": int(val.year), "month": int(val.month), "day": int(val.day)}
    raise ValueError("Unsupported Kenat Ethiopian conversion interface")


def _kenat_to_gregorian(eth_y, eth_m, eth_d):
    candidates = [
        f"{int(eth_y):04d}/{int(eth_m):02d}/{int(eth_d):02d}",
        f"{int(eth_y)}/{int(eth_m)}/{int(eth_d)}",
        f"{int(eth_d):02d}/{int(eth_m):02d}/{int(eth_y):04d}",
    ]
    for s in candidates:
        try:
            k = Kenat(s)
            if hasattr(k, "get_gregorian"):
                g = k.get_gregorian()
                if isinstance(g, dict):
                    return datetime.date(int(g["year"]), int(g["month"]), int(g["day"]))
                if hasattr(g, "year"):
                    return datetime.date(int(g.year), int(g.month), int(g.day))
        except Exception:
            continue
    y, m, d = int(eth_y), int(eth_m), int(eth_d)
    jdn = 1723856 + 365 * (y - 1) + ((y - 1) // 4) + 30 * (m - 1) + (d - 1)
    f = jdn + 1401 + (((4 * jdn + 274277) // 146097) * 3) // 4 - 38
    e = 4 * f + 3
    g = (e % 1461) // 4
    h = 5 * g + 2
    day = (h % 153) // 5 + 1
    month = ((h // 153 + 2) % 12) + 1
    year = (e // 1461) - 4716 + (14 - month) // 12
    return datetime.date(year, month, day)


def to_ethiopian(date_val):
    if pd.isna(date_val):
        return ""
    try:
        eth = _kenat_to_ethiopian(date_val)
        return f"{eth['day']:02d}/{eth['month']:02d}/{eth['year']} EC ({ETH_MONTHS[eth['month']-1]})"
    except Exception:
        return str(date_val)


def to_ethiopian_short(date_val):
    if pd.isna(date_val):
        return ""
    try:
        eth = _kenat_to_ethiopian(date_val)
        return f"{eth['day']:02d}/{eth['month']:02d}/{eth['year']}"
    except Exception:
        return str(date_val)


def get_eth_month_label(y, m):
    try:
        y_int, m_int = int(y), int(m)
        if y_int > 0 and 1 <= m_int <= 13:
            return f"{ETH_MONTHS[m_int-1]} {y_int} EC"
    except Exception:
        pass
    return "Unknown Date"


def max_eth_day(eth_y, eth_m):
    if int(eth_m) == 13:
        return 6 if (int(eth_y) % 4 == 3) else 5
    return 30


def get_greg_from_eth(eth_y, eth_m, eth_d):
    try:
        clamped_d = min(int(eth_d), max_eth_day(eth_y, eth_m))
        g = _kenat_to_gregorian(int(eth_y), int(eth_m), clamped_d)
        return pd.to_datetime(g)
    except Exception:
        return pd.NaT


def parse_smart_eth_or_greg_date(val):
    if pd.isna(val) or str(val).strip() in ("", "DATE", "date", "Date"):
        return pd.NaT
    s = str(val).strip()
    parts = s.split("/")
    if len(parts) == 3:
        try:
            d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
            if 1990 <= y <= 2022:
                g = _kenat_to_gregorian(y, m, min(d, max_eth_day(y, m)))
                return pd.to_datetime(g)
            return pd.to_datetime(datetime.date(y, m, d))
        except Exception:
            pass
    return pd.to_datetime(s, dayfirst=True, errors="coerce")


def clean_num(val):
    if pd.isna(val):
        return 0.0
    try:
        s = str(val).replace(",", "").replace("ETB", "").replace("$", "").strip()
        if s in ("", "-", "None", "nan", "#REF!", "#N/A", "#VALUE!"):
            return 0.0
        return float(s)
    except Exception:
        return 0.0


def get_sheet_url():
    return st.secrets.get("eleganza_url", st.secrets.get("sofabet_url", ""))


def get_google_creds():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    try:
        if "gcp_service_account" in st.secrets:
            secret_data = st.secrets["gcp_service_account"]
            if "key_base64" in secret_data:
                json_str = base64.b64decode(secret_data["key_base64"]).decode("utf-8")
                key_dict = json.loads(json_str)
                return service_account.Credentials.from_service_account_info(key_dict, scopes=scope)
            else:
                return service_account.Credentials.from_service_account_info(secret_data, scopes=scope)
    except Exception:
        return service_account.Credentials.from_service_account_file("key.json", scopes=scope)


def _get_sheets_global():
    creds = get_google_creds()
    return gspread.authorize(creds).open_by_url(get_sheet_url())


def _ensure_sheet(ws_name, headers):
    sh = _get_sheets_global()
    try:
        ws = sh.worksheet(ws_name)
        first_row = ws.row_values(1)
        if not first_row or str(first_row[0]).strip() != str(headers[0]).strip():
            ws.insert_row(headers, index=1)
        return ws
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=ws_name, rows=2000, cols=len(headers))
        ws.append_row(headers)
        return ws


def _get_all_records_robust(ws):
    try:
        all_vals = ws.get_all_values()
        if not all_vals or len(all_vals) < 2:
            return []
        headers = [str(h).strip() for h in all_vals[0]]
        if not headers or headers[0] == "":
            return []
        data = []
        for row in all_vals[1:]:
            if not any(row):
                continue
            if len(row) < len(headers):
                row = list(row) + [""] * (len(headers) - len(row))
            elif len(row) > len(headers):
                row = row[:len(headers)]
            data.append(dict(zip(headers, row)))
        return data
    except Exception:
        return []


@st.cache_data(ttl=30, show_spinner=False)
def _load_records_cached(ws_name: str, headers_tuple: tuple, _cache_bust: int = 0):
    ws = _ensure_sheet(ws_name, list(headers_tuple))
    return _get_all_records_robust(ws)


def _find_all_matching_rows(ws, match_fn):
    out = []
    try:
        all_vals = ws.get_all_values()
        if not all_vals or len(all_vals) < 2:
            return out
        headers = [str(h).strip() for h in all_vals[0]]
        for i, row in enumerate(all_vals[1:], start=2):
            padded = list(row) + [""] * (len(headers) - len(row))
            rec = dict(zip(headers, padded))
            try:
                if match_fn(rec):
                    out.append(i)
            except Exception:
                continue
    except Exception:
        pass
    return out


def append_stock_in_by_header(row_map: dict):
    """Appends to STOCK IN matched by column header name so column ordering changes won't corrupt data."""
    ws = _get_sheets_global().worksheet("STOCK IN")
    all_vals = ws.get_all_values()
    headers = [str(h).strip() for h in all_vals[0]] if all_vals else []
    if not headers:
        default_cols = [
            "REF NO", "DATE", "ITEM NAME", "ITEM NUMBER", "Measure",
            "STOCK IN", "PRICE", "credit price", "TOTAL PRICE", "total credit price",
            "suppliers", "is_credit", "Account"
        ]
        ws.append_row(default_cols, value_input_option="USER_ENTERED")
        headers = default_cols
    out_row = [row_map.get(h, "") for h in headers]
    ws.append_row(out_row, value_input_option="USER_ENTERED")


def get_eleganza_tab(sheet, tab_name, anchor_col):
    try:
        raw = sheet.worksheet(tab_name).get_all_values()
        if not raw:
            return pd.DataFrame()
        header_idx = None
        for idx, row in enumerate(raw[:15]):
            cleaned = [str(c).strip() for c in row]
            if anchor_col in cleaned:
                header_idx = idx
                break
        if header_idx is None:
            return pd.DataFrame()

        headers = [str(c).strip() if str(c).strip() != "" else f"Col_{i}" for i, c in enumerate(raw[header_idx])]
        seen = {}
        unique_headers = []
        for h in headers:
            if h in seen:
                seen[h] += 1
                unique_headers.append(f"{h}_{seen[h]}")
            else:
                seen[h] = 0
                unique_headers.append(h)

        rows = raw[header_idx + 1:]
        df = pd.DataFrame(rows, columns=unique_headers)
        df = df.replace("", pd.NA).dropna(how="all")
        df = df[df[anchor_col].astype(str).str.strip() != anchor_col]
        return df.reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def _find_stock_mgmt_header_row(all_vals):
    for idx, row in enumerate(all_vals[:15], start=1):
        cleaned = [str(c).strip() for c in row]
        if "ITEM CODE" in cleaned:
            return idx, cleaned
    return 1, [str(c).strip() for c in (all_vals[0] if all_vals else STOCK_MGMT_HEADERS)]


def _find_or_create_image_col(ws, hdr_row_idx, headers):
    for idx, h in enumerate(headers):
        if str(h).strip().lower() in ("image_url", "image url", "image"):
            return idx, h
    img_col_1based = len(headers) + 1
    ws.update_cell(hdr_row_idx, img_col_1based, "Image_URL")
    headers.append("Image_URL")
    return len(headers) - 1, "Image_URL"


def add_catalog_item_to_sheet(item_dict):
    sh = _get_sheets_global()
    ws = sh.worksheet("Stock Management")
    all_vals = ws.get_all_values()
    hdr_row_idx, headers = _find_stock_mgmt_header_row(all_vals)
    if not headers:
        headers = list(STOCK_MGMT_HEADERS)
        ws.append_row(headers)
        hdr_row_idx = 1

    _, img_hdr_name = _find_or_create_image_col(ws, hdr_row_idx, headers)
    if "Image_URL" in item_dict and img_hdr_name != "Image_URL":
        item_dict[img_hdr_name] = item_dict["Image_URL"]

    new_row = [item_dict.get(h, "") for h in headers]
    ws.append_row(new_row, value_input_option="USER_ENTERED")


def update_catalog_item_in_sheet(target_sku, updated_dict):
    sh = _get_sheets_global()
    ws = sh.worksheet("Stock Management")
    all_vals = ws.get_all_values()
    hdr_row_idx, headers = _find_stock_mgmt_header_row(all_vals)
    _, img_hdr_name = _find_or_create_image_col(ws, hdr_row_idx, headers)
    if "Image_URL" in updated_dict and img_hdr_name != "Image_URL":
        updated_dict[img_hdr_name] = updated_dict["Image_URL"]

    code_col_idx = headers.index("ITEM CODE") if "ITEM CODE" in headers else 0
    for r_offset, row in enumerate(all_vals[hdr_row_idx:], start=hdr_row_idx + 1):
        padded = list(row) + [""] * (len(headers) - len(row))
        if str(padded[code_col_idx]).strip() == str(target_sku).strip():
            cells = []
            for c_idx, h in enumerate(headers, start=1):
                val = updated_dict.get(h, padded[c_idx - 1])
                cells.append(gspread.Cell(r_offset, c_idx, val))
            ws.update_cells(cells, value_input_option="USER_ENTERED")
            return True
    return False


def delete_catalog_item_from_sheet(target_sku):
    sh = _get_sheets_global()
    ws = sh.worksheet("Stock Management")
    all_vals = ws.get_all_values()
    hdr_row_idx, headers = _find_stock_mgmt_header_row(all_vals)
    code_col_idx = headers.index("ITEM CODE") if "ITEM CODE" in headers else 0
    for r_offset, row in enumerate(all_vals[hdr_row_idx:], start=hdr_row_idx + 1):
        padded = list(row) + [""] * (len(headers) - len(row))
        if str(padded[code_col_idx]).strip() == str(target_sku).strip():
            ws.delete_rows(r_offset)
            return True
    return False


def upsert_opening_balance_sheet_row(entry_type, ref_key, display_name, date_ec, qty, unit_val, total_amt, currency, updated_by, notes=""):
    """Writes or updates a dedicated Opening_Balances row in Google Sheets (single source of truth, prevents duplicate inflation)."""
    ws = _ensure_sheet(OPENING_BAL_SHEET, OPENING_BAL_HEADERS)
    all_vals = ws.get_all_values()
    headers = all_vals[0] if all_vals else list(OPENING_BAL_HEADERS)
    row_payload = [
        str(entry_type), str(ref_key), str(display_name), str(date_ec),
        float(qty), float(unit_val), float(total_amt), str(currency),
        str(updated_by), str(notes)
    ]
    for r_idx, row in enumerate(all_vals[1:], start=2):
        padded = list(row) + [""] * (len(headers) - len(row))
        if str(padded[0]).strip() == str(entry_type).strip() and str(padded[1]).strip() == str(ref_key).strip():
            cells = [gspread.Cell(r_idx, c_i, val) for c_i, val in enumerate(row_payload, start=1)]
            ws.update_cells(cells, value_input_option="USER_ENTERED")
            return "updated"
    ws.append_row(row_payload, value_input_option="USER_ENTERED")
    return "inserted"


def upsert_cash_opening_row(account_name, date_ec, amount, notes):
    """Ensures each account has at most ONE Opening Balance row in Cash_Accounts (updates existing row instead of duplicating)."""
    ws_cash = _ensure_sheet("Cash_Accounts", ["Date", "Account", "Type", "Category", "Amount", "Notes"])
    all_vals = ws_cash.get_all_values()
    headers = all_vals[0] if all_vals else ["Date", "Account", "Type", "Category", "Amount", "Notes"]
    new_row = [str(date_ec), str(account_name), "Cash In", "Opening Balance", float(amount), str(notes)]
    for r_idx, row in enumerate(all_vals[1:], start=2):
        padded = list(row) + [""] * (len(headers) - len(row))
        if str(padded[1]).strip() == str(account_name).strip() and str(padded[3]).strip().lower() == "opening balance":
            cells = [gspread.Cell(r_idx, c_i, val) for c_i, val in enumerate(new_row, start=1)]
            ws_cash.update_cells(cells, value_input_option="USER_ENTERED")
            return
    if float(amount) > 0:
        ws_cash.append_row(new_row, value_input_option="USER_ENTERED")


def upsert_supplier_opening_row(supplier_name, date_ec, amount, notes):
    """Ensures each supplier has at most ONE Opening Balance row in Supplier_Credit_Ledger."""
    ws_sc = _ensure_sheet(SUP_CREDIT_SHEET, SUP_CREDIT_HEADERS)
    all_vals = ws_sc.get_all_values()
    headers = all_vals[0] if all_vals else list(SUP_CREDIT_HEADERS)
    for r_idx, row in enumerate(all_vals[1:], start=2):
        padded = list(row) + [""] * (len(headers) - len(row))
        if str(padded[2]).strip() == str(supplier_name).strip() and str(padded[3]).strip().lower() == "opening balance":
            upd_row = [padded[0] or f"SC-OP-{supplier_name[:8]}", str(date_ec), str(supplier_name), "Opening Balance", "OPENING", float(amount), "N/A", str(notes)]
            cells = [gspread.Cell(r_idx, c_i, val) for c_i, val in enumerate(upd_row, start=1)]
            ws_sc.update_cells(cells, value_input_option="USER_ENTERED")
            return
    if float(amount) > 0:
        txid = f"SC-OP-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
        ws_sc.append_row([txid, str(date_ec), str(supplier_name), "Opening Balance", "OPENING", float(amount), "N/A", str(notes)], value_input_option="USER_ENTERED")


# =====================================================================
# ELEGANZA HOMES BRANDED PDF REPORT SUITE (CLEAN WHITE/IVORY HEADER)
# =====================================================================
class EleganzaReportPDF(FPDF):
    def __init__(self, font_name="Helvetica"):
        super().__init__()
        self.font_name = font_name
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(10, 10, 10)

    def footer(self):
        self.set_y(self.h - 14)
        self.set_draw_color(205, 205, 205)
        self.set_line_width(0.35)
        self.line(10, self.get_y(), self.w - 10, self.get_y())
        self.set_y(self.h - 11)
        self.set_font(self.font_name, "", 6.5)
        self.set_text_color(100, 100, 100)
        self.cell(0, 5, f"eleganza HOMES  |  Evolved Elegance  |  eleganza.com  |  +251 9123 4567  |  Page {self.page_no()}", align="C")


def _init_pdf():
    if font_ready:
        try:
            pdf = EleganzaReportPDF("DejaVu")
            pdf.add_font("DejaVu", "", "DejaVuSans.ttf")
            pdf.add_font("DejaVu", "B", "DejaVuSans-Bold.ttf")
            return pdf
        except Exception:
            pass
    return EleganzaReportPDF("Helvetica")


def _draw_pdf_header(pdf, title, subtitle):
    """Clean, high-craft Alabaster/White editorial header with dark Eleganza Homes logo mark."""
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)
    WARM_BG = (247, 246, 242)
    BORDER_GRAY = (210, 208, 200)
    MUTED_GRAY = (110, 112, 117)

    pdf.set_fill_color(*WARM_BG)
    pdf.rect(0, 0, pdf.w, 24, "F")

    pdf.set_draw_color(*CHARCOAL)
    pdf.set_line_width(0.6)
    pdf.line(10, 24, pdf.w - 10, 24)

    text_x = 10
    logo_bytes = get_processed_logo_bytes("light_pdf")
    if logo_bytes:
        try:
            pdf.image(io.BytesIO(logo_bytes), x=10, y=3.5, h=16.5)
            text_x = 32
        except Exception:
            text_x = 10

    pdf.set_xy(text_x, 5.0)
    pdf.set_font(f_name, "B", 12)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 6.5, "eleganza HOMES", align="L")

    pdf.set_xy(text_x, 12.0)
    pdf.set_font(f_name, "", 7.5)
    pdf.set_text_color(*MUTED_GRAY)
    pdf.cell(0, 4.5, "Evolved Elegance  |  eleganza.com  |  +251 9123 4567", align="L")

    pdf.set_xy(10, 7.5)
    pdf.set_font(f_name, "B", 7.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 6, "OFFICIAL DOCUMENT", align="R")

    pdf.set_y(29)
    pdf.set_font(f_name, "B", 11.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, title, align="C")
    pdf.ln(7)

    pdf.set_font(f_name, "", 8)
    pdf.set_text_color(*MUTED_GRAY)
    pdf.cell(0, 5, subtitle, align="C")
    pdf.ln(7)

    meta_y = pdf.get_y()
    pdf.set_fill_color(*WARM_BG)
    pdf.set_draw_color(*BORDER_GRAY)
    pdf.set_line_width(0.3)
    pdf.rect(10, meta_y, pdf.w - 20, 7, "DF")

    pdf.set_y(meta_y + 1.5)
    pdf.set_x(10)
    pdf.set_font(f_name, "", 7.5)
    pdf.set_text_color(*CHARCOAL)
    gen_eth = to_ethiopian(pd.Timestamp.now())
    gen_greg = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.cell(0, 4, f"Ethiopian Date: {gen_eth}    |    Gregorian: {gen_greg}", align="C")
    pdf.ln(8)


def _draw_pdf_table(pdf, headers, rows, font_size=6.0, col_widths=None):
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)
    IVORY = (247, 246, 242)
    WHITE = (255, 255, 255)
    DARK = (25, 25, 25)
    usable_w = pdf.w - 20
    if not col_widths:
        col_widths = [usable_w / len(headers)] * len(headers)

    def _hdr():
        pdf.set_fill_color(*CHARCOAL)
        pdf.set_text_color(*WHITE)
        pdf.set_font(f_name, "B", font_size + 0.5)
        pdf.set_x(10)
        for h, w in zip(headers, col_widths):
            pdf.cell(w, 6, str(h), border=0, align="C", fill=True)
        pdf.ln()

    _hdr()
    if not rows:
        pdf.set_font(f_name, "", font_size + 1)
        pdf.set_text_color(140, 140, 140)
        pdf.cell(0, 9, "No records found for this selection.", align="C")
        pdf.ln(9)
        return

    pdf.set_font(f_name, "", font_size)
    pdf.set_text_color(*DARK)

    for i, row in enumerate(rows):
        if pdf.get_y() + 5 > pdf.h - pdf.b_margin - 5:
            pdf.add_page()
            _hdr()
            pdf.set_font(f_name, "", font_size)
            pdf.set_text_color(*DARK)
        pdf.set_fill_color(*(IVORY if i % 2 == 0 else WHITE))
        pdf.set_x(10)
        for item, w in zip(row, col_widths):
            s = str(item).strip().replace("\n", " ")
            if s.lower() in ("nan", "none"):
                s = ""
            while pdf.get_string_width(s) > (w - 1.5) and len(s) > 1:
                s = s[:-1]
            pdf.cell(w, 5.2, s, border=0, align="C", fill=True)
        pdf.ln()


def _draw_total_banner(pdf, label, amount):
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)
    WARM_BG = (247, 246, 242)
    MUTED = (100, 102, 108)
    pdf.ln(5)
    if pdf.get_y() + 18 > pdf.h - pdf.b_margin:
        pdf.add_page()
    box_w = 96
    box_x = pdf.w - 10 - box_w
    box_y = pdf.get_y()
    pdf.set_fill_color(*CHARCOAL)
    pdf.rect(box_x, box_y, 3.0, 14, "F")
    pdf.set_fill_color(*WARM_BG)
    pdf.set_draw_color(205, 203, 196)
    pdf.rect(box_x + 3.0, box_y, box_w - 3.0, 14, "DF")
    pdf.set_xy(box_x + 7, box_y + 1.5)
    pdf.set_font(f_name, "B", 7.0)
    pdf.set_text_color(*MUTED)
    pdf.cell(box_w - 10, 4, label.upper(), align="L")
    pdf.set_xy(box_x + 7, box_y + 6.5)
    pdf.set_font(f_name, "B", 9.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(box_w - 10, 6, f"ETB {amount:,.2f}", align="R")


def generate_proforma_pdf(proforma_no, cust_name, cust_phone, validity_days, items_list, notes_txt, include_images=True):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, f"PROFORMA INVOICE  #{proforma_no}", f"Prepared For: {cust_name}  |  Phone: {cust_phone or 'N/A'}  |  Valid: {validity_days} Days")
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)
    IVORY = (247, 246, 242)
    WHITE = (255, 255, 255)
    DARK = (25, 25, 25)

    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "Itemized Handcrafted Furniture & Home Accessories Quotation (ETB)")
    pdf.ln(7)

    grand_total = sum(clean_num(it["Qty"]) * clean_num(it["Unit_Price"]) for it in items_list)

    if not include_images:
        rows = []
        for idx, it in enumerate(items_list, start=1):
            lt = clean_num(it["Qty"]) * clean_num(it["Unit_Price"])
            rows.append([
                str(idx), str(it["Item_Code"]), str(it["Item_Name"]),
                f"{clean_num(it['Qty']):,.0f}", f"{clean_num(it['Unit_Price']):,.2f}", f"{lt:,.2f}"
            ])
        _draw_pdf_table(pdf, ["#", "SKU", "Item Description", "Qty", "Unit Price (ETB)", "Line Total (ETB)"], rows, font_size=6.5, col_widths=[12, 26, 76, 18, 36, 42])
    else:
        col_widths = [10, 18, 22, 66, 16, 30, 32]
        headers = ["#", "Photo", "SKU", "Item Description", "Qty", "Unit Price", "Line Total"]
        row_h = 16.0

        def _img_hdr():
            pdf.set_fill_color(*CHARCOAL)
            pdf.set_text_color(*WHITE)
            pdf.set_font(f_name, "B", 6.5)
            pdf.set_x(10)
            for h, w in zip(headers, col_widths):
                pdf.cell(w, 6.5, h, border=0, align="C", fill=True)
            pdf.ln()

        _img_hdr()
        for idx, it in enumerate(items_list, start=1):
            if pdf.get_y() + row_h + 2 > pdf.h - pdf.b_margin - 4:
                pdf.add_page()
                _img_hdr()

            y_top = pdf.get_y()
            lt = clean_num(it["Qty"]) * clean_num(it["Unit_Price"])
            pdf.set_fill_color(*(IVORY if idx % 2 == 0 else WHITE))
            pdf.set_x(10)
            for w in col_widths:
                pdf.cell(w, row_h, "", border=0, fill=True)

            img_bytes = image_source_to_bytes(it.get("Image_Src", ""))
            if img_bytes:
                try:
                    pdf.image(io.BytesIO(img_bytes), x=10 + 10 + 2, y=y_top + 1.5, w=14, h=row_h - 3)
                except Exception:
                    pdf.set_xy(10 + 10, y_top + row_h / 2 - 2.5)
                    pdf.set_font(f_name, "", 6.0)
                    pdf.set_text_color(120, 120, 120)
                    pdf.cell(18, 5, "No Img", align="C")
            else:
                pdf.set_xy(10 + 10, y_top + row_h / 2 - 2.5)
                pdf.set_font(f_name, "", 6.0)
                pdf.set_text_color(120, 120, 120)
                pdf.cell(18, 5, "No Img", align="C")

            col_values = [
                (str(idx), "C"), ("", "C"), (str(it["Item_Code"]), "C"),
                (str(it["Item_Name"]), "L"), (f"{clean_num(it['Qty']):,.0f}", "C"),
                (f"{clean_num(it['Unit_Price']):,.2f}", "R"), (f"{lt:,.2f}", "R"),
            ]
            x_cursor = 10
            pdf.set_font(f_name, "", 6.5)
            pdf.set_text_color(*DARK)
            for c_idx, (w, (val_txt, aln)) in enumerate(zip(col_widths, col_values)):
                if c_idx == 1:
                    x_cursor += w
                    continue
                s = str(val_txt).strip()
                while pdf.get_string_width(s) > (w - 2) and len(s) > 1:
                    s = s[:-1]
                pdf.set_xy(x_cursor + (1.5 if aln == "L" else 0), y_top + (row_h - 4.5) / 2)
                pdf.cell(w - (2.5 if aln in ("L", "R") else 0), 4.5, s, align=aln)
                x_cursor += w

            pdf.set_y(y_top + row_h)

    if notes_txt:
        pdf.ln(5)
        pdf.set_font(f_name, "B", 7.5)
        pdf.set_text_color(*CHARCOAL)
        pdf.cell(0, 6, "Terms & Notes:")
        pdf.ln(6)
        pdf.set_font(f_name, "", 7.0)
        pdf.set_text_color(60, 60, 60)
        pdf.multi_cell(0, 5, str(notes_txt))

    _draw_total_banner(pdf, "Proforma Grand Total", grand_total)
    return bytes(pdf.output())


def generate_executive_pnl_pdf(period_label, rev, cogs, gross_p, opex, net_p, stock_val, asset_val):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, "Executive Profit & Loss Statement", f"Reporting Period: {period_label}")
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)

    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "1. Merchandising Income Statement (ETB)")
    pdf.ln(7)

    pnl_rows = [
        ["Gross Retail & Wholesale Revenue", f"ETB {rev:,.2f}"],
        ["Cost of Goods Sold (COGS / Import & Local Sourcing)", f"(ETB {cogs:,.2f})"],
        ["Gross Merchandising Profit", f"ETB {gross_p:,.2f}"],
        ["Operating Expenses (Showroom Rent, Delivery, Staff, Utilities)", f"(ETB {opex:,.2f})"],
        ["Net Operating Profit", f"ETB {net_p:,.2f}"],
    ]
    _draw_pdf_table(pdf, ["Financial Line Item", "Amount (ETB)"], pnl_rows, font_size=7.5, col_widths=[130, 60])

    pdf.ln(6)
    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "2. Inventory & Asset Summary")
    pdf.ln(7)
    bal_rows = [
        ["Closing Showroom & Warehouse Stock Value", f"ETB {stock_val:,.2f}"],
        ["Total Showroom & Office Fixed Assets", f"ETB {asset_val:,.2f}"],
    ]
    _draw_pdf_table(pdf, ["Balance Sheet Metric", "Amount (ETB)"], bal_rows, font_size=7.5, col_widths=[130, 60])
    _draw_total_banner(pdf, "Net Operating Profit", net_p)
    return bytes(pdf.output())


def generate_treasury_pdf(period_label, summary_rows, ledger_df):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, "3-Account Treasury & Co-Owner Balance Statement", f"Period: {period_label}")
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)

    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "Account Balances Breakdown (Company vs. Owner 1 vs. Owner 2)")
    pdf.ln(7)

    headers = ["Account Name", "Open/Capital", "Sales In", "Purchases Out", "Expenses Out", "Net Balance (ETB)"]
    _draw_pdf_table(pdf, headers, summary_rows, font_size=6.5, col_widths=[36, 30, 30, 30, 30, 34])

    pdf.ln(6)
    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "Opening Balances, Capital & Inter-Account Transfers")
    pdf.ln(7)

    l_rows = []
    if not ledger_df.empty:
        for _, r in ledger_df.head(40).iterrows():
            l_rows.append([
                str(r.get("Date_EC", r.get("Date", ""))),
                str(r.get("Account", "")),
                str(r.get("Type", "")),
                str(r.get("Category", "")),
                f"{clean_num(r.get('Amount', 0)):,.2f}",
                str(r.get("Notes", ""))
            ])
    _draw_pdf_table(pdf, ["Date (EC)", "Account", "Type", "Category", "Amount", "Notes"], l_rows, font_size=6.0, col_widths=[28, 32, 20, 30, 26, 54])

    total_cash = sum(clean_num(r[-1]) for r in summary_rows if r[0] != "TOTAL ALL 3 ACCOUNTS")
    _draw_total_banner(pdf, "Combined Cash Position", total_cash)
    return bytes(pdf.output())


def generate_stock_audit_pdf(period_label, in_qty, out_qty, clo_qty, clo_val, per_item_df, sig_sk, sig_mgr):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, "Showroom & Warehouse Stock Audit Sheet", f"Period: {period_label}")
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)

    _draw_total_banner(pdf, "Total Inventory Valuation", clo_val)
    pdf.ln(6)
    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, f"Total Stock In: {in_qty:,.0f}  |  Total Sold: {out_qty:,.0f}  |  On Hand: {clo_qty:,.0f}")
    pdf.ln(7)

    headers = ["SKU", "Item Name", "Category", "In", "Out", "Avail", "Price", "Total (ETB)", "Status"]
    rows = []
    if not per_item_df.empty:
        for _, r in per_item_df.iterrows():
            rows.append([
                str(r.get("ITEM CODE", "")), str(r.get("ITEM NAME", "")), str(r.get("CATEGORY", "")),
                f"{clean_num(r.get('STOCK IN', 0)):,.0f}", f"{clean_num(r.get('STOCK OUT', 0)):,.0f}",
                f"{clean_num(r.get('STOCK AVAILABLE', 0)):,.0f}", f"{clean_num(r.get('price', 0)):,.2f}",
                f"{clean_num(r.get('total price', 0)):,.2f}", str(r.get("STATUS", ""))
            ])
    _draw_pdf_table(pdf, headers, rows, font_size=5.8, col_widths=[18, 42, 24, 14, 14, 16, 20, 22, 20])

    pdf.ln(14)
    sig_y = pdf.get_y()
    if sig_y > pdf.h - 35:
        pdf.add_page()
        sig_y = pdf.get_y() + 8
    pdf.set_font(f_name, "", 8.0)
    pdf.set_xy(15, sig_y)
    pdf.cell(80, 5, f"Store Keeper: {sig_sk}")
    pdf.set_xy(15, sig_y + 8)
    pdf.cell(80, 5, "Signature: ______________________")
    pdf.set_xy(110, sig_y)
    pdf.cell(80, 5, f"Audited By: {sig_mgr}")
    pdf.set_xy(110, sig_y + 8)
    pdf.cell(80, 5, "Signature: ______________________")
    return bytes(pdf.output())


def generate_sales_ledger_pdf(period_label, df_sales):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, "Customer Sales & Revenue Report", f"Period: {period_label}")
    rows = []
    tot_rev = 0.0
    if not df_sales.empty:
        for _, r in df_sales.iterrows():
            amt = clean_num(r.get("TOTAL PRICE", 0))
            tot_rev += amt
            rows.append([
                str(r.get("Date_EC", "")),
                str(r.get("customer name ab", "")),
                str(r.get("ITEM NAME", "")),
                f"{clean_num(r.get('STOCK OUT', 0)):,.0f}",
                f"{clean_num(r.get('PRICE', 0)):,.2f}",
                f"{amt:,.2f}",
                str(r.get("Account", ""))
            ])
    _draw_pdf_table(pdf, ["Date (EC)", "Customer", "Item", "Qty", "Price", "Total (ETB)", "Account"], rows, font_size=6.0, col_widths=[26, 36, 40, 14, 22, 26, 26])
    _draw_total_banner(pdf, "Total Sales Revenue", tot_rev)
    return bytes(pdf.output())


def generate_supplier_credit_pdf(period_label, summary_df, ledger_df):
    pdf = _init_pdf()
    pdf.add_page()
    _draw_pdf_header(pdf, "Supplier Credit & Payables Statement", f"Period: {period_label}")
    f_name = pdf.font_name
    CHARCOAL = (32, 35, 39)

    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "1. Supplier Credit Balance Summary")
    pdf.ln(7)
    s_rows = []
    tot_owed = 0.0
    if not summary_df.empty:
        for _, r in summary_df.iterrows():
            bal = clean_num(r.get("Balance Owed (ETB)", 0))
            tot_owed += bal
            s_rows.append([
                str(r.get("Supplier", "")),
                f"{clean_num(r.get('Opening Balance', 0)):,.2f}",
                f"{clean_num(r.get('Credit Purchases', 0)):,.2f}",
                f"{clean_num(r.get('Payments Made', 0)):,.2f}",
                f"{bal:,.2f}"
            ])
    _draw_pdf_table(pdf, ["Supplier", "Opening Bal", "Credit Purchases", "Payments Made", "Balance Owed (ETB)"], s_rows, font_size=6.5, col_widths=[48, 34, 36, 36, 36])

    pdf.ln(6)
    pdf.set_font(f_name, "B", 8.5)
    pdf.set_text_color(*CHARCOAL)
    pdf.cell(0, 7, "2. Credit & Repayment Transaction History")
    pdf.ln(7)
    l_rows = []
    if not ledger_df.empty:
        for _, r in ledger_df.head(50).iterrows():
            l_rows.append([
                str(r.get("Date_EC", "")),
                str(r.get("Supplier_Name", "")),
                str(r.get("Tx_Type", "")),
                str(r.get("Ref_No", "")),
                f"{clean_num(r.get('Amount', 0)):,.2f}",
                str(r.get("Account", ""))
            ])
    _draw_pdf_table(pdf, ["Date (EC)", "Supplier", "Type", "Ref", "Amount (ETB)", "Account"], l_rows, font_size=6.0, col_widths=[26, 44, 32, 26, 30, 32])
    _draw_total_banner(pdf, "Total Net Supplier Payables", tot_owed)
    return bytes(pdf.output())


# --- AUTHENTICATION ---
def authenticate():
    if "user" in st.session_state:
        return True

    logo_b64 = get_logo_b64("dark_ui")
    logo_html = f'<img src="data:image/png;base64,{logo_b64}" style="height:48px; width:auto; object-fit:contain;">' if logo_b64 else '<span style="font-size:28px;">🛋️</span>'

    st.markdown(f"""
        <div class="brand-header" style="max-width: 520px; margin: 30px auto;">
            <div class="brand-left">
                {logo_html}
                <div>
                    <div class="brand-title">eleganza <span style="font-size:12px; letter-spacing:3px; color:{CASHMERE_HEX};">HOMES</span></div>
                    <div class="brand-sub">Evolved Elegance • Merchandising ERP</div>
                </div>
            </div>
        </div>
    """, unsafe_allow_html=True)

    users_secrets = st.secrets.get("users", None)
    col_sp1, col_form, col_sp2 = st.columns([1, 1.4, 1])
    with col_form:
        if not users_secrets:
            pwd = st.text_input("Master Access Password", type="password")
            if st.button("Sign In", type="primary", use_container_width=True):
                if pwd == st.secrets.get("app_password", "ELEGANZA2026"):
                    st.session_state.user = {"username": "manager", "name": "General Manager", "role": "manager"}
                    st.rerun()
                else:
                    st.error("❌ Incorrect password")
            return False

        user_options = {f"{udata.get('name', uname)} ({udata.get('role', 'viewer').title()})": uname for uname, udata in users_secrets.items()}
        with st.form("login_form"):
            selected_display = st.selectbox("Select User Profile:", list(user_options.keys()))
            password = st.text_input("Password", type="password")
            if st.form_submit_button("🔐 Sign In to Eleganza ERP", type="primary", use_container_width=True):
                uname = user_options[selected_display]
                udata = users_secrets[uname]
                if udata.get("password", "") == password:
                    st.session_state.user = {"username": uname, "name": udata.get("name", uname), "role": udata.get("role", "viewer")}
                    st.rerun()
                else:
                    st.error("❌ Invalid password for this profile.")
    return False


# --- STYLERS ---
def style_stock_status(val):
    s = str(val).strip().lower()
    if "out of stock" in s:
        return "color: #EF4444; font-weight: bold;"
    if "minimum" in s:
        return "color: #F59E0B; font-weight: bold;"
    return "color: #10B981; font-weight: bold;"


def clear_all_erp_caches():
    st.cache_data.clear()
    st.session_state["erp_cache_bust"] = st.session_state.get("erp_cache_bust", 0) + 1


# =====================================================================
# MAIN APPLICATION
# =====================================================================
if authenticate():
    user = st.session_state.user
    role = str(user.get("role", "")).strip().lower()
    user_name = user.get("name", user.get("username", "Guest"))

    if "custom_catalog_imgs" not in st.session_state:
        st.session_state.custom_catalog_imgs = {}
    if "erp_cache_bust" not in st.session_state:
        st.session_state["erp_cache_bust"] = 0

    today_greg = datetime.date.today()
    eth_today = _kenat_to_ethiopian(today_greg)
    curr_eth_y, curr_eth_m, curr_eth_d = eth_today["year"], eth_today["month"], eth_today["day"]
    eth_today_str = f"{ETH_MONTHS[curr_eth_m-1]} {curr_eth_d}, {curr_eth_y} EC"
    greg_today_str = today_greg.strftime("%b %d, %Y")

    logo_b64_ui = get_logo_b64("dark_ui")
    header_logo_html = f'<img src="data:image/png;base64,{logo_b64_ui}" style="height:48px; width:auto; object-fit:contain;">' if logo_b64_ui else '<span style="font-size:28px;">🛋️</span>'

    st.markdown(f"""
        <div class="brand-header">
            <div class="brand-left">
                {header_logo_html}
                <div>
                    <div class="brand-title">eleganza <span style="font-size:12px; letter-spacing:3px; color:{CASHMERE_HEX}; font-weight:600;">HOMES</span></div>
                    <div class="brand-sub">Evolved Elegance • Furniture & Home Accessories ERP • Ethiopia</div>
                </div>
            </div>
            <div class="brand-date-pill">
                📅 {eth_today_str}<br>
                <span style="font-size:10px; color:{STONE_HEX};">GC: {greg_today_str} • eleganza.com</span>
            </div>
        </div>
    """, unsafe_allow_html=True)

    # --- SIDEBAR ---
    with st.sidebar:
        if logo_b64_ui:
            st.markdown(f"""
                <div style="text-align:center; padding: 8px 0 12px 0;">
                    <img src="data:image/png;base64,{logo_b64_ui}" style="width:145px; height:auto; object-fit:contain;">
                </div>
            """, unsafe_allow_html=True)
        st.markdown(f'<div class="user-badge">👤 {user_name}<br><span style="font-size:10.5px; color:{STONE_HEX};">{role.upper()} ACCESS</span></div>', unsafe_allow_html=True)
        col_sb1, col_sb2 = st.columns(2)
        if col_sb1.button("🔄 Sync", use_container_width=True):
            clear_all_erp_caches()
            st.rerun()
        if col_sb2.button("🚪 Logout", use_container_width=True):
            del st.session_state.user
            st.rerun()

        st.divider()
        st.markdown("### 📅 Ethiopian Calendar Filter")
        cal_mode = st.radio(
            "Reporting Period (EC):",
            ["All Time", "This Month (EC)", "Last Month (EC)", "This Fiscal Year (Hamle–Sene)", "Custom Range (EC)"]
        )

        if cal_mode == "This Month (EC)":
            start_date = get_greg_from_eth(curr_eth_y, curr_eth_m, 1)
            end_date = pd.to_datetime(today_greg)
            period_label = f"{ETH_MONTHS[curr_eth_m-1]} {curr_eth_y} EC"
        elif cal_mode == "Last Month (EC)":
            py, pm = (curr_eth_y - 1, 13) if curr_eth_m == 1 else (curr_eth_y, curr_eth_m - 1)
            start_date = get_greg_from_eth(py, pm, 1)
            end_date = get_greg_from_eth(curr_eth_y, curr_eth_m, 1) - datetime.timedelta(days=1)
            period_label = f"{ETH_MONTHS[pm-1]} {py} EC"
        elif cal_mode == "This Fiscal Year (Hamle–Sene)":
            fy_start_y = curr_eth_y if curr_eth_m >= 11 else curr_eth_y - 1
            start_date = get_greg_from_eth(fy_start_y, 11, 1)
            end_date = pd.to_datetime(today_greg)
            period_label = f"EFY {fy_start_y}/{fy_start_y+1} (Hamle 1 – Today)"
        elif cal_mode == "Custom Range (EC)":
            yr_choices = list(range(curr_eth_y - 4, curr_eth_y + 2))
            def_yr_idx = yr_choices.index(curr_eth_y) if curr_eth_y in yr_choices else len(yr_choices) - 1
            st.caption("From (Ethiopian Date):")
            c1, c2, c3 = st.columns(3)
            sy = c1.selectbox("Yr", yr_choices, index=def_yr_idx, key="sy")
            sm = c2.selectbox("Mo", range(1, 14), index=curr_eth_m - 1, format_func=lambda x: ETH_MONTHS[x-1][:3], key="sm")
            sd_max = max_eth_day(sy, sm)
            sd = c3.selectbox("Day", range(1, sd_max + 1), index=0, key="sd")
            st.caption("To (Ethiopian Date):")
            c4, c5, c6 = st.columns(3)
            ey = c4.selectbox("Yr", yr_choices, index=def_yr_idx, key="ey")
            em = c5.selectbox("Mo", range(1, 14), index=curr_eth_m - 1, format_func=lambda x: ETH_MONTHS[x-1][:3], key="em")
            ed_max = max_eth_day(ey, em)
            ed = c6.selectbox("Day", range(1, ed_max + 1), index=min(curr_eth_d - 1, ed_max - 1), key="ed")
            start_date = get_greg_from_eth(sy, sm, sd)
            end_date = get_greg_from_eth(ey, em, ed)
            period_label = f"{sd}/{sm}/{sy} – {ed}/{em}/{ey} EC"
        else:
            start_date = pd.to_datetime("2000-01-01")
            end_date = pd.to_datetime("2100-01-01")
            period_label = "All Time (EC)"

        if pd.isna(start_date):
            start_date = pd.to_datetime("2000-01-01")
        if pd.isna(end_date):
            end_date = pd.to_datetime("2100-01-01")
        st.info(f"Active Filter: **{period_label}**")

        with st.expander("🔄 EC ↔ GC Date Converter"):
            conv_g = st.date_input("Pick Gregorian Date:", value=today_greg)
            st.success(f"**EC:** {to_ethiopian(conv_g)}")

    # --- LOAD GOOGLE SHEETS DATA ---
    @st.cache_data(ttl=60)
    def load_all_erp_data(_bust: int = 0):
        creds = get_google_creds()
        client = gspread.authorize(creds)
        sheet = client.open_by_url(get_sheet_url())
        return {
            "Stock_Mgmt": get_eleganza_tab(sheet, "Stock Management", "ITEM CODE"),
            "Stock_In": get_eleganza_tab(sheet, "STOCK IN", "ITEM NAME"),
            "Stock_Out": get_eleganza_tab(sheet, "Stock OUT", "ITEM NUMBER"),
            "Suppliers": get_eleganza_tab(sheet, "suppliers information", "Name"),
            "Costs": get_eleganza_tab(sheet, "cost", "DATE"),
            "Cash": get_eleganza_tab(sheet, "Cash_Accounts", "Date"),
            "Assets": get_eleganza_tab(sheet, "ASSET VALUE", "Materials"),
            "Office_Assets": get_eleganza_tab(sheet, "OFFICE ASSET", "ITEM"),
            "Sup_Credit": get_eleganza_tab(sheet, SUP_CREDIT_SHEET, "Tx_ID"),
            "Showroom_Req": get_eleganza_tab(sheet, SHOWROOM_REQ_SHEET, "SR_ID"),
            "Opening_Bal": get_eleganza_tab(sheet, OPENING_BAL_SHEET, "Entry_Type"),
        }

    data = load_all_erp_data(st.session_state["erp_cache_bust"])
    df_mgmt = data["Stock_Mgmt"]
    df_in = data["Stock_In"]
    df_out = data["Stock_Out"]
    df_sup = data["Suppliers"]
    df_cost = data["Costs"]
    df_cash = data["Cash"]
    df_assets = data["Assets"]
    df_office = data["Office_Assets"]
    df_sup_cred = data["Sup_Credit"]
    df_sr = data["Showroom_Req"]
    df_opening_bal = data["Opening_Bal"]

    # --- CLEAN & PARSE DATAFRAMES ---
    if not df_mgmt.empty:
        for c in ["MIN STOCK", "STOCK IN", "STOCK OUT", "STOCK AVAILABLE", "price", "total price"]:
            if c in df_mgmt.columns:
                df_mgmt[c] = df_mgmt[c].apply(clean_num)
        df_mgmt = df_mgmt[df_mgmt["ITEM CODE"].notna() & (df_mgmt["ITEM CODE"].astype(str).str.strip() != "")]

    if not df_in.empty:
        df_in["Parsed_Date"] = df_in["DATE"].apply(parse_smart_eth_or_greg_date) if "DATE" in df_in.columns else pd.NaT
        df_in["Date_EC"] = df_in["Parsed_Date"].apply(to_ethiopian_short)
        for c in ["STOCK IN", "PRICE", "credit price", "TOTAL PRICE", "total credit price"]:
            if c in df_in.columns:
                df_in[c] = df_in[c].apply(clean_num)
        df_in = df_in[df_in["STOCK IN"] > 0]

    if not df_out.empty:
        d_col = "DATE" if "DATE" in df_out.columns else ("date" if "date" in df_out.columns else None)
        df_out["Parsed_Date"] = df_out[d_col].apply(parse_smart_eth_or_greg_date) if d_col else pd.NaT
        df_out["Date_EC"] = df_out["Parsed_Date"].apply(to_ethiopian_short)
        for c in ["STOCK OUT", "PRICE", "TOTAL PRICE"]:
            if c in df_out.columns:
                df_out[c] = df_out[c].apply(clean_num)
        df_out = df_out[df_out["STOCK OUT"] > 0]

    if not df_cost.empty:
        df_cost["Parsed_Date"] = df_cost["DATE"].apply(parse_smart_eth_or_greg_date) if "DATE" in df_cost.columns else pd.NaT
        df_cost["Date_EC"] = df_cost["Parsed_Date"].apply(to_ethiopian_short)
        if "amount" in df_cost.columns:
            df_cost["amount"] = df_cost["amount"].apply(clean_num)
        df_cost = df_cost[df_cost["amount"] > 0]

    if not df_cash.empty:
        df_cash["Parsed_Date"] = df_cash["Date"].apply(parse_smart_eth_or_greg_date) if "Date" in df_cash.columns else pd.NaT
        df_cash["Date_EC"] = df_cash["Parsed_Date"].apply(to_ethiopian_short)
        if "Amount" in df_cash.columns:
            df_cash["Amount"] = df_cash["Amount"].apply(clean_num)
        df_cash = df_cash[df_cash["Amount"] > 0]

    if not df_sup_cred.empty:
        df_sup_cred["Parsed_Date"] = df_sup_cred["Date_EC"].apply(parse_smart_eth_or_greg_date) if "Date_EC" in df_sup_cred.columns else pd.NaT
        if "Amount" in df_sup_cred.columns:
            df_sup_cred["Amount"] = df_sup_cred["Amount"].apply(clean_num)

    def filter_by_ec_range(df):
        if df.empty or "Parsed_Date" not in df.columns:
            return df
        return df[(df["Parsed_Date"].isna()) | ((df["Parsed_Date"] >= start_date) & (df["Parsed_Date"] <= end_date))].copy()

    df_in_filt = filter_by_ec_range(df_in)
    df_out_filt = filter_by_ec_range(df_out)
    df_cost_filt = filter_by_ec_range(df_cost)
    df_cash_filt = filter_by_ec_range(df_cash)

    # Unit Cost Map for COGS & Gross Profit
    unit_cost_map = {}
    if not df_mgmt.empty and "ITEM CODE" in df_mgmt.columns and "price" in df_mgmt.columns:
        for _, r in df_mgmt.iterrows():
            sku_k = str(r.get("ITEM CODE", "")).strip().upper()
            p_m = clean_num(r.get("price", 0))
            if sku_k and p_m > 0:
                unit_cost_map[sku_k] = p_m

    if not df_in.empty:
        for _, r in df_in.iterrows():
            p = clean_num(r.get("PRICE", 0)) or clean_num(r.get("credit price", 0))
            if p <= 0 and clean_num(r.get("STOCK IN", 0)) > 0:
                tot_in = clean_num(r.get("TOTAL PRICE", 0)) or clean_num(r.get("total credit price", 0))
                if tot_in > 0:
                    p = tot_in / clean_num(r.get("STOCK IN", 1))
            if p > 0:
                sku_in = str(r.get("ITEM NUMBER", "")).strip().upper()
                name_in = str(r.get("ITEM NAME", "")).strip().upper()
                if sku_in:
                    unit_cost_map[sku_in] = p
                if name_in:
                    unit_cost_map[name_in] = p

    if not df_out_filt.empty:
        df_out_filt["Code_Clean"] = df_out_filt["ITEM NUMBER"].astype(str).str.strip().str.upper()
        df_out_filt["Name_Clean"] = df_out_filt["ITEM NAME"].astype(str).str.strip().str.upper() if "ITEM NAME" in df_out_filt.columns else ""
        df_out_filt["Est_Unit_Cost"] = (
            df_out_filt["Code_Clean"].map(unit_cost_map)
            .fillna(df_out_filt["Name_Clean"].map(unit_cost_map))
            .fillna(0)
        )
        df_out_filt["Est_COGS"] = df_out_filt["STOCK OUT"] * df_out_filt["Est_Unit_Cost"]
        df_out_filt["Gross_Profit"] = df_out_filt["TOTAL PRICE"] - df_out_filt["Est_COGS"]

    # Compute Supplier Credit Balances (normalized names)
    supplier_names_all = set()
    if not df_sup.empty and "Name" in df_sup.columns:
        supplier_names_all.update(df_sup["Name"].dropna().astype(str).str.strip().tolist())
    if not df_in.empty and "suppliers" in df_in.columns:
        supplier_names_all.update(df_in["suppliers"].dropna().astype(str).str.strip().tolist())
    if not df_sup_cred.empty and "Supplier_Name" in df_sup_cred.columns:
        supplier_names_all.update(df_sup_cred["Supplier_Name"].dropna().astype(str).str.strip().tolist())
    supplier_names_all = sorted([s for s in supplier_names_all if s])

    sup_credit_rows = []
    tot_sup_payable_all = 0.0
    sc_norm = df_sup_cred.copy() if not df_sup_cred.empty else pd.DataFrame()
    if not sc_norm.empty:
        sc_norm["Sup_Clean"] = sc_norm["Supplier_Name"].astype(str).str.strip().str.lower()
        sc_norm["Tx_Clean"] = sc_norm["Tx_Type"].astype(str).str.strip().str.lower()
        sc_norm["Acc_Clean"] = sc_norm["Account"].astype(str).str.strip().str.lower() if "Account" in sc_norm.columns else ""

    in_norm = df_in.copy() if not df_in.empty else pd.DataFrame()
    if not in_norm.empty and "suppliers" in in_norm.columns:
        in_norm["Sup_Clean"] = in_norm["suppliers"].astype(str).str.strip().str.lower()

    for sname in supplier_names_all:
        sk = sname.strip().lower()
        op_bal = sc_norm[(sc_norm["Sup_Clean"] == sk) & (sc_norm["Tx_Clean"] == "opening balance")]["Amount"].sum() if not sc_norm.empty else 0.0
        cred_in_sheet = in_norm[in_norm["Sup_Clean"] == sk]["total credit price"].sum() if (not in_norm.empty and "Sup_Clean" in in_norm.columns and "total credit price" in in_norm.columns) else 0.0
        cred_manual = sc_norm[(sc_norm["Sup_Clean"] == sk) & (sc_norm["Tx_Clean"] == "credit purchase")]["Amount"].sum() if not sc_norm.empty else 0.0
        paid_back = sc_norm[(sc_norm["Sup_Clean"] == sk) & (sc_norm["Tx_Clean"] == "payment made")]["Amount"].sum() if not sc_norm.empty else 0.0
        net_owed = op_bal + cred_in_sheet + cred_manual - paid_back
        tot_sup_payable_all += net_owed
        sup_credit_rows.append({
            "Supplier": sname,
            "Opening Balance": op_bal,
            "Credit Purchases": cred_in_sheet + cred_manual,
            "Payments Made": paid_back,
            "Balance Owed (ETB)": net_owed
        })
    df_sup_credit_summary = pd.DataFrame(sup_credit_rows)

    # Compute 3-Account Live Treasury Balances
    treasury_summary = []
    tot_cap_net, tot_sales_in, tot_purch_out, tot_exp_out, tot_net_cash = 0.0, 0.0, 0.0, 0.0, 0.0
    for acc in ACCOUNTS:
        ak = acc.strip().lower()
        c_in = df_cash_filt[(df_cash_filt["Account"].astype(str).str.strip().str.lower() == ak) & (df_cash_filt["Type"].astype(str).str.strip() == "Cash In")]["Amount"].sum() if not df_cash_filt.empty else 0.0
        c_out = df_cash_filt[(df_cash_filt["Account"].astype(str).str.strip().str.lower() == ak) & (df_cash_filt["Type"].astype(str).str.strip() == "Cash Out")]["Amount"].sum() if not df_cash_filt.empty else 0.0
        cap_net = c_in - c_out

        s_in = df_out_filt[df_out_filt["Account"].astype(str).str.strip().str.lower() == ak]["TOTAL PRICE"].sum() if not df_out_filt.empty and "Account" in df_out_filt.columns else 0.0
        p_out = df_in_filt[df_in_filt["Account"].astype(str).str.strip().str.lower() == ak]["TOTAL PRICE"].sum() if not df_in_filt.empty and "Account" in df_in_filt.columns else 0.0
        sup_paid_acc = sc_norm[(sc_norm["Acc_Clean"] == ak) & (sc_norm["Tx_Clean"] == "payment made")]["Amount"].sum() if not sc_norm.empty else 0.0
        e_out = df_cost_filt[df_cost_filt["Account"].astype(str).str.strip().str.lower() == ak]["amount"].sum() if not df_cost_filt.empty and "Account" in df_cost_filt.columns else 0.0

        total_out_purch = p_out + sup_paid_acc
        net_b = cap_net + s_in - total_out_purch - e_out

        tot_cap_net += cap_net
        tot_sales_in += s_in
        tot_purch_out += total_out_purch
        tot_exp_out += e_out
        tot_net_cash += net_b
        treasury_summary.append([acc, f"{cap_net:,.2f}", f"{s_in:,.2f}", f"{total_out_purch:,.2f}", f"{e_out:,.2f}", f"{net_b:,.2f}"])

    treasury_summary.append(["TOTAL ALL 3 ACCOUNTS", f"{tot_cap_net:,.2f}", f"{tot_sales_in:,.2f}", f"{tot_purch_out:,.2f}", f"{tot_exp_out:,.2f}", f"{tot_net_cash:,.2f}"])

    # =====================================================================
    # STRICT ROLE-BASED NAVIGATION TABS
    # =====================================================================
    ALL_TABS = [
        ("exec", "📊 Exec Summary"),
        ("setup", "⚙️ Opening Balances & Setup"),
        ("catalog", "🛋️ Product Catalog"),
        ("proforma", "📑 Proforma Maker"),
        ("sales", "🛒 Showroom Sales"),
        ("sr_request", "🏪 Showroom Stock Request"),
        ("sk_queue", "📦 Store Keeper Dispatch & Restock"),
        ("inv", "📋 Inventory Control"),
        ("sup_credit", "💳 Supplier Credit & Payables"),
        ("treasury", "🏦 3-Account Cash"),
        ("import_calc", "🚢 Landed & Overhead Pricing"),
        ("stock_in", "📥 Purchases (Stock In)"),
        ("expenses", "💸 Operating Expenses"),
        ("pdf_hub", "📄 PDF Report Center"),
        ("purch", "✅ Purchaser & Approver")
    ]

    if role in ("manager", "admin"):
        allowed_keys = [k for k, _ in ALL_TABS]
    elif role in ("sales", "salesperson", "showroom"):
        allowed_keys = ["catalog", "proforma", "sales", "sr_request"]
    elif role in ("storekeeper", "store_keeper", "stockkeeper", "stock_keeper", "maker"):
        allowed_keys = ["sk_queue", "inv", "catalog", "pdf_hub"]
    elif role == "purchaser":
        allowed_keys = ["purch", "stock_in", "sup_credit", "catalog"]
    elif role == "approver":
        allowed_keys = ["purch", "treasury", "sup_credit", "proforma", "pdf_hub", "catalog"]
    else:
        allowed_keys = ["catalog", "proforma", "sr_request"]

    visible = [(k, l) for k, l in ALL_TABS if k in allowed_keys]
    tabs_objs = st.tabs([l for _, l in visible])
    tab_map = {k: t for (k, _), t in zip(visible, tabs_objs)}

    # =====================================================================
    # TAB 1: EXECUTIVE SUMMARY
    # =====================================================================
    if "exec" in tab_map:
        with tab_map["exec"]:
            rev = df_out_filt["TOTAL PRICE"].sum() if not df_out_filt.empty else 0.0
            cogs = df_out_filt["Est_COGS"].sum() if not df_out_filt.empty and "Est_COGS" in df_out_filt.columns else 0.0
            gross_p = rev - cogs
            opex = df_cost_filt["amount"].sum() if not df_cost_filt.empty else 0.0
            net_p = gross_p - opex
            stock_val = df_mgmt["total price"].sum() if not df_mgmt.empty else 0.0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Sales Revenue", f"ETB {rev:,.2f}")
            k2.metric("Gross Profit", f"ETB {gross_p:,.2f}")
            k3.metric("Operating Expenses", f"ETB {opex:,.2f}")
            k4.metric("Net Operating Profit", f"ETB {net_p:,.2f}")

            k5, k6, k7, k8 = st.columns(4)
            k5.metric("Combined Cash (3 Accts)", f"ETB {tot_net_cash:,.2f}")
            k6.metric("Showroom & Stock Value", f"ETB {stock_val:,.2f}")
            k7.metric("Supplier Credit Owed", f"ETB {tot_sup_payable_all:,.2f}")
            low_cnt = len(df_mgmt[df_mgmt["STOCK AVAILABLE"] <= df_mgmt["MIN STOCK"]]) if not df_mgmt.empty and "MIN STOCK" in df_mgmt.columns else 0
            k8.metric("Low / Out of Stock", f"{low_cnt} SKUs")

            st.divider()
            c_left, c_right = st.columns(2)
            with c_left:
                st.subheader("📈 Monthly Revenue vs. Profit (Ethiopian Calendar)")
                if not df_out_filt.empty and df_out_filt["Parsed_Date"].notna().any():
                    df_t = df_out_filt.dropna(subset=["Parsed_Date"]).copy()
                    df_t["EY"] = df_t["Parsed_Date"].apply(lambda x: _kenat_to_ethiopian(x)["year"])
                    df_t["EM"] = df_t["Parsed_Date"].apply(lambda x: _kenat_to_ethiopian(x)["month"])
                    tr = df_t.groupby(["EY", "EM"]).agg({"TOTAL PRICE": "sum", "Gross_Profit": "sum"}).reset_index()
                    tr["Month"] = tr.apply(lambda r: get_eth_month_label(r["EY"], r["EM"]), axis=1)
                    fig = go.Figure()
                    fig.add_trace(go.Bar(
                        x=tr["Month"], y=tr["TOTAL PRICE"], name="Revenue (ETB)",
                        marker_color="#FFFFFF", marker_line_width=0
                    ))
                    fig.add_trace(go.Scatter(
                        x=tr["Month"], y=tr["Gross_Profit"], name="Gross Profit (ETB)",
                        mode="lines+markers", line=dict(color="#10B981", width=3),
                        marker=dict(size=8, color="#10B981")
                    ))
                    fig.update_layout(
                        template="plotly_dark",
                        paper_bgcolor=CARD_BLACK,
                        plot_bgcolor=CARD_BLACK,
                        xaxis=dict(showgrid=False, color="#A3A3A3"),
                        yaxis=dict(gridcolor="#1F1F1F", color="#A3A3A3"),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                        height=350,
                        margin=dict(l=20, r=20, t=40, b=20)
                    )
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("Add dated sales entries in Stock OUT to view Ethiopian monthly trends.")

            with c_right:
                st.subheader("🏦 Cash Position Across 3 Accounts")
                acc_names = [r[0] for r in treasury_summary[:-1]]
                acc_vals = [clean_num(r[-1]) for r in treasury_summary[:-1]]
                fig_pie = px.pie(
                    names=acc_names,
                    values=[max(0, v) for v in acc_vals],
                    hole=0.52,
                    color_discrete_sequence=["#FFFFFF", "#10B981", "#38BDF8"]
                )
                fig_pie.update_traces(
                    textinfo="percent+label",
                    marker=dict(line=dict(color=CARD_BLACK, width=3))
                )
                fig_pie.update_layout(
                    template="plotly_dark",
                    paper_bgcolor=CARD_BLACK,
                    plot_bgcolor=CARD_BLACK,
                    legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
                    height=350,
                    margin=dict(l=20, r=20, t=30, b=30)
                )
                st.plotly_chart(fig_pie, use_container_width=True)

    # =====================================================================
    # TAB 2: OPENING BALANCES (GOOGLE SHEET SYNCED + LOCKED BY DEFAULT) & LOGO
    # =====================================================================
    if "setup" in tab_map:
        with tab_map["setup"]:
            st.subheader("⚙️ Opening Balances (Google Sheet Synced) & Brand Setup")
            st.caption("All opening balances are stored in a dedicated **`Opening_Balances`** Google Sheet tab and locked by default to prevent accidental edits.")

            existing_cash_ops = {"Company Account": 0.0, "SAMI": 0.0, "JO": 0.0}
            if not df_cash.empty:
                op_cash_df = df_cash[df_cash["Category"].astype(str).str.strip().str.lower() == "opening balance"]
                for acc_k in ACCOUNTS:
                    sub_a = op_cash_df[op_cash_df["Account"].astype(str).str.strip().str.lower() == acc_k.lower()]
                    if not sub_a.empty:
                        existing_cash_ops[acc_k] = float(sub_a["Amount"].sum())

            has_cash_opening = any(v > 0 for v in existing_cash_ops.values())
            if "unlock_cash_opening" not in st.session_state:
                st.session_state.unlock_cash_opening = False
            if "unlock_stock_opening" not in st.session_state:
                st.session_state.unlock_stock_opening = False

            s_tab1, s_tab2, s_tab3, s_tab4 = st.tabs([
                "🏦 1. Cash Opening Balances",
                "📦 2. Stock Opening Balances",
                "📋 3. Google Sheet Opening Ledger",
                "🎨 4. Brand Logo"
            ])

            with s_tab1:
                if has_cash_opening and not st.session_state.unlock_cash_opening:
                    st.markdown(f"""
                        <div class="lock-banner">
                            <span style="color:{SAGE_HEX}; font-weight:700; font-size:13px;">🔒 LOCKED — Initial Cash Opening Balances Recorded in Google Sheets</span><br>
                            <span style="color:{STONE_HEX}; font-size:11.5px;">These starting balances are locked from accidental edits. Click <b>Unlock to Edit</b> below only if an authorized manager needs to correct them.</span>
                        </div>
                    """, unsafe_allow_html=True)

                    lk1, lk2, lk3 = st.columns(3)
                    lk1.metric("Company Account Opening", f"ETB {existing_cash_ops['Company Account']:,.2f}", "Locked")
                    lk2.metric("SAMI Account Opening", f"ETB {existing_cash_ops['SAMI']:,.2f}", "Locked")
                    lk3.metric("JO Account Opening", f"ETB {existing_cash_ops['JO']:,.2f}", "Locked")

                    if st.button("🔓 Unlock Cash Opening Balances for Correction", key="btn_unlock_cash"):
                        st.session_state.unlock_cash_opening = True
                        st.rerun()
                else:
                    if has_cash_opening:
                        st.warning("⚠️ Edit Mode Unlocked — Saving will overwrite the existing Opening Balance rows in `Opening_Balances` and `Cash_Accounts` (no duplicates created).")
                    else:
                        st.info("Enter your starting cash balances once. After saving, they will automatically lock.")

                    with st.form("opening_cash_form"):
                        oc1, oc2, oc3 = st.columns(3)
                        op_comp = oc1.number_input("Company Account Opening (ETB):", min_value=0.0, value=float(existing_cash_ops["Company Account"]), step=1000.0)
                        op_sami = oc2.number_input("SAMI Account Opening (ETB):", min_value=0.0, value=float(existing_cash_ops["SAMI"]), step=1000.0)
                        op_jo = oc3.number_input("JO Account Opening (ETB):", min_value=0.0, value=float(existing_cash_ops["JO"]), step=1000.0)
                        op_date_g = st.date_input("Effective Date (GC):", value=today_greg)
                        op_note = st.text_input("Reference Note:", value="Initial System Opening Balance")

                        c_save, c_cancel = st.columns([2, 1])
                        submitted_cash = c_save.form_submit_button("💾 Save & Lock Cash Opening Balances", type="primary", use_container_width=True)
                        if has_cash_opening and c_cancel.form_submit_button("🔒 Cancel & Re-Lock", use_container_width=True):
                            st.session_state.unlock_cash_opening = False
                            st.rerun()

                        if submitted_cash:
                            try:
                                eth_op = to_ethiopian_short(op_date_g)
                                for acc_name, amt_val in [("Company Account", op_comp), ("SAMI", op_sami), ("JO", op_jo)]:
                                    upsert_cash_opening_row(acc_name, eth_op, amt_val, op_note)
                                    upsert_opening_balance_sheet_row(
                                        "Cash Account", acc_name, acc_name, eth_op,
                                        1.0, float(amt_val), float(amt_val), "ETB", user_name, op_note
                                    )
                                st.session_state.unlock_cash_opening = False
                                clear_all_erp_caches()
                                st.success("✅ Cash opening balances saved to Google Sheets (`Opening_Balances` & `Cash_Accounts`) and locked!")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to save opening balances: {e}")

            with s_tab2:
                st.markdown("#### Initial Warehouse & Showroom Stock Opening Balances")
                if not st.session_state.unlock_stock_opening:
                    st.markdown(f"""
                        <div class="lock-banner">
                            <span style="color:{SAGE_HEX}; font-weight:700; font-size:13px;">🔒 LOCKED — Stock Opening Balances Protected</span><br>
                            <span style="color:{STONE_HEX}; font-size:11.5px;">Stock opening entries are locked during normal daily operations so staff cannot overwrite starting inventory.</span>
                        </div>
                    """, unsafe_allow_html=True)

                    if not df_opening_bal.empty and "Entry_Type" in df_opening_bal.columns:
                        stk_ops_view = df_opening_bal[df_opening_bal["Entry_Type"].astype(str) == "Inventory SKU"]
                        if not stk_ops_view.empty:
                            st.dataframe(stk_ops_view, use_container_width=True, hide_index=True)

                    if st.button("🔓 Unlock Stock Opening Setup", key="btn_unlock_stock"):
                        st.session_state.unlock_stock_opening = True
                        st.rerun()
                else:
                    col_lk_hdr1, col_lk_hdr2 = st.columns([3, 1])
                    col_lk_hdr1.warning("⚠️ Stock Opening Setup Unlocked — Changes write directly to `Opening_Balances`, `Stock Management`, and `STOCK IN`.")
                    if col_lk_hdr2.button("🔒 Lock Stock Opening", use_container_width=True):
                        st.session_state.unlock_stock_opening = False
                        st.rerun()

                    if not df_mgmt.empty:
                        with st.form("opening_stock_existing_form"):
                            os1, os2, os3, os4 = st.columns([2.2, 1, 1.2, 1])
                            sku_list_op = df_mgmt["ITEM CODE"].astype(str).tolist()
                            sel_op_sku = os1.selectbox("Select SKU:", sku_list_op)
                            cur_r_op = df_mgmt[df_mgmt["ITEM CODE"].astype(str) == sel_op_sku].iloc[0]
                            op_qty = os2.number_input("Opening Qty:", min_value=0.0, value=max(0.0, clean_num(cur_r_op.get("STOCK AVAILABLE", 0))), step=1.0)
                            op_unit_cost = os3.number_input("Unit Cost / Price (ETB):", min_value=0.0, value=max(0.0, clean_num(cur_r_op.get("price", 0))), step=100.0)
                            op_min_stk = os4.number_input("Min Stock Alert:", min_value=0.0, value=max(1.0, clean_num(cur_r_op.get("MIN STOCK", 1))), step=1.0)

                            if st.form_submit_button("💾 Save Opening Stock to Google Sheet & Lock", type="primary"):
                                try:
                                    eth_op_s = to_ethiopian_short(today_greg)
                                    iname_op = str(cur_r_op.get("ITEM NAME", ""))
                                    status_op = "Out of Stock" if op_qty <= 0 else ("Minimum Amount" if op_qty <= op_min_stk else "Available")
                                    upd = {
                                        "ITEM CODE": sel_op_sku,
                                        "ITEM NAME": iname_op,
                                        "CATEGORY": str(cur_r_op.get("CATEGORY", "Furniture")),
                                        "Measure": str(cur_r_op.get("Measure", "Pcs")),
                                        "MIN STOCK": float(op_min_stk),
                                        "STOCK IN": float(op_qty),
                                        "STOCK OUT": 0.0,
                                        "STOCK AVAILABLE": float(op_qty),
                                        "price": float(op_unit_cost),
                                        "total price": float(op_qty * op_unit_cost),
                                        "STATUS": status_op
                                    }
                                    update_catalog_item_in_sheet(sel_op_sku, upd)
                                    upsert_opening_balance_sheet_row(
                                        "Inventory SKU", sel_op_sku, iname_op, eth_op_s,
                                        float(op_qty), float(op_unit_cost), float(op_qty * op_unit_cost),
                                        "ETB", user_name, "Opening Inventory Valuation"
                                    )
                                    ws_in = _get_sheets_global().worksheet("STOCK IN")
                                    existing_op_rows = _find_all_matching_rows(ws_in, lambda r: str(r.get("REF NO", "")).strip() == f"OP-{sel_op_sku}")
                                    if existing_op_rows:
                                        ws_in.update(f"A{existing_op_rows[0]}:M{existing_op_rows[0]}", [[
                                            f"OP-{sel_op_sku}", eth_op_s, iname_op,
                                            sel_op_sku, str(cur_r_op.get("Measure", "Pcs")), float(op_qty),
                                            float(op_unit_cost), 0.0, float(op_qty * op_unit_cost), 0.0,
                                            "Opening Stock", False, "Company Account"
                                        ]], value_input_option="USER_ENTERED")
                                    elif op_qty > 0:
                                        append_stock_in_by_header({
                                            "REF NO": f"OP-{sel_op_sku}",
                                            "DATE": eth_op_s,
                                            "ITEM NAME": iname_op,
                                            "ITEM NUMBER": sel_op_sku,
                                            "Measure": str(cur_r_op.get("Measure", "Pcs")),
                                            "STOCK IN": float(op_qty),
                                            "PRICE": float(op_unit_cost),
                                            "credit price": 0.0,
                                            "TOTAL PRICE": float(op_qty * op_unit_cost),
                                            "total credit price": 0.0,
                                            "suppliers": "Opening Stock",
                                            "is_credit": False,
                                            "Account": "Company Account"
                                        })

                                    st.session_state.unlock_stock_opening = False
                                    clear_all_erp_caches()
                                    st.success(f"✅ Opening stock for {sel_op_sku} recorded in Google Sheets and locked!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Failed to update opening stock: {e}")

            with s_tab3:
                st.markdown("#### 📋 Master `Opening_Balances` Google Sheet Tab (Audit View)")
                st.caption("Every Cash Account, Inventory SKU, and Supplier Credit opening entry is consolidated in your Google Sheet tab **`Opening_Balances`**.")
                ob_recs = _load_records_cached(OPENING_BAL_SHEET, tuple(OPENING_BAL_HEADERS), st.session_state["erp_cache_bust"])
                if ob_recs:
                    df_ob_show = pd.DataFrame(ob_recs)
                    st.dataframe(df_ob_show, use_container_width=True, hide_index=True)
                else:
                    st.info("Your `Opening_Balances` tab in Google Sheets is ready. Save your Cash, Stock, or Supplier opening balances to populate it.")

            with s_tab4:
                st.markdown("#### Eleganza Homes Brand Logo (`logo.png`)")
                st.write("Your attached **eleganza HOMES** logo is embedded and saved as **`logo.png`**. Upload a replacement anytime below:")
                up_logo = st.file_uploader("Upload Brand Logo (PNG / JPG):", type=["png", "jpg", "jpeg"])
                if up_logo is not None:
                    raw_l = up_logo.read()
                    st.session_state.uploaded_brand_logo = raw_l
                    _process_logo_cached.clear()
                    try:
                        with open("logo.png", "wb") as f_out:
                            f_out.write(raw_l)
                        st.success("✅ Logo saved to `logo.png` and applied to UI & PDF headers!")
                    except Exception:
                        st.success("✅ Logo loaded into active session!")
                    st.rerun()

    # =====================================================================
    # TAB 3: PRODUCT CATALOG
    # =====================================================================
    if "catalog" in tab_map:
        with tab_map["catalog"]:
            st.subheader("🛋️ eleganza HOMES — Handcrafted Furniture & Accessories Catalog")
            st.caption("Product photos are read from `Image_URL` in `Stock Management` (supports direct image links & Google Drive share links).")

            if role in ("manager", "admin", "storekeeper", "maker"):
                act_add, act_edit, act_del = st.tabs(["➕ Add Catalog Item", "✏️ Edit Catalog Item", "🗑️ Delete Catalog Item"])

                with act_add:
                    with st.form("add_catalog_item_form", clear_on_submit=True):
                        ac1, ac2, ac3 = st.columns(3)
                        new_sku = ac1.text_input("Item Code / SKU*:", placeholder="e.g. EL-SOFA-09")
                        new_name = ac2.text_input("Item Name*:", placeholder="e.g. Velvet Chesterfield 3-Seater")
                        new_cat = ac3.text_input("Category:", value="Living Room Furniture")

                        ac4, ac5, ac6, ac7 = st.columns(4)
                        new_meas = ac4.text_input("Measure:", value="Pcs")
                        new_qty = ac5.number_input("Opening Stock Qty:", min_value=0.0, value=1.0, step=1.0)
                        new_min = ac6.number_input("Min Stock Alert:", min_value=0.0, value=1.0, step=1.0)
                        new_price = ac7.number_input("Unit Selling Price (ETB):", min_value=0.0, value=0.0, step=100.0)

                        ac8, ac9 = st.columns([2.2, 1.3])
                        new_img_url = ac8.text_input("Image Link (`Image_URL` saved to Stock Management):", placeholder="Paste direct image URL or Google Drive share link")
                        new_img_file = ac9.file_uploader("Or Temporary Local Preview Image:", type=["png", "jpg", "jpeg", "webp"], key="add_cat_img")

                        if st.form_submit_button("💾 Add to Stock Management & Catalog", type="primary"):
                            if not new_sku.strip() or not new_name.strip():
                                st.error("Item Code / SKU and Item Name are required.")
                            elif not df_mgmt.empty and new_sku.strip().upper() in df_mgmt["ITEM CODE"].astype(str).str.strip().str.upper().values:
                                st.error(f"SKU '{new_sku.strip()}' already exists. Use the Edit tab instead.")
                            else:
                                clean_url = normalize_image_url(new_img_url)
                                if new_img_file is not None:
                                    b64_img = base64.b64encode(new_img_file.read()).decode("utf-8")
                                    st.session_state.custom_catalog_imgs[new_sku.strip()] = f"data:{new_img_file.type};base64,{b64_img}"

                                status_val = "Out of Stock" if new_qty <= 0 else ("Minimum Amount" if new_qty <= new_min else "Available")
                                item_payload = {
                                    "ITEM CODE": new_sku.strip(),
                                    "ITEM NAME": new_name.strip(),
                                    "CATEGORY": new_cat.strip() or "Furniture",
                                    "Measure": new_meas.strip() or "Pcs",
                                    "MIN STOCK": float(new_min),
                                    "STOCK IN": float(new_qty),
                                    "STOCK OUT": 0.0,
                                    "STOCK AVAILABLE": float(new_qty),
                                    "price": float(new_price),
                                    "total price": float(new_qty * new_price),
                                    "STATUS": status_val,
                                    "Image_URL": clean_url
                                }
                                try:
                                    add_catalog_item_to_sheet(item_payload)
                                    clear_all_erp_caches()
                                    st.success(f"✅ Added '{new_name.strip()}' ({new_sku.strip()}) to Stock Management!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Failed to save item to Google Sheets: {e}")

                with act_edit:
                    if df_mgmt.empty:
                        st.info("No catalog items available to edit.")
                    else:
                        sku_list_edit = df_mgmt["ITEM CODE"].astype(str).tolist()
                        sel_edit_sku = st.selectbox("Choose SKU to Edit:", sku_list_edit, key="edit_sku_select")
                        cur_row = df_mgmt[df_mgmt["ITEM CODE"].astype(str) == sel_edit_sku].iloc[0]

                        cur_name = str(cur_row.get("ITEM NAME", ""))
                        cur_cat = str(cur_row.get("CATEGORY", "Furniture"))
                        cur_meas = str(cur_row.get("Measure", "Pcs"))
                        cur_min = max(0.0, clean_num(cur_row.get("MIN STOCK", 0)))
                        cur_avail = max(0.0, clean_num(cur_row.get("STOCK AVAILABLE", 0)))
                        cur_in = max(0.0, clean_num(cur_row.get("STOCK IN", cur_avail)))
                        cur_out = max(0.0, clean_num(cur_row.get("STOCK OUT", 0)))
                        cur_price = max(0.0, clean_num(cur_row.get("price", 0)))
                        cur_status = str(cur_row.get("STATUS", "Available"))
                        cur_sheet_img = get_sheet_image_from_row(cur_row)

                        with st.form("edit_catalog_item_form"):
                            ec1, ec2, ec3 = st.columns(3)
                            ed_name = ec1.text_input("Item Name:", value=cur_name)
                            ed_cat = ec2.text_input("Category:", value=cur_cat)
                            ed_meas = ec3.text_input("Measure:", value=cur_meas)

                            ec4, ec5, ec6, ec7 = st.columns(4)
                            ed_avail = ec4.number_input("Available Stock:", min_value=0.0, value=float(cur_avail), step=1.0)
                            ed_min = ec5.number_input("Min Stock:", min_value=0.0, value=float(cur_min), step=1.0)
                            ed_price = ec6.number_input("Unit Price (ETB):", min_value=0.0, value=float(cur_price), step=50.0)
                            status_opts = ["Available", "Minimum Amount", "Out of Stock"]
                            def_st_idx = next((i for i, s in enumerate(status_opts) if s.lower() == cur_status.lower()), 0)
                            ed_status = ec7.selectbox("Status:", status_opts, index=def_st_idx)

                            ec8, ec9 = st.columns([2.2, 1.3])
                            ed_img_url = ec8.text_input("Image Link (`Image_URL` in Stock Management):", value=cur_sheet_img)
                            ed_img_file = ec9.file_uploader("Or Temporary Session Preview:", type=["png", "jpg", "jpeg", "webp"], key="edit_cat_img")

                            if st.form_submit_button("💾 Save Changes to Stock Management", type="primary"):
                                if not ed_name.strip():
                                    st.error("Item Name cannot be empty.")
                                else:
                                    clean_ed_url = normalize_image_url(ed_img_url)
                                    if ed_img_file is not None:
                                        b64_ed = base64.b64encode(ed_img_file.read()).decode("utf-8")
                                        st.session_state.custom_catalog_imgs[sel_edit_sku] = f"data:{ed_img_file.type};base64,{b64_ed}"

                                    updated_payload = {
                                        "ITEM CODE": sel_edit_sku,
                                        "ITEM NAME": ed_name.strip(),
                                        "CATEGORY": ed_cat.strip() or "Furniture",
                                        "Measure": ed_meas.strip() or "Pcs",
                                        "MIN STOCK": float(ed_min),
                                        "STOCK IN": float(cur_in),
                                        "STOCK OUT": float(cur_out),
                                        "STOCK AVAILABLE": float(ed_avail),
                                        "price": float(ed_price),
                                        "total price": float(ed_avail * ed_price),
                                        "STATUS": ed_status,
                                        "Image_URL": clean_ed_url
                                    }
                                    try:
                                        ok = update_catalog_item_in_sheet(sel_edit_sku, updated_payload)
                                        if ok:
                                            clear_all_erp_caches()
                                            st.success(f"✅ Updated '{sel_edit_sku}' in Stock Management!")
                                            st.rerun()
                                    except Exception as e:
                                        st.error(f"Failed to update item: {e}")

                with act_del:
                    if df_mgmt.empty:
                        st.info("No catalog items available to delete.")
                    else:
                        del_options = {
                            f"{r['ITEM CODE']} — {r['ITEM NAME']} (ETB {clean_num(r.get('price', 0)):,.2f})": str(r["ITEM CODE"])
                            for _, r in df_mgmt.iterrows()
                        }
                        sel_del_label = st.selectbox("Select Item to Delete:", list(del_options.keys()), key="del_sku_select")
                        sel_del_sku = del_options[sel_del_label]
                        confirm_del = st.checkbox(f"I confirm permanent deletion of **{sel_del_sku}** from `Stock Management`.", key="confirm_del_box")
                        if st.button("🗑️ Delete Item Permanently", type="primary", disabled=not confirm_del):
                            try:
                                ok = delete_catalog_item_from_sheet(sel_del_sku)
                                if sel_del_sku in st.session_state.custom_catalog_imgs:
                                    del st.session_state.custom_catalog_imgs[sel_del_sku]
                                if ok:
                                    clear_all_erp_caches()
                                    st.success(f"🗑️ Deleted '{sel_del_sku}' from Stock Management.")
                                    st.rerun()
                            except Exception as e:
                                st.error(f"Error deleting item: {e}")

                st.divider()

            if not df_mgmt.empty:
                cat_filter_col1, cat_filter_col2 = st.columns([2, 2])
                cat_search = cat_filter_col1.text_input("🔍 Search Catalog by Item Name or SKU:", "")
                all_cats = ["All Categories"] + sorted(df_mgmt["CATEGORY"].dropna().unique().tolist()) if "CATEGORY" in df_mgmt.columns else ["All Categories"]
                sel_cat_filter = cat_filter_col2.selectbox("Filter by Category:", all_cats)

                cat_df = df_mgmt.copy()
                if cat_search:
                    cat_df = cat_df[cat_df["ITEM CODE"].astype(str).str.contains(cat_search, case=False, na=False) | cat_df["ITEM NAME"].astype(str).str.contains(cat_search, case=False, na=False)]
                if sel_cat_filter != "All Categories":
                    cat_df = cat_df[cat_df["CATEGORY"] == sel_cat_filter]

                cols = st.columns(3)
                for i, (_, row) in enumerate(cat_df.iterrows()):
                    sku = str(row.get("ITEM CODE", "")).strip()
                    name = str(row.get("ITEM NAME", ""))
                    category = str(row.get("CATEGORY", "Furniture"))
                    price = clean_num(row.get("price", 0))
                    stock = clean_num(row.get("STOCK AVAILABLE", 0))
                    status = str(row.get("STATUS", "Available"))
                    sheet_img = get_sheet_image_from_row(row)
                    img_url = resolve_item_image(sku, name, category, sheet_img, st.session_state.custom_catalog_imgs)

                    col_idx = i % 3
                    with cols[col_idx]:
                        st.markdown(f"""
                            <div class="catalog-card">
                                <img src="{img_url}" style="width:100%; height:165px; object-fit:cover; border-radius:8px; margin-bottom:10px; border:1px solid {BORDER_DARK};">
                                <div style="font-size:10px; color:{CASHMERE_HEX}; font-weight:700; text-transform:uppercase; letter-spacing:1.1px;">{category} • SKU: {sku}</div>
                                <div style="font-size:13.5px; color:{IVORY_HEX}; font-weight:700; margin:4px 0;">{name}</div>
                                <div style="font-size:14.5px; color:{SAGE_HEX}; font-weight:700; margin:5px 0;">ETB {price:,.2f}</div>
                                <div style="font-size:11px; color:{STONE_HEX};">In Stock: <b>{stock:,.0f} units</b> | <span style="color:{CASHMERE_HEX};">{status}</span></div>
                            </div>
                        """, unsafe_allow_html=True)
            else:
                st.info("No items found in Stock Management Google Sheet.")

    # =====================================================================
    # TAB 4: PROFORMA MAKER
    # =====================================================================
    if "proforma" in tab_map:
        with tab_map["proforma"]:
            st.subheader("📑 eleganza HOMES — Proforma Invoice Maker")
            if "el_proforma_items" not in st.session_state:
                st.session_state.el_proforma_items = []

            pf_c1, pf_c2, pf_c3, pf_c4 = st.columns([2.2, 1.8, 1, 1.5])
            pf_cust = pf_c1.text_input("Customer / Company Name:", placeholder="e.g. Bole Luxury Residences")
            pf_phone = pf_c2.text_input("Customer Phone:", placeholder="e.g. +251 91 234 5678")
            pf_valid = pf_c3.number_input("Validity (Days):", min_value=1, max_value=90, value=15)
            pf_include_img = pf_c4.checkbox("🖼️ Include Catalog Images", value=True)

            st.markdown("#### ➕ Add Item to Proforma")
            add_c1, add_c2, add_c3, add_c4, add_c5 = st.columns([2.6, 1.1, 0.9, 1.4, 1])
            sku_choices = df_mgmt["ITEM CODE"].astype(str).tolist() if not df_mgmt.empty else ["CUSTOM"]
            pf_sku = add_c1.selectbox("Select SKU from Catalog:", sku_choices, key="pf_sku_box")

            matched_rows = df_mgmt[df_mgmt["ITEM CODE"].astype(str) == pf_sku] if not df_mgmt.empty else pd.DataFrame()
            iname_pf = str(matched_rows["ITEM NAME"].iloc[0]) if not matched_rows.empty else pf_sku
            icat_pf = str(matched_rows["CATEGORY"].iloc[0]) if not matched_rows.empty and "CATEGORY" in matched_rows.columns else "Furniture"
            isheet_img_pf = get_sheet_image_from_row(matched_rows.iloc[0]) if not matched_rows.empty else ""
            preview_img_src = resolve_item_image(pf_sku, iname_pf, icat_pf, isheet_img_pf, st.session_state.custom_catalog_imgs)

            with add_c2:
                st.image(preview_img_src, caption=pf_sku, use_container_width=True)

            pf_qty = add_c3.number_input("Qty:", min_value=1, value=1, step=1, key="pf_qty_box")
            def_pf_price = max(0.0, float(matched_rows["price"].iloc[0])) if not matched_rows.empty else 0.0
            pf_price = add_c4.number_input("Unit Price (ETB):", min_value=0.0, value=def_pf_price, step=50.0, key="pf_price_box")

            if add_c5.button("Add Item", type="primary", use_container_width=True):
                st.session_state.el_proforma_items.append({
                    "Item_Code": pf_sku,
                    "Item_Name": iname_pf,
                    "Qty": pf_qty,
                    "Unit_Price": pf_price,
                    "Image_Src": preview_img_src
                })
                st.rerun()

            pf_notes = st.text_area(
                "Delivery / Payment Terms & Notes:",
                value="50% advance upon confirmation, 50% prior to delivery in Addis Ababa. Contact: +251 9123 4567 | eleganza.com",
                height=70
            )

            if st.session_state.el_proforma_items:
                pf_df = pd.DataFrame(st.session_state.el_proforma_items)
                pf_df["Line_Total"] = pf_df["Qty"] * pf_df["Unit_Price"]

                refreshed_items = []
                for it_p in st.session_state.el_proforma_items:
                    m_r = df_mgmt[df_mgmt["ITEM CODE"].astype(str) == str(it_p["Item_Code"])] if not df_mgmt.empty else pd.DataFrame()
                    s_img = get_sheet_image_from_row(m_r.iloc[0]) if not m_r.empty else ""
                    c_cat = str(m_r["CATEGORY"].iloc[0]) if not m_r.empty and "CATEGORY" in m_r.columns else "Furniture"
                    resolved_src = resolve_item_image(it_p["Item_Code"], it_p["Item_Name"], c_cat, s_img, st.session_state.custom_catalog_imgs)
                    item_copy = dict(it_p)
                    item_copy["Image_Src"] = resolved_src
                    refreshed_items.append(item_copy)

                if pf_include_img:
                    for it_p in refreshed_items:
                        lt_p = clean_num(it_p["Qty"]) * clean_num(it_p["Unit_Price"])
                        ic_a, ic_b, ic_c, ic_d = st.columns([0.9, 3.1, 1.5, 1.5])
                        ic_a.image(it_p["Image_Src"], width=64)
                        ic_b.markdown(f"**[{it_p['Item_Code']}] {it_p['Item_Name']}**")
                        ic_c.write(f"{clean_num(it_p['Qty']):,.0f} × ETB {clean_num(it_p['Unit_Price']):,.2f}")
                        ic_d.markdown(f"**ETB {lt_p:,.2f}**")
                else:
                    disp_pf_cols = [c for c in ["Item_Code", "Item_Name", "Qty", "Unit_Price", "Line_Total"] if c in pf_df.columns]
                    st.dataframe(
                        pf_df[disp_pf_cols].style.format({"Qty": "{:,.0f}", "Unit_Price": "ETB {:,.2f}", "Line_Total": "ETB {:,.2f}"}),
                        use_container_width=True, hide_index=True
                    )

                grand_tot_pf = pf_df["Line_Total"].sum()
                st.metric("Proforma Grand Total", f"ETB {grand_tot_pf:,.2f}")

                pf_no = f"EL-PF-{datetime.datetime.now().strftime('%Y%m%d%H%M')}"
                pdf_pf_bytes = generate_proforma_pdf(
                    pf_no, pf_cust.strip() or "Valued Client", pf_phone.strip(),
                    pf_valid, refreshed_items, pf_notes, include_images=pf_include_img
                )

                b_col1, b_col2, b_col3 = st.columns(3)
                b_col1.download_button("📥 Download Proforma PDF", data=pdf_pf_bytes, file_name=f"{pf_no}.pdf", mime="application/pdf", type="primary", use_container_width=True)
                if b_col2.button("💾 Save Proforma to Google Sheets", use_container_width=True):
                    try:
                        ws_pf = _ensure_sheet(PROFORMA_SHEET, PROFORMA_HEADERS)
                        eth_d_pf = to_ethiopian_short(today_greg)
                        rows_to_save = [[
                            pf_no, eth_d_pf, pf_cust.strip() or "Valued Client", pf_phone.strip(),
                            it["Item_Code"], it["Item_Name"], float(it["Qty"]), float(it["Unit_Price"]),
                            float(clean_num(it["Qty"]) * clean_num(it["Unit_Price"])), float(grand_tot_pf), int(pf_valid), pf_notes
                        ] for it in refreshed_items]
                        ws_pf.append_rows(rows_to_save, value_input_option="USER_ENTERED")
                        st.success(f"✅ Saved Proforma {pf_no} to Google Sheets!")
                    except Exception as e:
                        st.error(f"Could not save to Google Sheets: {e}")

                if b_col3.button("🗑️ Clear Proforma Items", use_container_width=True):
                    st.session_state.el_proforma_items = []
                    st.rerun()

    # =====================================================================
    # TAB 5: SHOWROOM SALES (STOCK OUT)
    # =====================================================================
    if "sales" in tab_map:
        with tab_map["sales"]:
            st.subheader("🛒 Customer Sales & Showroom Dispatch (`Stock OUT`)")
            with st.expander("➕ Record New Customer Sale", expanded=True):
                with st.form("new_sale_form", clear_on_submit=True):
                    s1, s2, s3 = st.columns(3)
                    c_code = s1.text_input("Client Code:", "CL-001")
                    c_name = s2.text_input("Customer / Interior Client Name:", "")
                    s_acc = s3.selectbox("Deposit Account:", ACCOUNTS)

                    item_opts = df_mgmt["ITEM CODE"].tolist() if not df_mgmt.empty else ["SKU-101"]
                    s4, s5, s6 = st.columns(3)
                    sel_sku = s4.selectbox("Item SKU:", item_opts)
                    avail_now = float(df_mgmt[df_mgmt["ITEM CODE"] == sel_sku]["STOCK AVAILABLE"].iloc[0]) if not df_mgmt.empty and sel_sku in df_mgmt["ITEM CODE"].values else 0.0
                    s_qty = s5.number_input(f"Quantity Sold (Avail: {avail_now:,.0f}):", min_value=1, value=1, step=1)
                    default_p = max(0.0, float(df_mgmt[df_mgmt["ITEM CODE"] == sel_sku]["price"].iloc[0])) if not df_mgmt.empty and sel_sku in df_mgmt["ITEM CODE"].values else 0.0
                    s_price = s6.number_input("Unit Selling Price (ETB):", min_value=0.0, value=default_p, step=10.0)

                    if st.form_submit_button("✅ Post Sale to Stock OUT", type="primary"):
                        if not c_name.strip():
                            st.warning("Please enter a customer name.")
                        elif s_qty > avail_now:
                            st.error(f"❌ Insufficient stock! Only {avail_now:,.0f} unit(s) available. Send a Showroom Stock Request to the Store Keeper first.")
                        else:
                            try:
                                item_row = df_mgmt[df_mgmt["ITEM CODE"] == sel_sku].iloc[0]
                                iname = str(item_row.get("ITEM NAME", sel_sku))
                                meas = str(item_row.get("Measure", "Pcs"))
                                ws_out = _get_sheets_global().worksheet("Stock OUT")
                                ws_out.append_row([
                                    to_ethiopian_short(today_greg), c_code, c_name.strip(), sel_sku, iname,
                                    meas, float(s_qty), float(s_price), float(s_qty * s_price), s_acc
                                ], value_input_option="USER_ENTERED")
                                st.success(f"✅ Sale of {s_qty} x {iname} posted to {s_acc}!")
                                clear_all_erp_caches()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to record sale: {e}")

            if not df_out_filt.empty:
                show_s = [c for c in ["Date_EC", "CLINT CODE", "customer name ab", "ITEM NUMBER", "ITEM NAME", "STOCK OUT", "PRICE", "TOTAL PRICE", "Account"] if c in df_out_filt.columns]
                st.dataframe(df_out_filt[show_s], use_container_width=True, hide_index=True)

    # =====================================================================
    # TAB 6: SHOWROOM SALESPERSON -> STORE KEEPER REQUEST
    # =====================================================================
    if "sr_request" in tab_map:
        with tab_map["sr_request"]:
            st.subheader("🏪 Showroom Stock Request (Salesperson → Store Keeper)")
            st.caption("Request items from the warehouse/store keeper for showroom display or customer delivery. The Store Keeper will check live stock and either fulfill from warehouse or forward an out-of-stock purchase request to the Purchaser.")

            if not df_mgmt.empty:
                with st.form("showroom_req_form", clear_on_submit=True):
                    sr1, sr2, sr3 = st.columns([2.2, 1, 1.8])
                    sr_sku = sr1.selectbox(
                        "Select Item:",
                        df_mgmt["ITEM CODE"].astype(str).tolist(),
                        format_func=lambda code: f"{code} — {df_mgmt[df_mgmt['ITEM CODE'].astype(str)==code]['ITEM NAME'].iloc[0]} (Avail: {df_mgmt[df_mgmt['ITEM CODE'].astype(str)==code]['STOCK AVAILABLE'].iloc[0]:,.0f})"
                    )
                    sr_qty = sr2.number_input("Quantity Needed:", min_value=1, value=1, step=1)
                    sr_purpose = sr3.text_input("Customer Name / Showroom Purpose:", placeholder="e.g. Client Order - Bole / Showroom Display")
                    sr_notes = st.text_input("Additional Notes (Delivery date, color/finish preference):")

                    if st.form_submit_button("📤 Send Request to Store Keeper", type="primary"):
                        try:
                            ws_sr = _ensure_sheet(SHOWROOM_REQ_SHEET, SHOWROOM_REQ_HEADERS)
                            r_match = df_mgmt[df_mgmt["ITEM CODE"].astype(str) == sr_sku].iloc[0]
                            avail_qty = clean_num(r_match.get("STOCK AVAILABLE", 0))
                            sr_id = f"SR-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
                            ws_sr.append_row([
                                sr_id, to_ethiopian_short(today_greg), user_name,
                                sr_purpose.strip() or "Showroom Replenishment",
                                sr_sku, str(r_match.get("ITEM NAME", sr_sku)),
                                str(r_match.get("Measure", "Pcs")), float(sr_qty),
                                float(avail_qty), "Pending Store Keeper", "", sr_notes
                            ], value_input_option="USER_ENTERED")
                            clear_all_erp_caches()
                            if avail_qty >= sr_qty:
                                st.success(f"✅ Request {sr_id} sent to Store Keeper! ({avail_qty:,.0f} units currently in stock).")
                            else:
                                st.warning(f"⚠️ Request {sr_id} sent to Store Keeper! Stock is low/out ({avail_qty:,.0f} available) — Store Keeper will escalate to Purchaser.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed to submit request: {e}")

            st.divider()
            st.markdown("#### 📋 My / Recent Showroom Stock Requests Status")
            sr_records = _load_records_cached(SHOWROOM_REQ_SHEET, tuple(SHOWROOM_REQ_HEADERS), st.session_state["erp_cache_bust"])
            if sr_records:
                df_sr_view = pd.DataFrame(sr_records)
                st.dataframe(df_sr_view.iloc[::-1], use_container_width=True, hide_index=True)
            else:
                st.info("No showroom stock requests recorded yet.")

    # =====================================================================
    # TAB 7: STORE KEEPER DISPATCH & RESTOCK QUEUE
    # =====================================================================
    if "sk_queue" in tab_map:
        with tab_map["sk_queue"]:
            st.subheader("📦 Store Keeper Control: Showroom Requests & Restock Escalation")
            st.caption("Review requests from Showroom Sales. If stock is available, fulfill immediately. If out of stock / insufficient, escalate directly to the Purchaser in one click.")

            all_sr_sk = _load_records_cached(SHOWROOM_REQ_SHEET, tuple(SHOWROOM_REQ_HEADERS), st.session_state["erp_cache_bust"])
            pending_sr = [r for r in all_sr_sk if str(r.get("Status", "")).strip() == "Pending Store Keeper"]

            if not pending_sr:
                st.success("✅ All showroom salesperson requests have been processed!")
            else:
                for idx, req_item in enumerate(pending_sr):
                    srid = req_item.get("SR_ID", "")
                    icode = str(req_item.get("Item_Code", "")).strip()
                    iname = req_item.get("Item_Name", "")
                    req_q = clean_num(req_item.get("Requested_Qty", 0))

                    live_match = df_mgmt[df_mgmt["ITEM CODE"].astype(str).str.strip() == icode] if not df_mgmt.empty else pd.DataFrame()
                    live_avail = clean_num(live_match["STOCK AVAILABLE"].iloc[0]) if not live_match.empty else 0.0
                    in_stock_ok = live_avail >= req_q

                    badge = f"🟢 IN STOCK ({live_avail:,.0f} avail)" if in_stock_ok else f"🔴 OUT / INSUFFICIENT STOCK ({live_avail:,.0f} avail vs {req_q:,.0f} needed)"
                    with st.expander(f"{srid} | [{icode}] {iname} — Qty: {req_q:,.0f} | {badge}", expanded=True):
                        st.write(f"**Requested By:** {req_item.get('Requested_By')} | **Date (EC):** {req_item.get('Date_EC')} | **Purpose:** {req_item.get('Customer_Or_Purpose')}")
                        if req_item.get("Notes"):
                            st.caption(f"Notes: {req_item.get('Notes')}")

                        b1, b2 = st.columns(2)
                        if b1.button("✅ Fulfill / Release from Warehouse Stock", key=f"fulfill_{srid}_{idx}", disabled=not in_stock_ok, type="primary" if in_stock_ok else "secondary", use_container_width=True):
                            try:
                                ws_sr_sk = _ensure_sheet(SHOWROOM_REQ_SHEET, SHOWROOM_REQ_HEADERS)
                                hdr_sr = ws_sr_sk.row_values(1)
                                c_st = hdr_sr.index("Status") + 1
                                c_hb = hdr_sr.index("Handled_By") + 1
                                match_rows = _find_all_matching_rows(ws_sr_sk, lambda rec: rec.get("SR_ID") == srid)
                                for r_num in match_rows:
                                    ws_sr_sk.update_cell(r_num, c_st, "Fulfilled by Store Keeper")
                                    ws_sr_sk.update_cell(r_num, c_hb, user_name)
                                st.success(f"✅ {srid} marked as Fulfilled from Stock!")
                                clear_all_erp_caches()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error updating request: {e}")

                        shortfall_qty = max(1.0, req_q - live_avail) if not in_stock_ok else req_q
                        if b2.button(f"🚨 Out of Stock → Forward Purchase Request ({shortfall_qty:,.0f} units) to Purchaser", key=f"escalate_{srid}_{idx}", type="primary" if not in_stock_ok else "secondary", use_container_width=True):
                            try:
                                ws_req = _ensure_sheet(REQ_SHEET, _REQ_HDRS)
                                pr_id = f"EL-REQ-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
                                est_c = unit_cost_map.get(icode.upper(), 0.0)
                                ws_req.append_row([
                                    pr_id, to_ethiopian_short(today_greg), f"{user_name} (Store Keeper)",
                                    "Any Supplier", icode, iname, req_item.get("Measure", "Pcs"),
                                    float(shortfall_qty), float(est_c), "Pending",
                                    f"Escalated from Showroom Request {srid} ({req_item.get('Customer_Or_Purpose')})"
                                ], value_input_option="USER_ENTERED")

                                ws_sr_sk = _ensure_sheet(SHOWROOM_REQ_SHEET, SHOWROOM_REQ_HEADERS)
                                hdr_sr = ws_sr_sk.row_values(1)
                                c_st = hdr_sr.index("Status") + 1
                                c_hb = hdr_sr.index("Handled_By") + 1
                                match_rows = _find_all_matching_rows(ws_sr_sk, lambda rec: rec.get("SR_ID") == srid)
                                for r_num in match_rows:
                                    ws_sr_sk.update_cell(r_num, c_st, f"Forwarded to Purchaser ({pr_id})")
                                    ws_sr_sk.update_cell(r_num, c_hb, user_name)
                                st.success(f"🚨 Out-of-stock Purchase Request **{pr_id}** sent to Purchaser!")
                                clear_all_erp_caches()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to forward to purchaser: {e}")

            st.divider()
            st.markdown("### 📝 Direct Warehouse Restock Request to Purchaser")
            if "el_pr_cart" not in st.session_state:
                st.session_state.el_pr_cart = []

            if not df_mgmt.empty:
                df_bulk = pd.DataFrame({
                    "Code": df_mgmt["ITEM CODE"].values,
                    "Item Name": df_mgmt["ITEM NAME"].values,
                    "In Stock": df_mgmt["STOCK AVAILABLE"].values,
                    "Status": df_mgmt["STATUS"].values if "STATUS" in df_mgmt.columns else [""] * len(df_mgmt),
                    "Select": [False] * len(df_mgmt),
                    "Qty": [1] * len(df_mgmt)
                })
                edited = st.data_editor(
                    df_bulk,
                    column_config={
                        "Select": st.column_config.CheckboxColumn("Select", default=False),
                        "Code": st.column_config.TextColumn("Code", disabled=True),
                        "Item Name": st.column_config.TextColumn("Item Name", disabled=True),
                        "In Stock": st.column_config.NumberColumn("In Stock", disabled=True, format="%.0f"),
                        "Status": st.column_config.TextColumn("Status", disabled=True),
                        "Qty": st.column_config.NumberColumn("Request Qty", min_value=1, step=1)
                    },
                    hide_index=True, use_container_width=True, num_rows="fixed"
                )
                if st.button("➕ Add Selected Items to Purchaser Request", type="primary"):
                    for idx, r in edited.iterrows():
                        if r["Select"]:
                            orig = df_mgmt.iloc[idx]
                            icode = str(orig["ITEM CODE"]).strip()
                            est_c = unit_cost_map.get(icode.upper(), clean_num(orig.get("price", 0)))
                            st.session_state.el_pr_cart.append({
                                "Item_Code": icode, "Item_Name": str(orig["ITEM NAME"]).strip(),
                                "Measure": str(orig.get("Measure", "Pcs")), "Qty": int(r["Qty"]), "Unit_Cost": est_c
                            })
                    st.rerun()

            if st.session_state.el_pr_cart:
                st.dataframe(pd.DataFrame(st.session_state.el_pr_cart), use_container_width=True, hide_index=True)
                sup_list = df_sup["Name"].dropna().tolist() if not df_sup.empty and "Name" in df_sup.columns else []
                sel_sup = st.selectbox("Preferred Supplier:", ["Any Supplier"] + sup_list)
                req_note = st.text_input("Urgency / Warehouse Notes:")
                c_sub1, c_sub2 = st.columns(2)
                if c_sub1.button("📤 Send Purchase Request to Purchaser", type="primary", use_container_width=True):
                    try:
                        ws_req = _ensure_sheet(REQ_SHEET, _REQ_HDRS)
                        rid = f"EL-REQ-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
                        rows = [[rid, to_ethiopian_short(today_greg), user_name, sel_sup, x["Item_Code"], x["Item_Name"], x["Measure"], float(x["Qty"]), float(x["Unit_Cost"]), "Pending", req_note] for x in st.session_state.el_pr_cart]
                        ws_req.append_rows(rows, value_input_option="USER_ENTERED")
                        st.session_state.el_pr_cart = []
                        clear_all_erp_caches()
                        st.success(f"✅ Purchase Request {rid} sent to Purchaser!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Failed: {e}")
                if c_sub2.button("🗑️ Clear Cart", use_container_width=True):
                    st.session_state.el_pr_cart = []
                    st.rerun()

    # =====================================================================
    # TAB 8: INVENTORY CONTROL
    # =====================================================================
    if "inv" in tab_map:
        with tab_map["inv"]:
            st.subheader("📋 Furniture & Home Accessories Inventory (`Stock Management`)")
            if not df_mgmt.empty:
                f1, f2, f3 = st.columns([2, 1, 1])
                q = f1.text_input("🔍 Search SKU or Item Name:", "")
                cats = ["All"] + sorted(df_mgmt["CATEGORY"].dropna().unique().tolist()) if "CATEGORY" in df_mgmt.columns else ["All"]
                sel_cat = f2.selectbox("Category:", cats)
                st_f = f3.selectbox("Status:", ["All", "Available", "Minimum Amount", "Out of Stock"])

                dv = df_mgmt.copy()
                if q:
                    dv = dv[dv["ITEM CODE"].astype(str).str.contains(q, case=False, na=False) | dv["ITEM NAME"].astype(str).str.contains(q, case=False, na=False)]
                if sel_cat != "All":
                    dv = dv[dv["CATEGORY"] == sel_cat]
                if st_f != "All" and "STATUS" in dv.columns:
                    dv = dv[dv["STATUS"].astype(str).str.lower() == st_f.lower()]

                cols_show = [c for c in ["ITEM CODE", "ITEM NAME", "CATEGORY", "Measure", "MIN STOCK", "STOCK IN", "STOCK OUT", "STOCK AVAILABLE", "price", "total price", "STATUS"] if c in dv.columns]
                st.dataframe(
                    dv[cols_show].style.format({
                        "MIN STOCK": "{:,.0f}", "STOCK IN": "{:,.0f}", "STOCK OUT": "{:,.0f}",
                        "STOCK AVAILABLE": "{:,.0f}", "price": "ETB {:,.2f}", "total price": "ETB {:,.2f}"
                    }).map(style_stock_status, subset=["STATUS"] if "STATUS" in cols_show else []),
                    use_container_width=True, hide_index=True
                )
            else:
                st.info("No items in Stock Management.")

    # =====================================================================
    # TAB 9: SUPPLIER CREDIT & PAYABLES TRACKER
    # =====================================================================
    if "sup_credit" in tab_map:
        with tab_map["sup_credit"]:
            st.subheader("💳 Supplier Credit & Payables Management")
            st.caption("Tracks opening supplier balances, credit purchases from `STOCK IN`, and cash/bank repayments deducted automatically from your chosen account.")

            sc_k1, sc_k2, sc_k3 = st.columns(3)
            tot_cred_p = df_sup_credit_summary["Credit Purchases"].sum() if not df_sup_credit_summary.empty else 0.0
            tot_cred_paid = df_sup_credit_summary["Payments Made"].sum() if not df_sup_credit_summary.empty else 0.0
            sc_k1.metric("Total Credit Purchases + Opening", f"ETB {(tot_cred_p + (df_sup_credit_summary['Opening Balance'].sum() if not df_sup_credit_summary.empty else 0.0)):,.2f}")
            sc_k2.metric("Total Repaid to Suppliers", f"ETB {tot_cred_paid:,.2f}")
            sc_k3.metric("Net Supplier Credit Owed", f"ETB {tot_sup_payable_all:,.2f}")

            if not df_sup_credit_summary.empty:
                st.dataframe(
                    df_sup_credit_summary.style.format({
                        "Opening Balance": "ETB {:,.2f}",
                        "Credit Purchases": "ETB {:,.2f}",
                        "Payments Made": "ETB {:,.2f}",
                        "Balance Owed (ETB)": "ETB {:,.2f}"
                    }),
                    use_container_width=True, hide_index=True
                )

            st.divider()
            c_pay_col, c_op_col = st.columns(2)
            with c_pay_col:
                st.markdown("#### 💸 Record Payment to Supplier (Settle Credit)")
                with st.form("pay_supplier_credit_form", clear_on_submit=True):
                    sup_choices = supplier_names_all if supplier_names_all else ["Ismael", "Ron (Phoenix)", "Semhar", "Chinese Supplier"]
                    pay_sup = st.selectbox("Select Supplier:", sup_choices)
                    pay_amt = st.number_input("Payment Amount (ETB):", min_value=0.0, step=500.0)
                    pay_acc = st.selectbox("Paid From Account:", ACCOUNTS)
                    pay_ref = st.text_input("Receipt / Bank Ref No:", placeholder="e.g. CBE-TRX-8841")
                    pay_note = st.text_input("Notes:", placeholder="Partial or full credit settlement")

                    if st.form_submit_button("✅ Post Supplier Repayment", type="primary", use_container_width=True):
                        if pay_amt > 0:
                            try:
                                ws_sc = _ensure_sheet(SUP_CREDIT_SHEET, SUP_CREDIT_HEADERS)
                                txid = f"SC-PAY-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
                                ws_sc.append_row([
                                    txid, to_ethiopian_short(today_greg), pay_sup.strip(), "Payment Made",
                                    pay_ref, float(pay_amt), pay_acc, f"{pay_note} (By {user_name})"
                                ], value_input_option="USER_ENTERED")
                                clear_all_erp_caches()
                                st.success(f"✅ Paid ETB {pay_amt:,.2f} to {pay_sup} from {pay_acc}!")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error recording payment: {e}")
                        else:
                            st.warning("Enter an amount greater than 0.")

            with c_op_col:
                st.markdown("#### 🏁 Supplier Opening Credit Balance (Google Sheet Synced)")
                if "unlock_sup_opening" not in st.session_state:
                    st.session_state.unlock_sup_opening = False

                has_sup_ops = (not df_sup_cred.empty and (df_sup_cred["Tx_Type"].astype(str).str.strip().str.lower() == "opening balance").any())
                if has_sup_ops and not st.session_state.unlock_sup_opening:
                    st.info("🔒 Supplier opening balances are locked in `Opening_Balances` & `Supplier_Credit_Ledger`.")
                    if st.button("🔓 Unlock Supplier Opening Balance", key="btn_unlock_sup_op"):
                        st.session_state.unlock_sup_opening = True
                        st.rerun()
                else:
                    with st.form("open_supplier_credit_form", clear_on_submit=True):
                        sup_choices_op = supplier_names_all if supplier_names_all else ["Ismael", "Ron (Phoenix)", "Semhar", "Chinese Supplier"]
                        op_sup_sel = st.selectbox("Supplier Name:", sup_choices_op, key="op_sup_box")
                        op_sup_custom = st.text_input("Or New Supplier Name (Optional):")
                        op_sup_amt = st.number_input("Opening Unpaid Credit Balance (ETB):", min_value=0.0, step=1000.0)
                        op_sup_note = st.text_input("Notes:", value="Opening Payable Balance")

                        if st.form_submit_button("💾 Save & Lock Supplier Opening Balance", use_container_width=True):
                            final_sup = (op_sup_custom.strip() if op_sup_custom.strip() else op_sup_sel).strip()
                            if op_sup_amt >= 0 and final_sup:
                                try:
                                    eth_sc_d = to_ethiopian_short(today_greg)
                                    upsert_supplier_opening_row(final_sup, eth_sc_d, op_sup_amt, op_sup_note)
                                    upsert_opening_balance_sheet_row(
                                        "Supplier Credit", final_sup, final_sup, eth_sc_d,
                                        1.0, float(op_sup_amt), float(op_sup_amt), "ETB", user_name, op_sup_note
                                    )
                                    st.session_state.unlock_sup_opening = False
                                    clear_all_erp_caches()
                                    st.success(f"✅ Opening credit balance of ETB {op_sup_amt:,.2f} saved to Google Sheets & locked for {final_sup}!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Error saving opening credit: {e}")

            if not df_sup_cred.empty:
                st.markdown("#### 📜 Supplier Credit & Repayment Ledger")
                st.dataframe(df_sup_cred.iloc[::-1], use_container_width=True, hide_index=True)

    # =====================================================================
    # TAB 10: 3-ACCOUNT CASH TREASURY
    # =====================================================================
    if "treasury" in tab_map:
        with tab_map["treasury"]:
            st.subheader("🏦 Multi-Owner 3-Account Cash Treasury")
            st.caption("Live reconciliation across Company Account, SAMI, and JO (including Opening Balances, Sales, Purchases, Supplier Credit Repayments & Expenses).")

            tc1, tc2, tc3 = st.columns(3)
            for idx, col in enumerate([tc1, tc2, tc3]):
                row = treasury_summary[idx]
                with col:
                    st.markdown(f"""
                        <div class="treasury-card">
                            <div style="color:{CASHMERE_HEX}; font-weight:700; font-size:13px;">{row[0]}</div>
                            <div style="color:{IVORY_HEX}; font-size:18px; font-weight:800; margin:6px 0;">ETB {row[5]}</div>
                            <div style="font-size:11px; color:{STONE_HEX};">
                                Opening/Capital: <b>{row[1]}</b><br>
                                Sales In: <span style="color:{SAGE_HEX};">+{row[2]}</span> | Outflows: <span style="color:#EF4444;">-{clean_num(row[3])+clean_num(row[4]):,.2f}</span>
                            </div>
                        </div>
                    """, unsafe_allow_html=True)

            st.dataframe(
                pd.DataFrame(treasury_summary, columns=["Account", "Opening / Capital / Transfers", "Sales Collected", "Purchases & Credit Paid", "Operating Expenses", "NET LIVE BALANCE"]),
                use_container_width=True, hide_index=True
            )

            st.divider()
            with st.expander("➕ Record Opening Balance, Capital Injection, Owner Withdrawal, or Inter-Account Transfer"):
                with st.form("cash_tx_form", clear_on_submit=True):
                    f1, f2, f3 = st.columns(3)
                    tx_acc = f1.selectbox("Account:", ACCOUNTS)
                    tx_type = f2.selectbox("Transaction Type:", ["Cash In", "Cash Out"])
                    tx_cat = f3.selectbox("Category:", ["Opening Balance", "Capital Injection", "Owner Drawing / Dividend", "Internal Transfer", "Forex / LC Deposit", "Loan / Other"])
                    f4, f5 = st.columns([1, 2])
                    tx_amt = f4.number_input("Amount (ETB):", min_value=0.0, step=100.0)
                    tx_note = f5.text_input("Reference / Notes:")
                    if st.form_submit_button("💾 Save to Cash_Accounts Sheet", type="primary"):
                        if tx_amt > 0:
                            try:
                                if tx_cat == "Opening Balance" and tx_type == "Cash In":
                                    upsert_cash_opening_row(tx_acc, to_ethiopian_short(today_greg), tx_amt, tx_note)
                                    upsert_opening_balance_sheet_row("Cash Account", tx_acc, tx_acc, to_ethiopian_short(today_greg), 1.0, float(tx_amt), float(tx_amt), "ETB", user_name, tx_note)
                                else:
                                    ws_cash = _ensure_sheet("Cash_Accounts", ["Date", "Account", "Type", "Category", "Amount", "Notes"])
                                    ws_cash.append_row([to_ethiopian_short(today_greg), tx_acc, tx_type, tx_cat, float(tx_amt), tx_note], value_input_option="USER_ENTERED")
                                st.success(f"✅ Recorded ETB {tx_amt:,.2f} ({tx_type} - {tx_cat}) in {tx_acc}!")
                                clear_all_erp_caches()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error saving transaction: {e}")

            if not df_cash_filt.empty:
                st.markdown("### 📋 Cash & Capital Ledger (`Cash_Accounts`)")
                disp_c = [c for c in ["Date_EC", "Account", "Type", "Category", "Amount", "Notes"] if c in df_cash_filt.columns]
                st.dataframe(df_cash_filt[disp_c], use_container_width=True, hide_index=True)

    # =====================================================================
    # TAB 11: FULL LANDED COST + OPERATIONAL OVERHEAD PRICING CALCULATOR
    # =====================================================================
    if "import_calc" in tab_map:
        with tab_map["import_calc"]:
            st.subheader("🚢 True Landed Cost + Operational Overhead Pricing Calculator")
            st.caption("Calculates complete unit cost including Direct Product Cost, Freight/Clearing/Customs, and Allocated Monthly Showroom & Operational Expenses so your retail price protects true net profit.")

            live_total_opex = df_cost["amount"].sum() if not df_cost.empty else 0.0
            default_monthly_opex = round(live_total_opex / max(1, df_cost["Parsed_Date"].dt.to_period("M").nunique()), 2) if (not df_cost.empty and df_cost["Parsed_Date"].notna().any()) else 250000.0
            if default_monthly_opex <= 0:
                default_monthly_opex = 250000.0

            sourcing_mode = st.radio(
                "Sourcing Channel:",
                ["🌍 Imported Container / Air Shipment (USD → ETB + Customs + OPEX)", "🇪🇹 Local Supplier / Workshop Purchase (ETB + OPEX)"],
                horizontal=True
            )

            ic1, ic2 = st.columns([1.3, 1])
            with ic1:
                st.markdown("#### 1. Direct Product & Logistics Costs")
                if sourcing_mode.startswith("🌍"):
                    item_label = st.text_input("Item Description:", "Luxury Dining Set / Sofa")
                    imp_qty = st.number_input("Shipment Quantity (Units):", min_value=1, value=10, step=1)
                    fob_usd = st.number_input("Supplier FOB Price per Unit (USD $):", min_value=0.0, value=220.0, step=5.0)
                    fx_rate = st.number_input("FX Exchange Rate (ETB per 1 USD):", min_value=1.0, value=130.0, step=0.5)
                    freight_ins_etb = st.number_input("Sea/Air Freight, Djibouti Port & Inland Transport (Total ETB):", min_value=0.0, value=65000.0, step=1000.0)
                    customs_pct = st.number_input("Customs Duty, Excise, Surtax & Withholding (%):", min_value=0.0, max_value=200.0, value=38.0, step=1.0)
                    clearing_local_etb = st.number_input("Clearing Agent, Storage, Unloading & Assembly Labor (Total ETB):", min_value=0.0, value=18000.0, step=500.0)
                    direct_batch_cost = (fob_usd * imp_qty * fx_rate) * (1 + customs_pct / 100.0) + freight_ins_etb + clearing_local_etb
                    qty_calc = imp_qty
                else:
                    item_label = st.text_input("Local Item Description:", "Local Hardwood Center Table")
                    loc_qty = st.number_input("Purchase Quantity (Units):", min_value=1, value=12, step=1)
                    loc_unit_cost = st.number_input("Supplier Unit Price (ETB):", min_value=0.0, value=18000.0, step=250.0)
                    loc_transport = st.number_input("Pickup Transport, Unloading & Assembly (Total ETB):", min_value=0.0, value=6500.0, step=250.0)
                    direct_batch_cost = (loc_unit_cost * loc_qty) + loc_transport
                    qty_calc = loc_qty

                st.markdown("#### 2. Operational Overhead & Risk Allocation")
                opex_method = st.radio(
                    "How should Operational Overhead (Rent, Salaries, Utilities, Marketing, Delivery) be included?",
                    ["📊 Percentage Markup on Landed Cost (%)", "🏢 Monthly Overhead Pool ÷ Monthly Units Sold"],
                    horizontal=True
                )
                if opex_method.startswith("📊"):
                    opex_pct = st.slider("Operational Overhead Allocation (% of Direct Landed Cost):", min_value=0, max_value=100, value=22, help="Covers showroom rent, staff salaries, utilities, admin & marketing")
                    unit_direct_cost = direct_batch_cost / qty_calc
                    unit_opex_cost = unit_direct_cost * (opex_pct / 100.0)
                else:
                    oc_a, oc_b = st.columns(2)
                    monthly_opex_input = oc_a.number_input("Monthly Operating Expenses (ETB):", min_value=0.0, value=float(default_monthly_opex), step=5000.0, help="Pre-filled from your 'cost' sheet monthly average")
                    monthly_units_vol = oc_b.number_input("Avg Units Sold per Month:", min_value=1, value=45, step=1)
                    unit_direct_cost = direct_batch_cost / qty_calc
                    unit_opex_cost = monthly_opex_input / monthly_units_vol

                damage_pct = st.slider("Damage / Showroom Display Depreciation Buffer (%):", min_value=0, max_value=25, value=3)
                target_net_margin = st.slider("Target TRUE Net Profit Margin (% after all costs):", min_value=5, max_value=70, value=25)
                include_vat = st.checkbox("Add 15% VAT on Final Selling Price", value=False)

            with ic2:
                st.markdown("#### 📊 True Cost & Profitability Breakdown")
                unit_damage_cost = unit_direct_cost * (damage_pct / 100.0)
                full_unit_cost = unit_direct_cost + unit_opex_cost + unit_damage_cost
                margin_denom = max(0.05, (1 - (target_net_margin / 100.0)))
                pre_vat_sell_price = full_unit_cost / margin_denom
                final_sell_price = pre_vat_sell_price * 1.15 if include_vat else pre_vat_sell_price
                net_profit_per_unit = pre_vat_sell_price - full_unit_cost

                st.metric("1. Direct Landed Cost / Unit", f"ETB {unit_direct_cost:,.2f}")
                st.metric("2. Allocated OPEX + Risk / Unit", f"ETB {(unit_opex_cost + unit_damage_cost):,.2f}", f"OPEX: ETB {unit_opex_cost:,.0f} + Risk: ETB {unit_damage_cost:,.0f}")
                st.metric("3. TRUE Break-Even Cost / Unit", f"ETB {full_unit_cost:,.2f}", "Minimum price to lose 0 ETB")
                st.metric(
                    "4. Recommended Showroom Price" + (" (Incl. 15% VAT)" if include_vat else ""),
                    f"ETB {final_sell_price:,.2f}",
                    f"True Net Profit: ETB {net_profit_per_unit:,.2f}/unit ({target_net_margin}%)"
                )

                breakdown_df = pd.DataFrame({
                    "Cost Component": ["Direct Landed Cost", "Operational Overhead (OPEX)", "Damage/Display Buffer", "True Net Profit"],
                    "Amount (ETB)": [max(0.0, unit_direct_cost), max(0.0, unit_opex_cost), max(0.0, unit_damage_cost), max(0.0, net_profit_per_unit)]
                })
                fig_cost = px.pie(
                    breakdown_df, names="Cost Component", values="Amount (ETB)", hole=0.5,
                    color_discrete_sequence=["#FFFFFF", "#F59E0B", "#EF4444", "#10B981"]
                )
                fig_cost.update_layout(
                    template="plotly_dark", paper_bgcolor=CARD_BLACK, plot_bgcolor=CARD_BLACK,
                    height=260, margin=dict(l=10, r=10, t=20, b=10)
                )
                st.plotly_chart(fig_cost, use_container_width=True)

    # =====================================================================
    # TAB 12: PURCHASES (STOCK IN)
    # =====================================================================
    if "stock_in" in tab_map:
        with tab_map["stock_in"]:
            st.subheader("📥 Imports & Local Supplier Purchases (`STOCK IN`)")
            if not df_in_filt.empty:
                show_i = [c for c in ["REF NO", "Date_EC", "ITEM NAME", "ITEM NUMBER", "STOCK IN", "PRICE", "TOTAL PRICE", "total credit price", "suppliers", "Account"] if c in df_in_filt.columns]
                st.dataframe(df_in_filt[show_i], use_container_width=True, hide_index=True)
            else:
                st.info("No import or local purchase records in this Ethiopian date range.")

    # =====================================================================
    # TAB 13: OPERATING EXPENSES
    # =====================================================================
    if "expenses" in tab_map:
        with tab_map["expenses"]:
            st.subheader("💸 Operating Expenses (`cost`)")
            with st.expander("➕ Log New Operating Expense"):
                with st.form("new_exp_form", clear_on_submit=True):
                    e1, e2, e3 = st.columns(3)
                    e_cat = e1.selectbox("Category:", ["Showroom & Warehouse Rent", "Customs & Clearing Fees", "Utilities & Internet", "Salaries & Commissions", "Customer Delivery & Transport", "Social Media & Marketing", "Maintenance", "License & Fees"])
                    e_acc = e2.selectbox("Paid From Account:", ACCOUNTS)
                    e_amt = e3.number_input("Amount (ETB):", min_value=0.0, step=50.0)
                    e_desc = st.text_input("Expense Description:")
                    if st.form_submit_button("💾 Save Expense", type="primary"):
                        if e_amt > 0:
                            try:
                                ws_cost = _get_sheets_global().worksheet("cost")
                                ws_cost.append_row([
                                    to_ethiopian_short(today_greg), e_cat, e_desc, "Cash / Transfer", float(e_amt), user_name, e_acc
                                ], value_input_option="USER_ENTERED")
                                st.success(f"✅ Expense of ETB {e_amt:,.2f} recorded under {e_acc}!")
                                clear_all_erp_caches()
                                st.rerun()
                            except Exception as e:
                                st.error(f"Error saving expense: {e}")

            if not df_cost_filt.empty:
                show_e = [c for c in ["Date_EC", "Category", "Description", "amount", "Approved By", "Account"] if c in df_cost_filt.columns]
                st.dataframe(df_cost_filt[show_e], use_container_width=True, hide_index=True)

    # =====================================================================
    # TAB 14: PDF REPORT CENTER
    # =====================================================================
    if "pdf_hub" in tab_map:
        with tab_map["pdf_hub"]:
            st.subheader("📄 eleganza HOMES — Executive & Audit PDF Report Center")
            st.caption(f"All PDFs use the clean editorial Alabaster/Charcoal header and active Ethiopian Calendar filter: **{period_label}**")

            rev = df_out_filt["TOTAL PRICE"].sum() if not df_out_filt.empty else 0.0
            cogs = df_out_filt["Est_COGS"].sum() if not df_out_filt.empty and "Est_COGS" in df_out_filt.columns else 0.0
            gross_p = rev - cogs
            opex = df_cost_filt["amount"].sum() if not df_cost_filt.empty else 0.0
            net_p = gross_p - opex
            stock_val = df_mgmt["total price"].sum() if not df_mgmt.empty else 0.0
            asset_val = (df_assets["Total Value"].apply(clean_num).sum() if not df_assets.empty and "Total Value" in df_assets.columns else 0.0) + (
                df_office["Total Cost"].apply(clean_num).sum() if not df_office.empty and "Total Cost" in df_office.columns else 0.0
            )

            r1, r2 = st.columns(2)
            with r1:
                if role in ("manager", "admin", "approver"):
                    st.markdown("#### 1️⃣ Executive P&L Report")
                    pnl_bytes = generate_executive_pnl_pdf(period_label, rev, cogs, gross_p, opex, net_p, stock_val, asset_val)
                    st.download_button("📥 Download Executive P&L PDF", data=pnl_bytes, file_name=f"Eleganza_Homes_PnL_{curr_eth_y}_{curr_eth_m}.pdf", mime="application/pdf", type="primary", use_container_width=True)

                    st.markdown("---")
                    st.markdown("#### 2️⃣ 3-Account Treasury & Co-Owner Balance PDF")
                    trs_bytes = generate_treasury_pdf(period_label, treasury_summary, df_cash_filt)
                    st.download_button("📥 Download 3-Account Treasury PDF", data=trs_bytes, file_name=f"Eleganza_Homes_Treasury_{curr_eth_y}_{curr_eth_m}.pdf", mime="application/pdf", type="primary", use_container_width=True)

                    st.markdown("---")
                    st.markdown("#### 3️⃣ Customer Sales Ledger PDF")
                    sls_bytes = generate_sales_ledger_pdf(period_label, df_out_filt)
                    st.download_button("📥 Download Sales Ledger PDF", data=sls_bytes, file_name=f"Eleganza_Homes_Sales_{curr_eth_y}_{curr_eth_m}.pdf", mime="application/pdf", type="primary", use_container_width=True)

            with r2:
                st.markdown("#### 4️⃣ Showroom & Warehouse Stock Audit PDF")
                sig1 = st.text_input("Store Keeper Name:", user_name, key="pdf_sk")
                sig2 = st.text_input("Manager Name:", "General Manager", key="pdf_mgr")
                in_q = df_mgmt["STOCK IN"].sum() if not df_mgmt.empty else 0
                out_q = df_mgmt["STOCK OUT"].sum() if not df_mgmt.empty else 0
                clo_q = df_mgmt["STOCK AVAILABLE"].sum() if not df_mgmt.empty else 0
                aud_bytes = generate_stock_audit_pdf(period_label, in_q, out_q, clo_q, stock_val, df_mgmt, sig1, sig2)
                st.download_button("📥 Download Stock Audit PDF", data=aud_bytes, file_name=f"Eleganza_Homes_Stock_Audit_{curr_eth_y}_{curr_eth_m}.pdf", mime="application/pdf", type="primary", use_container_width=True)

                if role in ("manager", "admin", "approver", "purchaser"):
                    st.markdown("---")
                    st.markdown("#### 5️⃣ Supplier Credit & Payables Statement PDF")
                    sc_bytes = generate_supplier_credit_pdf(period_label, df_sup_credit_summary, df_sup_cred)
                    st.download_button("📥 Download Supplier Credit PDF", data=sc_bytes, file_name=f"Eleganza_Homes_Supplier_Credit_{curr_eth_y}_{curr_eth_m}.pdf", mime="application/pdf", type="primary", use_container_width=True)

    # =====================================================================
    # TAB 15: PURCHASER & APPROVER
    # =====================================================================
    if "purch" in tab_map:
        with tab_map["purch"]:
            st.subheader("✅ Purchaser & Finance Approver Workflow")
            mode = "purch" if role == "purchaser" else ("appr" if role == "approver" else st.radio("Mode:", ["🛒 Purchaser (Fulfill Store Keeper Requests)", "✅ Manager Approver (Post to Stock In)"], horizontal=True))

            if str(mode).startswith("🛒") or mode == "purch":
                all_req = _load_records_cached(REQ_SHEET, tuple(_REQ_HDRS), st.session_state["erp_cache_bust"])
                pend = [r for r in all_req if str(r.get("Status", "")).strip().lower() == "pending"]
                if not pend:
                    st.info("No pending purchase requests from Store Keeper.")
                else:
                    grp = defaultdict(list)
                    for r in pend:
                        grp[r.get("Request_ID", "")].append(r)
                    sel_r = st.selectbox("Select Purchase Request ID:", sorted(grp.keys(), reverse=True))
                    if sel_r:
                        sup_all = supplier_names_all if supplier_names_all else ["Local / Import Supplier"]
                        with st.form(f"purch_form_{sel_r}"):
                            inputs = {}
                            for idx, it in enumerate(grp[sel_r]):
                                st.markdown(f"**[{it.get('Item_Code')}] {it.get('Item_Name')}** (Req Qty: {it.get('Requested_Qty')} | From: {it.get('Submitted_By')})")
                                if it.get("Notes"):
                                    st.caption(f"Note: {it.get('Notes')}")
                                c1, c2, c3, c4 = st.columns(4)
                                aq = c1.number_input("Actual Qty", min_value=0.0, value=clean_num(it.get("Requested_Qty", 1)), key=f"aq_{idx}")
                                ac = c2.number_input("Unit Landed Cost (ETB)", min_value=0.0, value=clean_num(it.get("Est_Unit_Cost", 0)), key=f"ac_{idx}")
                                pay = c3.selectbox("Payment", ["Cash", "Credit"], key=f"pay_{idx}")
                                sup = c4.selectbox("Supplier", sup_all, key=f"sup_{idx}")
                                acc_paid = st.selectbox("Paid From Account (if Cash):", ACCOUNTS, key=f"acc_{idx}")
                                inputs[idx] = (it, aq, ac, pay, sup, acc_paid)
                            if st.form_submit_button("🚀 Submit Purchase Report for Approval", type="primary"):
                                ws_rep = _ensure_sheet(REP_SHEET, REP_HEADERS)
                                batch = f"EL-RPT-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
                                rows = []
                                for idx, (it, aq, ac, pay, sup, acc_paid) in inputs.items():
                                    if aq > 0:
                                        rows.append([
                                            f"{batch}-{idx+1:02d}", to_ethiopian_short(today_greg), sup, pay,
                                            it.get("Item_Code", ""), it.get("Item_Name", ""), it.get("Measure", "Pcs"),
                                            float(aq), float(ac), float(aq * ac), "Pending", "", "",
                                            f"Account:{acc_paid} | From {sel_r} | By {user_name}"
                                        ])
                                if rows:
                                    ws_rep.append_rows(rows, value_input_option="USER_ENTERED")
                                    ws_req = _ensure_sheet(REQ_SHEET, _REQ_HDRS)
                                    hdr_rq = ws_req.row_values(1)
                                    c_st_rq = hdr_rq.index("Status") + 1
                                    rq_rows = _find_all_matching_rows(ws_req, lambda rec: rec.get("Request_ID") == sel_r)
                                    for r_idx in rq_rows:
                                        ws_req.update_cell(r_idx, c_st_rq, "Purchased - Awaiting Approval")
                                    clear_all_erp_caches()
                                    st.success("✅ Submitted for manager approval!")
                                    st.rerun()
            else:
                recs = _load_records_cached(REP_SHEET, tuple(REP_HEADERS), st.session_state["erp_cache_bust"])
                pend = [r for r in recs if str(r.get("Status", "")).strip().lower() == "pending"]
                if not pend:
                    st.info("No pending purchase reports awaiting approval.")
                else:
                    groups = defaultdict(list)
                    for r in pend:
                        groups[str(r.get("Report_ID", ""))[:22]].append(r)
                    for bid, items in groups.items():
                        with st.expander(f"📦 Batch {bid} ({len(items)} items)", expanded=True):
                            st.dataframe(pd.DataFrame(items)[["Supplier_Name", "Item_Code", "Item_Name", "Qty", "Unit_Cost", "Payment_Type", "Total", "Notes"]], use_container_width=True, hide_index=True)
                            if st.button("✅ Approve & Post to STOCK IN", key=f"app_{bid}", type="primary"):
                                try:
                                    eth_d = to_ethiopian_short(today_greg)
                                    for it in items:
                                        qv = clean_num(it.get("Qty", 0))
                                        uc = clean_num(it.get("Unit_Cost", 0))
                                        tot = qv * uc
                                        is_cred = str(it.get("Payment_Type", "Cash")).strip().lower() == "credit"
                                        note_str = str(it.get("Notes", ""))
                                        acc_used = "Company Account"
                                        for a in ACCOUNTS:
                                            if a in note_str:
                                                acc_used = a
                                                break
                                        append_stock_in_by_header({
                                            "REF NO": it.get("Report_ID", ""),
                                            "DATE": eth_d,
                                            "ITEM NAME": it.get("Item_Name", ""),
                                            "ITEM NUMBER": it.get("Item_Code", ""),
                                            "Measure": it.get("Measure", "Pcs"),
                                            "STOCK IN": qv,
                                            "PRICE": "" if is_cred else uc,
                                            "credit price": uc if is_cred else "",
                                            "TOTAL PRICE": 0.0 if is_cred else tot,
                                            "total credit price": tot if is_cred else 0.0,
                                            "suppliers": str(it.get("Supplier_Name", "")).strip(),
                                            "is_credit": True if is_cred else False,
                                            "Account": "" if is_cred else acc_used
                                        })

                                    ws_rep = _ensure_sheet(REP_SHEET, REP_HEADERS)
                                    hdr = ws_rep.row_values(1)
                                    c_st = hdr.index("Status") + 1
                                    c_ap = hdr.index("Approver") + 1
                                    c_dt = hdr.index("Approved_Date") + 1
                                    t_ids = {it.get("Report_ID", "") for it in items}
                                    t_rows = _find_all_matching_rows(ws_rep, lambda rec: rec.get("Report_ID") in t_ids)
                                    for r_num in t_rows:
                                        ws_rep.update_cell(r_num, c_st, "Approved")
                                        ws_rep.update_cell(r_num, c_ap, user_name)
                                        ws_rep.update_cell(r_num, c_dt, eth_d)

                                    clear_all_erp_caches()
                                    st.success(f"✅ Batch {bid} approved and posted to STOCK IN!")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Error approving batch {bid}: {e}")
