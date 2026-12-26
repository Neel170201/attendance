"""Bright Attendance Pro. Start with: streamlit run app.py"""
import logging
import os
from datetime import date, datetime, time, timedelta
from html import escape

import streamlit as st

from core import (AppError, DB, IST, csv_bytes, fmt_datetime, fmt_time,
                  local_day, local_dt, normalize_id, now_ts, work_hours, check_location)

st.set_page_config(page_title="Bright Attendance", page_icon="🕒",
                   layout="wide", initial_sidebar_state="collapsed")

STYLE = """
<style>
:root {
 --ink:#14293d; --muted:#56687d; --accent:#176b66; --accent-dark:#10504d; --line:#dbe4ea;
 --bg:#f3f6f8; --surface:#fff; --soft:#f2f6f8;
 --green:#1f7a4d; --green-bg:#e2f3ea; --blue:#2855a6; --blue-bg:#e6eefc;
 --amber:#8c5310; --amber-bg:#fdf0da; --gray:#56687d; --gray-bg:#ecf0f4;
 --r-card:14px; --r-ctl:10px; --gap:12px;
}
[data-testid="stAppViewContainer"],[data-testid="stMain"] { background:var(--bg); }
/* Top padding clears Streamlit's fixed header, so the brand is never hidden under it. */
[data-testid="stMainBlockContainer"], .block-container { max-width:1180px; padding:4.5rem 2rem 3rem; }
[data-testid="stHeader"] { background:var(--bg); }
[data-testid="stMarkdownContainer"] h2,[data-testid="stMarkdownContainer"] h3 { letter-spacing:-.02em; color:var(--ink); }

/* Controls: one height, one radius */
[data-testid="stForm"] { background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:1.25rem; }
[data-testid="stButton"] button,[data-testid="stFormSubmitButton"] button,[data-testid="stDownloadButton"] button {
  min-height:46px; border-radius:var(--r-ctl); font-weight:600; white-space:normal; }
button:focus-visible { outline:3px solid #7cc3b6 !important; outline-offset:2px; }
input, textarea { font-size:16px !important; } /* stops iPhone zoom on focus */
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:var(--r-ctl); overflow:hidden; background:var(--surface); }

/* Main buttons stay teal even if the theme file is old or missing */
button[kind="primary"]:not(:disabled), button[kind="primaryFormSubmit"]:not(:disabled) {
  background:var(--accent) !important; border-color:var(--accent) !important; color:#fff !important; }

/* Keep the screen steady (no grey fade) while it refreshes */
[data-stale="true"] { opacity:1 !important; transition:none !important; }

/* Segmented menus */
.st-key-admin_nav [role="radiogroup"], .st-key-login_switch [role="radiogroup"],
.st-key-report_tabs [role="radiogroup"] { display:flex; flex-wrap:wrap; gap:6px; }
.st-key-admin_nav [role="radiogroup"] label, .st-key-login_switch [role="radiogroup"] label,
.st-key-report_tabs [role="radiogroup"] label {
  margin:0; min-height:44px; padding:8px 16px; align-items:center; justify-content:center;
  background:var(--surface); border:1px solid var(--line); border-radius:var(--r-ctl); cursor:pointer; }
.st-key-admin_nav [role="radiogroup"] label div:not(:has([data-testid="stMarkdownContainer"], input)):not([data-testid="stMarkdownContainer"]):not([data-testid="stMarkdownContainer"] *),
.st-key-login_switch [role="radiogroup"] label div:not(:has([data-testid="stMarkdownContainer"], input)):not([data-testid="stMarkdownContainer"]):not([data-testid="stMarkdownContainer"] *),
.st-key-report_tabs [role="radiogroup"] label div:not(:has([data-testid="stMarkdownContainer"], input)):not([data-testid="stMarkdownContainer"]):not([data-testid="stMarkdownContainer"] *) { display:none; }
.st-key-admin_nav label:has(input:checked), .st-key-login_switch label:has(input:checked),
.st-key-report_tabs label:has(input:checked) { background:var(--accent); border-color:var(--accent); }
.st-key-admin_nav label:has(input:checked) *, .st-key-login_switch label:has(input:checked) *,
.st-key-report_tabs label:has(input:checked) * { color:#fff !important; font-weight:600; }
.st-key-admin_nav label:has(input:focus-visible), .st-key-login_switch label:has(input:focus-visible),
.st-key-report_tabs label:has(input:focus-visible) { outline:3px solid #7cc3b6; outline-offset:2px; }
.st-key-login_switch [role="radiogroup"] label { flex:1 1 0; }
.st-key-punch_actions button { min-height:64px !important; }
.st-key-punch_actions button p { font-size:18px; }

/* Brand */
.bright-brand { display:flex; align-items:center; gap:12px; color:var(--ink); min-width:0; }
.bright-brand .logo { width:44px; height:44px; border-radius:12px; background:var(--accent); color:#fff; display:grid; place-items:center; font-weight:800; font-size:21px; flex:none; }
.bright-brand b { display:block; font-size:19px; line-height:1.2; letter-spacing:-.02em; }
.bright-brand small { display:block; color:var(--muted); font-size:13px; margin-top:2px; overflow-wrap:anywhere; }

/* Banner. Titles are divs, so Streamlit adds no heading link icons. */
.hero { background:var(--accent-dark); color:#fff; border-radius:18px; padding:28px; }
.hero .title { font-size:clamp(1.5rem,3vw,2.1rem); font-weight:750; line-height:1.15; letter-spacing:-.025em; }
.hero p { color:#d9ecea; font-size:15px; line-height:1.6; margin:10px 0 0; max-width:52ch; }
.hero .hero-date { display:inline-block; margin-top:18px; padding:7px 12px; border-radius:8px; background:#ffffff1a; font-size:14px; font-weight:600; }
.feature-list { margin-top:var(--gap); background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:4px 18px; }
.feature { padding:12px 0; border-top:1px solid var(--line); color:var(--ink); }
.feature:first-child { border-top:0; }
.feature b { display:block; font-size:14px; } .feature small { display:block; color:var(--muted); font-size:13px; margin-top:2px; }

/* Cards */
.avatar { width:48px; height:48px; flex:none; border-radius:12px; background:#e2f0ee; color:var(--accent); display:grid; place-items:center; font-weight:800; font-size:17px; }
.welcome-card { display:flex; align-items:center; gap:14px; background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:18px; min-width:0; }
.welcome-card > div:last-child { min-width:0; }
.welcome-card .title { font-size:clamp(1.2rem,2.6vw,1.6rem); font-weight:750; line-height:1.25; color:var(--ink); overflow-wrap:anywhere; }
.welcome-card p { margin:3px 0 0; color:var(--muted); font-size:14px; overflow-wrap:anywhere; }
.employee-status { display:flex; align-items:center; justify-content:space-between; gap:var(--gap); background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:14px 18px; color:var(--ink); }
.employee-status strong { display:block; font-size:15px; } .employee-status small { display:block; color:var(--muted); font-size:13px; margin-top:3px; }
.status-pill { display:inline-flex; align-items:center; gap:6px; flex:none; white-space:nowrap; padding:5px 10px; border-radius:999px; font-size:12px; font-weight:700; line-height:1.4; }
.status-pill:before { content:""; width:7px; height:7px; border-radius:50%; background:currentColor; }
.status-pill.green { background:var(--green-bg); color:var(--green); }
.status-pill.blue { background:var(--blue-bg); color:var(--blue); }
.status-pill.gray { background:var(--gray-bg); color:var(--gray); }
.status-pill.amber { background:var(--amber-bg); color:var(--amber); }

.stat-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:var(--gap); }
.stat-grid.three { grid-template-columns:repeat(3,minmax(0,1fr)); }
.stat { background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:16px; min-width:0; }
.stat .key { display:flex; align-items:center; gap:7px; font-size:13px; font-weight:600; color:var(--muted); }
.stat .key:before { content:""; width:8px; height:8px; flex:none; border-radius:2px; background:#9aa9b8; }
.stat.green .key:before { background:var(--green); } .stat.blue .key:before { background:var(--blue); } .stat.amber .key:before { background:#d69a36; }
.stat .value { margin-top:8px; font-size:clamp(1.4rem,2.4vw,1.85rem); font-weight:750; line-height:1.15; color:var(--ink); font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
.stat .sub { margin-top:4px; font-size:12px; color:var(--muted); }

.distribution { background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:16px; color:var(--ink); }
.distribution .bar { display:flex; height:10px; overflow:hidden; border-radius:999px; background:var(--gray-bg); margin:12px 0; }
.distribution .legend { display:flex; flex-wrap:wrap; gap:8px 20px; color:var(--muted); font-size:13px; }
.distribution .legend span { display:flex; align-items:center; gap:6px; } .distribution .legend b { color:var(--ink); }
.distribution i { width:9px; height:9px; border-radius:2px; }

.people-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,290px),1fr)); gap:var(--gap); }
.person-card { display:flex; flex-direction:column; gap:12px; min-width:0; background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:16px; }
.person-head { display:flex; align-items:center; gap:10px; }
.person-head > div:last-child { min-width:0; }
.person-head .avatar { width:40px; height:40px; font-size:14px; border-radius:10px; }
.person-head .name { font-size:15px; font-weight:700; color:var(--ink); overflow-wrap:anywhere; }
.person-head .person-id { font-size:12px; color:var(--muted); overflow-wrap:anywhere; }
.person-status { display:flex; flex-wrap:wrap; gap:6px; }
.person-times { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; margin-top:auto; padding:11px 12px; background:var(--soft); border-radius:var(--r-ctl); }
.person-times span { display:block; font-size:12px; color:var(--muted); }
.person-times b { display:block; font-size:14px; color:var(--ink); font-variant-numeric:tabular-nums; }
.person-hours { display:flex; justify-content:space-between; gap:8px; font-size:13px; color:var(--muted); } .person-hours b { color:var(--ink); }

.history-list { display:grid; gap:8px; }
/* Fixed last column keeps every row's columns lined up. */
.history-row { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)) 110px; align-items:center; gap:var(--gap); background:var(--surface); border:1px solid var(--line); border-radius:var(--r-card); padding:12px 16px; }
.history-row small { display:block; font-size:12px; color:var(--muted); }
.history-row b { display:block; font-size:14px; color:var(--ink); font-variant-numeric:tabular-nums; }
.history-row .status-pill { justify-self:end; }
.nice-empty { text-align:center; border:1px dashed #c5d3dd; border-radius:var(--r-card); background:var(--surface); color:var(--muted); padding:28px 18px; }
.nice-empty b { display:block; color:var(--ink); font-size:16px; margin-bottom:4px; }

@media (max-width:900px) { .stat-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media (max-width:640px) {
 [data-testid="stMainBlockContainer"], .block-container { padding:4rem .85rem 2rem; }
 [data-testid="stHorizontalBlock"] { flex-wrap:wrap !important; gap:.75rem !important; }
 [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { flex:1 1 100% !important; width:100% !important; min-width:0 !important; }
 .st-key-quick_actions [data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; }
 .st-key-quick_actions [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { flex:1 1 0 !important; width:auto !important; }
 .feature-list, .hero p { display:none; }
 .hero { padding:18px; border-radius:var(--r-card); } .hero .hero-date { margin-top:10px; }
 .stat-grid, .stat-grid.three { grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
 .stat-grid.three .stat:last-child { grid-column:1/-1; }
 .stat { padding:12px; }
 .welcome-card { padding:14px; }
 .history-row { grid-template-columns:repeat(2,minmax(0,1fr)); }
 .history-row .status-pill { justify-self:start; }
 .st-key-admin_nav [role="radiogroup"] label, .st-key-report_tabs [role="radiogroup"] label { flex:1 1 40%; padding:8px 10px; }
}
</style>
"""
st.markdown(STYLE, unsafe_allow_html=True)


def config_value(name, default=""):
    if os.environ.get(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, default))
    except (FileNotFoundError, KeyError):
        return default
    except Exception:
        return default


ADMIN_PASSWORD = config_value("ADMIN_PASSWORD")
DATABASE_URL = config_value("DATABASE_URL")
DATABASE_PATH = config_value("DATABASE_PATH", "data/attendance.db")


@st.cache_resource
def connect_db(path, url):
    database = DB(path, url)
    database.init()
    return database


def html_block(value):
    st.markdown(value, unsafe_allow_html=True)


def h(value):
    return escape(str(value or ""), quote=True)


def initials(name):
    return "".join(word[0].upper() for word in str(name).split()[:2]) or "?"


def brand(subtitle="Employee attendance"):
    html_block(f'<div class="bright-brand"><div class="logo">B</div><div><b>Bright Attendance</b><small>{h(subtitle)}</small></div></div>')


def empty(title, message):
    html_block(f'<div class="nice-empty"><b>{h(title)}</b>{h(message)}</div>')


def hero(title, subtitle):
    today = date.fromisoformat(local_day()).strftime("%A, %d %B %Y")
    html_block(f'<section class="hero"><div class="title">{h(title)}</div><p>{h(subtitle)}</p><span class="hero-date">{h(today)} (IST)</span></section>')


if len(ADMIN_PASSWORD) < 12 or ADMIN_PASSWORD in {"REPLACE_WITH_A_LONG_RANDOM_PASSWORD", "YOUR_OWN_STRONG_RANDOM_PASSWORD"}:
    brand("Deployment setup")
    st.warning("Set ADMIN_PASSWORD (at least 12 characters) in Streamlit Secrets. Then restart the app.")
    st.stop()

try:
    db = connect_db(DATABASE_PATH, DATABASE_URL)
    config = db.config()
    # An existing database still holds the old default office name: rename it once.
    if config["company"].strip().lower() == "neel office":
        db.save_settings("Bright Office", config["shift_start"])
        config = db.config()
except Exception as exc:
    logging.error("Attendance database startup failed (%s)", type(exc).__name__)
    brand("Database setup")
    st.error("Unable to connect to the attendance database. Ask the owner to verify the database connection and restart the app.")
    st.stop()


def human_hours(seconds):
    # Display complete minutes, never overstate elapsed time.
    minutes = max(0, int(seconds) // 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


def work_duration(record):
    if not record or record["punch_out"] is None:
        return "—"
    return human_hours(record["punch_out"] - record["punch_in"])


def reset_forms():
    # A new nonce gives forms fresh widgets after a successful save only.
    st.session_state["_nonce"] = st.session_state.get("_nonce", 0) + 1


def flash(message):
    st.session_state["_flash"] = message
    st.rerun()


def show_flash():
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))


LOCATION_JS = """
export default function({ parentElement, setTriggerValue }) {
  const button = parentElement.querySelector("button");
  const note = parentElement.querySelector("p");
  button.onclick = () => {
    if (!navigator.geolocation) { note.textContent = "This browser cannot share location."; return; }
    button.disabled = true;
    note.textContent = "Checking your location…";
    navigator.geolocation.getCurrentPosition(
      (p) => {
        button.disabled = false; note.textContent = "";
        setTriggerValue("location", { lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy });
      },
      (e) => {
        button.disabled = false;
        note.textContent = e.code === 1
          ? "Location is blocked. Allow location for this site in your browser settings, then try again."
          : "Could not get your location. Turn on GPS and try again.";
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
  };
}
"""
location_component = st.components.v2.component(
    "office_location",
    html='<button type="button">📍 Check my location</button><p role="status"></p>',
    css="""button { width:100%; min-height:46px; border-radius:10px; border:1px solid #176b66; background:#fff;
      color:#176b66; font:600 15px var(--st-font); cursor:pointer; }
      button:disabled { opacity:.6; } p { margin:6px 0 0; font:13px var(--st-font); color:#56687d; }
      p:empty { display:none; }""",
    js=LOCATION_JS,
)


def read_location(key):
    result = location_component(key=key, on_location_change=lambda: None)
    if result.location:
        st.session_state["location"] = {**result.location, "at": now_ts()}
    return st.session_state.get("location")


PUNCH_JS = """
export default function({ parentElement, data, setTriggerValue }) {
  const buttons = [...parentElement.querySelectorAll("button")];
  const note = parentElement.querySelector("p");
  const enabled = { in: data.can_in, out: data.can_out };
  const reset = () => buttons.forEach((b) => { b.disabled = !enabled[b.dataset.kind]; });
  const options = { enableHighAccuracy: true, timeout: 20000, maximumAge: 15000 };
  const good = (p) => p && Date.now() - p.timestamp < 30000 && p.coords.accuracy <= 100;
  reset();

  // If location is already allowed, start reading GPS now so the tap is instant.
  // This never opens a permission prompt, and nothing is sent until a button is tapped.
  let alive = true;
  if (navigator.permissions && navigator.geolocation) {
    navigator.permissions.query({ name: "geolocation" }).then((status) => {
      if (alive && status.state === "granted" && parentElement.watchId == null && (data.can_in || data.can_out)) {
        parentElement.watchId = navigator.geolocation.watchPosition(
          (p) => { parentElement.fix = p; }, () => {}, options);
      }
    }).catch(() => {});
  }

  buttons.forEach((button) => {
    button.onclick = () => {
      if (!navigator.geolocation) { note.textContent = "This browser cannot share location."; return; }
      const send = (p) => {
        reset(); note.textContent = "Saving your punch…";
        setTriggerValue("punch", { kind: button.dataset.kind, lat: p.coords.latitude,
          lon: p.coords.longitude, accuracy: p.coords.accuracy });
      };
      buttons.forEach((b) => { b.disabled = true; });
      if (good(parentElement.fix)) { send(parentElement.fix); return; }
      note.textContent = "Verifying office location…";
      // Finish as soon as a good reading arrives; after 8 seconds use the best one so far.
      let best = null, done = false, watch = null, timer = null, limit = null;
      const finish = (error) => {
        if (done) return;
        done = true;
        navigator.geolocation.clearWatch(watch); clearTimeout(timer); clearTimeout(limit);
        if (best) { send(best); return; }
        reset();
        note.textContent = error && error.code === 1
          ? "Location is blocked. Allow location for this site in your browser settings, then tap again."
          : "Could not get your location. Turn on GPS and tap again.";
      };
      watch = navigator.geolocation.watchPosition((p) => {
        if (!best || p.coords.accuracy < best.coords.accuracy) best = p;
        if (p.coords.accuracy <= 100) finish();
      }, (e) => { if (e.code === 1) { best = null; finish(e); } }, options);
      timer = setTimeout(() => { if (best) finish(); }, 8000);
      limit = setTimeout(() => finish(), 30000);
    };
  });

  return () => {
    alive = false;
    if (parentElement.watchId != null) navigator.geolocation.clearWatch(parentElement.watchId);
    parentElement.watchId = null;
  };
}
"""
punch_component = st.components.v2.component(
    "office_punch",
    html='<div><button type="button" data-kind="in">Punch In</button><button type="button" data-kind="out">Punch Out</button></div><p role="status"></p>',
    css="""div { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; }
      button { min-height:64px; border-radius:10px; border:1px solid #176b66; background:#176b66; color:#fff;
      font:600 18px var(--st-font); cursor:pointer; }
      button:disabled { background:#fff; border-color:#dbe4ea; color:#9aa9b8; cursor:not-allowed; }
      p { margin:8px 0 0; font:14px var(--st-font); color:#56687d; } p:empty { display:none; }""",
    js=PUNCH_JS,
)


def logout(message="Signed out."):
    for key in ("auth_role", "auth_employee", "auth_time", "shared_mode", "dashboard_section"):
        st.session_state.pop(key, None)
    st.session_state["login_role"] = "Employee"
    flash(message)


def fail_ui(exc):
    if isinstance(exc, AppError):
        st.error(str(exc))
    else:
        logging.error("Attendance operation failed (%s)", type(exc).__name__)
        st.error("Unable to complete the operation. Refresh and try again; contact the owner if it continues.")


def valid_session():
    role = st.session_state.get("auth_role")
    signed_at = st.session_state.get("auth_time", 0)
    limit = 14400 if role == "admin" else 3600
    if role and now_ts() - signed_at >= limit:
        logout("Your session expired. Please sign in again.")
    return role


def kpis(items):
    # Each item: label, value, secondary label, style.
    cards = []
    for label, value, sub, color in items:
        cards.append(f'<div class="stat {color}"><div class="key">{h(label)}</div><div class="value">{escape(str(value))}</div><div class="sub">{h(sub)}</div></div>')
    html_block(f'<div class="stat-grid {"three" if len(items)==3 else ""}">{"".join(cards)}</div>')


def pill(text, style):
    return f'<span class="status-pill {style}">{h(text)}</span>'


def render_login():
    brand(config["company"])
    show_flash()
    left, right = st.columns([1.15,1], gap="large", vertical_alignment="center")
    with left:
        hero("Your workday, recorded accurately.", "Sign in to mark your arrival and departure.")
        html_block('<div class="feature-list"><div class="feature"><b>Simple daily attendance</b><small>One punch in and one punch out.</small></div><div class="feature"><b>Automatic server time</b><small>Recorded in India Standard Time.</small></div><div class="feature"><b>Personal access</b><small>Your own employee ID and PIN.</small></div></div>')
    with right:
        with st.container(key="login_panel"):
            with st.container(key="login_switch"):
                mode = st.radio("Sign in as", ["Employee", "Owner / Admin"], horizontal=True, key="login_role", label_visibility="collapsed")
            if mode == "Employee":
                with st.form("employee_login", clear_on_submit=True):
                    st.subheader("Employee sign in")
                    st.caption("Use the credentials provided by your office.")
                    employee_id = st.text_input("Employee ID", placeholder="EMP001", max_chars=30)
                    pin = st.text_input("Employee PIN", type="password", max_chars=12)
                    shared = st.checkbox("Shared office computer", value=True, help="Signs you out after each punch. Uncheck when using your own phone.")
                    login = st.form_submit_button("Continue to attendance", type="primary", width="stretch")
                if login:
                    try:
                        ok, reason = db.authenticate_employee(employee_id, pin)
                        if not ok:
                            st.error(reason)
                        else:
                            st.session_state.auth_role = "employee"
                            st.session_state.auth_employee = normalize_id(employee_id)
                            st.session_state.auth_time = now_ts()
                            st.session_state.shared_mode = shared
                            st.rerun()
                    except Exception as exc:
                        fail_ui(exc)
            else:
                with st.form("admin_login", clear_on_submit=True):
                    st.subheader("Owner / Admin")
                    st.caption("Manage your office attendance and employee records.")
                    password = st.text_input("Admin password", type="password", max_chars=256)
                    login = st.form_submit_button("Open dashboard", type="primary", width="stretch")
                if login:
                    try:
                        ok, reason = db.authenticate_admin(password, ADMIN_PASSWORD)
                        if not ok:
                            st.error(reason)
                        else:
                            st.session_state.auth_role = "admin"
                            st.session_state.auth_time = now_ts()
                            st.rerun()
                    except Exception as exc:
                        fail_ui(exc)
            st.caption("Location is checked only when you punch in or out, if your office requires it.")


def history_cards(records):
    html = []
    for r in records:
        date_label = date.fromisoformat(r["day"]).strftime("%a, %d %b %Y")
        end = r["punch_out"]
        out_text = fmt_time(end) if end is not None else "—"
        if end is not None and local_day(end) != r["day"]:
            out_text += " · " + local_dt(end).strftime("%d %b")
        status = pill(work_duration(r),"green") if end is not None else pill("Open shift","blue")
        html.append(f'<div class="history-row"><div><small>Date</small><b>{h(date_label)}</b></div><div><small>Punch in</small><b>{h(fmt_time(r["punch_in"]))}</b></div><div><small>Punch out</small><b>{h(out_text)}</b></div>{status}</div>')
    html_block(f'<div class="history-list">{"".join(html)}</div>')


def render_employee():
    eid = st.session_state.get("auth_employee")
    employee = db.employee(eid)
    if not employee or not employee["active"]:
        logout("Employee account is inactive. Contact your office.")
    brand(config["company"])
    show_flash()
    html_block(f'<div class="welcome-card"><div class="avatar">{h(initials(employee["name"]))}</div><div><div class="title">Welcome, {h(employee["name"])}</div><p>{h(employee["id"])} · {h(employee["role"] or "Employee")}</p></div></div>')
    now = now_ts()
    current_day = local_day(now)
    open_record, today_record = db.employee_status(eid, now)
    record = open_record or today_record
    if open_record:
        status, kind, explanation = "Checked in", "blue", "Remember to punch out when you leave."
    elif today_record:
        status, kind, explanation = "Completed", "green", "Today's attendance has been recorded."
    else:
        status, kind, explanation = "Not checked in", "gray", "Tap Punch In when you arrive at work."
    direction = date.fromisoformat(record["day"] if record else current_day).strftime("%A, %d %B %Y")
    html_block(f'<div class="employee-status"><div><strong>{h(direction)}</strong><small>{h(explanation)}</small></div>{pill(status,kind)}</div>')
    stale_open = bool(open_record and now-open_record["punch_in"]>86400)
    if stale_open:
        st.warning(f"Your shift from {open_record['day']} has been open for over 24 hours. Ask admin to correct the actual punch-out time.")
    elif open_record and open_record["day"] != current_day:
        st.warning(f"Your shift from {open_record['day']} is still open. Punch out or ask admin to correct its time.")
    kpis([
        ("Punch in",fmt_time(record["punch_in"]) if record else "—","India Standard Time","gray"),
        ("Punch out",fmt_time(record["punch_out"]) if record else "—","India Standard Time","gray"),
        ("Worked time",work_duration(record) if record and record["punch_out"] is not None else human_hours(now-record["punch_in"]) if open_record else "—",
         "Completed shift" if record and record["punch_out"] is not None else "At last refresh" if open_record else "No shift recorded","gray"),
    ])

    def punch(kind, location=None):
        try:
            place = check_location(offices, location, radius=config["radius_m"])
            stamp = db.punch(eid, kind)
            if place:
                db.log_location(eid, f"Punch {kind} at {place}")
            message = f"{employee['name']} • Punch {kind} recorded at {fmt_datetime(stamp)}."
            if st.session_state.get("shared_mode", True):
                logout(message)
            else:
                flash(message)
        except Exception as exc:
            fail_ui(exc)

    offices = db.offices()
    can_in = not (open_record or today_record)
    can_out = bool(open_record) and not stale_open
    st.caption(f"Office timing: {clock(config['shift_start'])} to {clock(config['shift_end'])}")
    if offices:
        result = punch_component(key="punch_location", data={"can_in": can_in, "can_out": can_out},
                                 on_punch_change=lambda: None)
        if result.punch:
            punch(result.punch["kind"], {**result.punch, "at": now_ts()})
    else:
        with st.container(key="punch_actions"):
            a,b = st.columns(2)
            if a.button("Punch In", type="primary" if can_in else "secondary", width="stretch", disabled=not can_in):
                punch("in")
            if b.button("Punch Out", type="primary" if can_out else "secondary", width="stretch", disabled=not can_out):
                punch("out")
    st.caption(f"Server time at last refresh: {fmt_datetime(now)} IST. Punch timestamps are recorded on the server.")
    with st.container(key="quick_actions"):
        a,b = st.columns(2)
        if a.button("Refresh", width="stretch"):
            st.rerun()
        if b.button("Sign out", width="stretch"):
            logout()
    st.divider()
    st.subheader("Recent attendance")
    history = db.records(employee_id=eid, limit=15)
    if history:
        history_cards(history)
    else:
        empty("No attendance yet", "Your recorded shifts will appear here.")


def month_picker(key):
    today = date.fromisoformat(local_day())
    months = []
    year, month = today.year, today.month
    for _ in range(120):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return st.selectbox("Report month", months, key=key,
                        format_func=lambda m: date.fromisoformat(m + "-01").strftime("%B %Y"))


def attendance_status(record):
    if record is None:
        return "Not checked in"
    return "Open shift" if record["punch_out"] is None else "Completed"


def clock(value):
    return time.fromisoformat(value).strftime("%I:%M %p")


def left_early(r):
    if not r or r["punch_out"] is None or local_day(r["punch_out"]) != r["day"]:
        return False
    return local_dt(r["punch_out"]).strftime("%H:%M") < config["shift_end"]


def late_arrival(r):
    return bool(r and local_dt(r["punch_in"]).strftime("%H:%M") > config["shift_start"])


def attendance_table(employees, records, day=None):
    names = {e["id"]: e["name"] for e in employees}
    if day is None:
        entries = [(r["employee_id"], names.get(r["employee_id"], r["employee_id"]), r, r["day"]) for r in records]
    else:
        by_id = {r["employee_id"]: r for r in records if r["day"] == day}
        entries = [(e["id"],e["name"],by_id.get(e["id"]),day) for e in employees if e["active"] or e["id"] in by_id]
    return [{
        "Date": day_value, "Employee ID": employee_id, "Name": name,
        "Punch in (IST)": fmt_datetime(r["punch_in"]) if r else "—",
        "Punch out (IST)": fmt_datetime(r["punch_out"]) if r else "—",
        "Hours": round(work_hours(r), 2) if r and r["punch_out"] is not None else None,
        "Arrival": ("Late" if late_arrival(r) else "On time") if r else "—",
        "Status": attendance_status(r),
        "Correction note": r["updated_note"] if r else "",
    } for employee_id,name,r,day_value in entries]


ATTENDANCE_HEADERS = ["Date", "Employee ID", "Name", "Punch in (IST)", "Punch out (IST)", "Hours", "Arrival", "Status", "Correction note"]


def table(rows):
    if not rows:
        empty("No matching attendance", "Change the filters or check back after employees punch in.")
        return
    st.dataframe(rows,hide_index=True,width="stretch",column_config={
        "Hours":st.column_config.NumberColumn("Hours",format="%.2f"),
        "Total hours":st.column_config.NumberColumn("Total hours",format="%.2f"),
    })


def person_cards(employees, records, filtered_ids):
    by_id = {r["employee_id"]:r for r in records}
    cards = []
    for e in employees:
        if e["id"] not in filtered_ids:
            continue
        r = by_id.get(e["id"])
        status = attendance_status(r)
        status_color = "blue" if status=="Open shift" else "green" if status=="Completed" else "gray"
        badge = pill(status,status_color) + (pill("Late","amber") if r and late_arrival(r) else "") + (pill("Left early","amber") if left_early(r) else "")
        out_text = fmt_time(r["punch_out"]) if r else "—"
        if r and r["punch_out"] is not None and local_day(r["punch_out"]) != r["day"]:
            out_text += " · " + local_dt(r["punch_out"]).strftime("%d %b")
        cards.append(f'<article class="person-card"><div class="person-head"><div class="avatar">{h(initials(e["name"]))}</div><div><div class="name">{h(e["name"])}</div><div class="person-id">{h(e["id"])} · {h(e["role"] or "Employee")}</div></div></div><div class="person-status">{badge}</div><div class="person-times"><div><span>Punch in</span><b>{h(fmt_time(r["punch_in"]) if r else "—")}</b></div><div><span>Punch out</span><b>{h(out_text)}</b></div></div><div class="person-hours"><span>Completed hours</span><b>{h(work_duration(r))}</b></div></article>')
    if cards:
        html_block(f'<div class="people-grid">{"".join(cards)}</div>')
    else:
        empty("No employees found","Try another search or status filter.")


def overview(employees):
    today = local_day()
    records = db.records(day=today)
    active = [e for e in employees if e["active"]]
    active_ids = {e["id"] for e in active}
    active_records = [r for r in records if r["employee_id"] in active_ids]
    checked = len(active_records)
    open_today = sum(r["punch_out"] is None for r in active_records)
    complete_today = checked - open_today
    not_in = len(active) - checked
    all_open = db.open_records()
    prior_open = [r for r in all_open if r["day"] < today]

    hero("Today's attendance", "See who has arrived, who is still working and who has finished.")
    kpis([("Active employees",len(active),"Current employee roster","gray"),
          ("Checked in",checked,"Active staff today","green"),
          ("Open shifts",open_today,"Checked in today","blue"),
          ("Not checked in",not_in,"Active staff today","gray")])
    if len(active):
        total = len(active)
        bars = [("#1f7a4d",complete_today,"Completed"),("#3d6fc4",open_today,"Working"),("#c3cdd8",not_in,"Not checked in")]
        segments = "".join(f'<div style="height:100%;width:{value/total*100:.6f}%;background:{color}"></div>' for color,value,_ in bars)
        legend = "".join(f'<span><i style="background:{color}"></i><b>{value}</b> {name}</span>' for color,value,name in bars)
        html_block(f'<div class="distribution"><b>Active staff today</b><div class="bar">{segments}</div><div class="legend">{legend}</div></div>')
    if prior_open:
        st.warning(f"{len(prior_open)} prior-day shift(s) are still open. Review Attendance → Correct missed punch.")
        with st.expander("View prior-day open shifts"):
            table(attendance_table(employees, prior_open))
    st.subheader("Team attendance")
    left,right = st.columns([2,1])
    search = left.text_input("Search employee",placeholder="Name or employee ID",key="overview_search")
    status_filter = right.selectbox("Status",["All","Open shift","Completed","Not checked in","Late"],key="overview_status")
    rows = attendance_table(employees,records,today)
    filtered = [r for r in rows if search.lower() in (r["Name"]+" "+r["Employee ID"]).lower() and
                (status_filter=="All" or r["Status"]==status_filter or (status_filter=="Late" and r["Arrival"]=="Late"))]
    view = st.radio("Display",["Cards","Table"],horizontal=True,key="overview_view")
    if not employees:
        empty("Add your first employee", "Open the Employees section and create their ID and PIN.")
    elif view == "Cards":
        person_cards(employees,records,{r["Employee ID"] for r in filtered})
    else:
        table(filtered)
    a,b = st.columns(2)
    if a.button("Refresh attendance",width="stretch"):
        st.rerun()
    b.download_button("Download today's CSV",csv_bytes(filtered,ATTENDANCE_HEADERS),file_name=f"attendance_{today}.csv",mime="text/csv",width="stretch")
    st.caption(f"Updated {fmt_datetime(now_ts())} IST. Not checked in does not automatically mean absent.")


def employee_admin(employees):
    st.subheader("Employee directory")
    st.caption("Create individual sign-in credentials and manage who can mark attendance.")
    active_count = sum(bool(e["active"]) for e in employees)
    kpis([("All employees",len(employees),"Employee records","gray"),
          ("Active",active_count,"Can mark attendance","green"),
          ("Inactive",len(employees)-active_count,"Access disabled","amber")])
    left,right = st.columns([2,1])
    q = left.text_input("Search employees",placeholder="Name, ID or department",key="employee_search")
    status = right.selectbox("Employee status",["All","Active","Inactive"],key="employee_filter")
    visible = [e for e in employees if q.lower() in (e["id"]+" "+e["name"]+" "+e["role"]).lower()
               and (status=="All" or bool(e["active"])==(status=="Active"))]
    if visible:
        table([{"Employee ID":e["id"],"Name":e["name"],"Department":e["role"] or "—",
                "Status":"Active" if e["active"] else "Inactive"} for e in visible])
    else:
        empty("No matching employees","Create an employee below or change the search.")

    st.markdown("### Add or edit employee")
    by_id = {e["id"]: e for e in employees}
    choice = st.selectbox("Choose employee", [""] + list(by_id), key="employee_choice",
                          format_func=lambda k: f"{k} — {by_id[k]['name']}" if k else "+ Add new employee")
    previous = by_id.get(choice)
    existing = previous is not None
    next_id = next((f"EMP{i:03}" for i in range(1,10000) if f"EMP{i:03}" not in {e["id"] for e in employees}),"")
    e = previous or {"id":next_id,"name":"","role":"","active":1}
    with st.form(f"employee_form_{choice or 'new'}_{st.session_state.get('_nonce', 0)}"):
        a,b = st.columns(2)
        code = a.text_input("Employee ID",value=e["id"],disabled=existing,max_chars=30)
        name = b.text_input("Full name",value=e["name"],max_chars=120)
        role = st.text_input("Role / department",value=e["role"],max_chars=100)
        pin = st.text_input("New PIN (optional)" if existing else "Employee PIN (6–12 digits)",type="password",max_chars=12)
        active = st.checkbox("Active employee",value=bool(e["active"]))
        save = st.form_submit_button("Save employee",type="primary",width="stretch")
    if save:
        try:
            db.save_employee(code,name,role,pin,active,existing)
            reset_forms()
            flash("Employee saved successfully.")
        except Exception as exc:
            fail_ui(exc)


def employee_summary(employees,records):
    by_emp = {}
    for r in records:
        by_emp.setdefault(r["employee_id"],[]).append(r)
    summary = []
    for e in employees:
        recs = by_emp.get(e["id"],[])
        if not e["active"] and not recs:
            continue
        closed = [r for r in recs if r["punch_out"] is not None]
        summary.append({"Employee ID":e["id"],"Name":e["name"],"Days checked in":len(recs),
            "Completed shifts":len(closed),"Open shifts":len(recs)-len(closed),
            "Late arrivals":sum(late_arrival(r) for r in recs),"Total hours":round(sum(work_hours(r) for r in closed),2)})
    return summary


def correction_form(employees):
    if not employees:
        empty("No employees", "Add employees before correcting attendance.")
        return
    st.subheader("Correct a missed punch")
    st.caption("Choose an employee and date, then set the actual punch times. Corrections require a reason and are recorded in the audit log.")
    options = {e["id"]:e["name"] for e in employees}
    a,b = st.columns(2)
    eid = a.selectbox("Employee",list(options),format_func=lambda key:f"{key} — {options[key]}",key="correct_employee")
    correction_date = b.date_input("Date to correct",value=date.fromisoformat(local_day()),max_value=date.fromisoformat(local_day()),key="correct_date")
    result = db.records(day=correction_date.isoformat(),employee_id=eid)
    previous = result[0] if result else None
    prev_out = local_dt(previous["punch_out"]) if previous and previous["punch_out"] is not None else None
    if previous:
        st.info(f"Existing record: {fmt_datetime(previous['punch_in'])} — {fmt_datetime(previous['punch_out'])}")
    else:
        st.info("No punch recorded for this employee and date.")
    key = f"correct_{eid}_{correction_date}_{st.session_state.get('_nonce', 0)}"
    with st.form(key):
        a,b=st.columns(2)
        incoming=a.time_input("Punch-in time (IST)",value=local_dt(previous["punch_in"]).time().replace(tzinfo=None) if previous else time.fromisoformat(config["shift_start"]),step=60)
        outgoing=b.time_input("Punch-out time (IST)",value=prev_out.time().replace(tzinfo=None) if prev_out else time.fromisoformat(config["shift_end"]),step=60)
        has_out=st.checkbox("Save punch-out (completed shift)",value=bool(prev_out) or correction_date < date.fromisoformat(local_day()))
        overnight=st.checkbox("Punch-out was on the next day",value=bool(prev_out and prev_out.date()>correction_date))
        reason=st.text_area("Correction reason (required)",max_chars=300,placeholder="Example: Employee forgot to punch out.")
        save=st.form_submit_button("Save attendance correction",type="primary",width="stretch")
    if save:
        start=int(datetime.combine(correction_date,incoming,IST).timestamp())
        end=int(datetime.combine(correction_date+timedelta(days=int(overnight)),outgoing,IST).timestamp()) if has_out else None
        try:
            db.correct(eid,correction_date.isoformat(),start,end,reason)
            reset_forms()
            flash("Attendance correction saved. Audit entry recorded.")
        except Exception as exc:
            fail_ui(exc)


def reports(employees):
    st.subheader("Attendance reports")
    with st.container(key="report_tabs"):
        view=st.radio("Report type",["Daily","Monthly records","Monthly summary","Correct missed punch"],horizontal=True,key="report_type")
    if view=="Correct missed punch":
        correction_form(employees)
        return
    a,b=st.columns(2)
    with a:
        month=month_picker("attendance_month")
    options={"All employees":"All employees",**{e["id"]:f"{e['id']} — {e['name']}" for e in employees}}
    selected=b.selectbox("Employee filter",list(options),format_func=options.get)
    included=employees if selected=="All employees" else [e for e in employees if e["id"]==selected]
    records=db.records(month=month,employee_id=None if selected=="All employees" else selected)
    if view=="Daily":
        first=date.fromisoformat(month+"-01")
        last=min((first.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1),date.fromisoformat(local_day()))
        chosen=st.date_input("Attendance date",value=last,min_value=first,max_value=last,key="report_day_"+month)
        rows=attendance_table(included,records,chosen.isoformat())
        file=f"attendance_{chosen.isoformat()}.csv"
        headers=ATTENDANCE_HEADERS
    elif view=="Monthly records":
        rows=attendance_table(included,records)
        file=f"attendance_{month}.csv"
        headers=ATTENDANCE_HEADERS
    else:
        rows=employee_summary(included,records)
        file=f"attendance_summary_{month}.csv"
        headers=["Employee ID","Name","Days checked in","Completed shifts","Open shifts","Late arrivals","Total hours"]
    table(rows)
    st.download_button("Download this report (CSV)",csv_bytes(rows,headers),file_name=file,mime="text/csv",width="stretch")
    st.caption("Hours are computed from actual completed punch times. Open shifts are excluded from total hours. Reports are in IST.")


def office_locations():
    st.subheader("Office locations")
    offices = db.offices()
    if offices:
        st.caption(f"Employees can punch only within {config['radius_m']} m of any office below.")
    else:
        st.warning("No office added yet, so employees can punch from anywhere. Add an office to turn the restriction on.")
    for office in offices:
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.markdown(f"**{office['name']}**  \n{office['lat']:.6f}, {office['lon']:.6f}")
        if b.button("Remove", key="remove_office_" + office["name"], width="stretch"):
            db.delete_office(office["name"])
            flash("Office removed.")
    nonce = st.session_state.get("_nonce", 0)
    coords_key = f"office_coords_{nonce}"
    st.caption("Standing inside the office? Use this phone's location. Otherwise paste coordinates from Google Maps.")
    result = location_component(key="office_device_location", on_location_change=lambda: None)
    if result.location:
        st.session_state[coords_key] = f"{result.location['lat']:.6f}, {result.location['lon']:.6f}"
        st.caption(f"Location accuracy: ±{result.location['accuracy']:.0f} m")
    name = st.text_input("Office name / branch", key=f"office_name_{nonce}", max_chars=80)
    coordinates = st.text_input("Coordinates (latitude, longitude)", key=coords_key, placeholder="21.170240, 72.831061")
    if st.button("Add office", type="primary", width="stretch"):
        try:
            db.save_office(name, coordinates)
            reset_forms()
            flash("Office saved.")
        except Exception as exc:
            fail_ui(exc)


def office_settings():
    st.subheader("Office configuration")
    with st.form("office_settings"):
        company=st.text_input("Office name",value=config["company"],max_chars=120)
        shift=st.time_input("Office start time (IST)",value=time.fromisoformat(config["shift_start"]),step=60)
        end=st.time_input("Office end time (IST)",value=time.fromisoformat(config["shift_end"]),step=60)
        radius=st.number_input("Allowed distance from office (meters)",min_value=20,max_value=5000,value=config["radius_m"],step=10)
        st.caption("Arriving after the start time is marked Late; leaving before the end time is marked Left early. Punching is never blocked by time.")
        save=st.form_submit_button("Save settings",type="primary",width="stretch")
    if save:
        try:
            db.save_settings(company,shift.strftime("%H:%M"),end.strftime("%H:%M"),radius)
            flash("Office settings saved.")
        except Exception as exc:
            fail_ui(exc)
    office_locations()


def audit_log():
    st.subheader("Attendance corrections")
    events=db.audit()
    if events:
        table([{"When (IST)":fmt_datetime(e["happened_at"]),"Employee ID":e["employee_id"],"Details":e["detail"]} for e in events])
    else:
        empty("No corrections recorded","Attendance corrections will be listed here with a reason.")


def render_admin():
    a,b=st.columns([4,1], vertical_alignment="center")
    with a:
        brand(config["company"]+" (owner)")
    if b.button("Sign out",width="stretch"):
        logout()
    show_flash()
    with st.container(key="admin_nav"):
        section=st.radio("Dashboard",["Overview","Employees","Attendance","Settings","Audit log"],horizontal=True,key="dashboard_section")
    employees=db.employees()
    if section=="Overview": overview(employees)
    elif section=="Employees": employee_admin(employees)
    elif section=="Attendance": reports(employees)
    elif section=="Settings": office_settings()
    else: audit_log()


role=valid_session()
try:
    if role=="admin":
        render_admin()
    elif role=="employee":
        render_employee()
    else:
        render_login()
except Exception as exc:
    fail_ui(exc)
