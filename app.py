"""Neel Attendance Pro. Start with: streamlit run app.py"""
import logging
import os
from datetime import date, datetime, time, timedelta
from html import escape

import streamlit as st

from core import (AppError, DB, IST, csv_bytes, fmt_datetime, fmt_time,
                  local_day, local_dt, normalize_id, now_ts, work_hours)

st.set_page_config(page_title="Neel Attendance", page_icon="🕒",
                   layout="wide", initial_sidebar_state="collapsed")

STYLE = """
<style>
:root {
 --ink:#172b40; --muted:#607086; --accent:#176b66; --line:#e0e7ed;
 --bg:#f4f7fa; --white:#fff; --teal-weak:#e7f3ef; --orange:#9b5d16;
}
[data-testid="stAppViewContainer"],[data-testid="stMain"] { background:var(--bg); }
.block-container { max-width:1320px; padding:2rem 2rem 3rem; }
[data-testid="stHeader"] { background:rgba(244,247,250,.94); }
[data-testid="stMarkdownContainer"] h1,[data-testid="stMarkdownContainer"] h2,[data-testid="stMarkdownContainer"] h3 { letter-spacing:-.035em;color:var(--ink); }
[data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"] { border-color:var(--line)!important; border-radius:16px!important; }
[data-testid="stForm"] { background:white; padding:1.35rem!important; }
[data-testid="stButton"] button,[data-testid="stFormSubmitButton"] button,[data-testid="stDownloadButton"] button {
  min-height:44px; border-radius:10px!important; font-weight:650; white-space:normal; }
[data-testid="stButton"] button:focus-visible,[data-testid="stFormSubmitButton"] button:focus-visible {outline:3px solid #93cec3;outline-offset:2px}
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea {font-size:16px;}
[data-testid="stDataFrame"] {border-radius:12px;overflow:hidden;border:1px solid var(--line);}
.st-key-admin_nav [data-testid="stRadio"] [role="radiogroup"] {display:flex;flex-wrap:wrap;gap:.45rem;}
.st-key-admin_nav [data-testid="stRadio"] label {background:white;border:1px solid var(--line);padding:7px 12px;border-radius:9px;min-height:42px;align-items:center;}
.st-key-admin_nav [data-testid="stRadio"] label:has(input:checked) {background:var(--teal-weak);border-color:#9ccac2;font-weight:750;}
.st-key-punch_actions [data-testid="stButton"] button {min-height:62px;font-size:18px;}
.st-key-login_panel [data-testid="stRadio"] [role="radiogroup"] {flex-wrap:wrap;gap:8px;}
.neel-brand {display:flex;align-items:center;gap:12px;margin:0 0 .6rem;color:var(--ink);}
.neel-brand .logo {width:46px;height:46px;border-radius:13px;background:#176b66;display:grid;place-items:center;color:white;font-weight:800;font-size:23px;flex:none;letter-spacing:-.05em;}
.neel-brand b {font-size:20px;letter-spacing:-.04em;display:block;line-height:1.15;}
.neel-brand small {display:block;color:var(--muted);font-size:13px;margin-top:4px;}
.brand-pill {display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:650;color:#235b51;background:#e6f3ed;padding:7px 10px;border-radius:999px;}
.hero {background:linear-gradient(135deg,#164b4e 0%,#176b66 63%,#297e73 100%);color:#fff;border-radius:20px;padding:30px;position:relative;overflow:hidden;}
.hero:after {content:"";position:absolute;right:-90px;bottom:-135px;width:330px;height:330px;border:35px solid #ffffff0b;border-radius:50%;pointer-events:none}
.hero .eyebrow {font-size:13px;font-weight:650;color:#bfe7db;margin-bottom:12px;display:flex;align-items:center;gap:8px;}
.hero h2 {color:white!important;font-size:clamp(1.65rem,3.0vw,2.25rem)!important;line-height:1.12;margin:0 0 10px;letter-spacing:-.035em;}
.hero p {color:#e6f2f0!important;font-size:15px;line-height:1.65;margin:0;max-width:560px}
.hero .hero-date {font-size:14px;font-weight:650;display:inline-block;margin-top:20px;padding:8px 11px;border:1px solid #ffffff44;background:#ffffff12;border-radius:8px;color:#fff;}
.welcome-card {background:#fff;border:1px solid var(--line);border-radius:16px;padding:20px;display:flex;gap:14px;align-items:center;}
.welcome-card .avatar,.person-card .avatar {width:49px;height:49px;flex:none;border-radius:13px;background:#e4f0ef;color:#176b66;display:grid;place-items:center;font-size:19px;font-weight:800;}
.welcome-card h2 {margin:0;font-size:clamp(1.25rem,2.6vw,1.7rem)!important;line-height:1.25;overflow-wrap:anywhere;}
.welcome-card p {margin:4px 0 0;color:var(--muted);font-size:14px;overflow-wrap:anywhere;}
.status-pill {display:inline-flex;align-items:center;gap:6px;white-space:nowrap;padding:5px 9px;border-radius:999px;font-size:12px;font-weight:700;line-height:1.5;}
.status-pill.green {background:#e1f3e9;color:#227349;}
.status-pill.blue {background:#e7eefc;color:#2955a1;}
.status-pill.gray {background:#edf0f4;color:#596b80;}
.status-pill.amber {background:#fff1dd;color:var(--orange);}
.status-pill:before {content:"";width:7px;height:7px;background:currentColor;border-radius:50%;display:block}
.stat-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;}
.stat-grid.three {grid-template-columns:repeat(3,minmax(0,1fr));}
.stat {background:#fff;border:1px solid var(--line);border-radius:14px;padding:17px 18px;min-width:0;box-shadow:0 2px 10px #283b4d05;}
.stat .key {font-size:13px;font-weight:620;color:var(--muted);margin-bottom:9px;overflow-wrap:anywhere;}
.stat .value {font-size:clamp(1.35rem,2.55vw,2rem);color:var(--ink);font-weight:780;letter-spacing:-.045em;line-height:1.1;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.stat .sub {font-size:12px;color:var(--muted);margin-top:8px;}
.stat.teal {border-top:3px solid #268878}.stat.blue {border-top:3px solid #6d91cb}.stat.amber {border-top:3px solid #dfa74d}.stat.gray {border-top:3px solid #a0afbd;}
.employee-status {display:flex;align-items:center;justify-content:space-between;gap:12px;background:white;border:1px solid var(--line);padding:15px 17px;border-radius:13px;margin-top:.1rem;}
.employee-status strong {font-size:15px;display:block;} .employee-status small {font-size:13px;color:var(--muted);display:block;margin-top:4px;}
.distribution {background:#fff;border:1px solid var(--line);border-radius:14px;padding:18px;}
.distribution .bar {display:flex;overflow:hidden;border-radius:999px;height:12px;background:#edf0f4;margin:12px 0;}
.distribution .segment {height:100%;}
.distribution .legend {display:flex;flex-wrap:wrap;gap:8px 19px;color:var(--muted);font-size:13px;}
.distribution .legend b {color:var(--ink);}
.distribution .legend span {display:flex;align-items:center;gap:6px;}
.distribution i {display:block;width:9px;height:9px;border-radius:3px;}
.people-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;}
.person-card {background:#fff;border:1px solid var(--line);border-radius:14px;padding:15px;min-width:0;}
.person-head {display:flex;align-items:center;gap:10px;margin-bottom:12px;}
.person-head .avatar {height:37px;width:37px;font-size:14px;border-radius:10px;}
.person-head .name {font-size:15px;font-weight:730;color:var(--ink);overflow-wrap:anywhere;}
.person-head .person-id {font-size:12px;color:var(--muted);margin-top:2px;}
.person-status {display:flex;flex-wrap:wrap;gap:5px;margin-bottom:13px;}
.person-times {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;padding:12px 10px;background:#f5f8fa;border-radius:9px}
.person-times span {display:block;font-size:12px;color:var(--muted);margin-bottom:5px;}
.person-times b {font-size:14px;color:var(--ink);display:block;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;}
.person-hours {display:flex;justify-content:space-between;gap:8px;font-size:13px;color:var(--muted);margin-top:12px;}
.person-hours b {color:var(--ink);font-weight:700;}
.history-list {display:grid;gap:9px;}
.history-row {display:grid;grid-template-columns:1fr 1fr 1fr auto;align-items:center;gap:10px;background:white;border:1px solid var(--line);border-radius:11px;padding:13px 16px;}
.history-row b {display:block;font-size:14px;color:var(--ink);line-height:1.4}.history-row small {display:block;font-size:12px;color:var(--muted);margin-bottom:3px;}
.history-row .status-pill {justify-self:end;}
.nice-empty {text-align:center;border:1px dashed #cfdbe4;border-radius:16px;background:#fbfdfe;color:var(--muted);padding:28px 18px;}
.nice-empty b {display:block;color:var(--ink);font-size:17px;margin-bottom:6px;}
.feature-list {display:grid;gap:13px;margin-top:18px;}
.feature {background:white;border:1px solid var(--line);border-radius:12px;padding:14px 16px;display:flex;gap:11px;align-items:center;color:var(--ink);}
.feature-mark {width:35px;height:35px;border-radius:10px;background:#e5f0ee;color:var(--accent);display:grid;place-items:center;font-weight:800;flex:none}
.feature b {font-size:14px;display:block}.feature small {color:var(--muted);font-size:13px;display:block;margin-top:3px;}
.help-line {font-size:13px;color:var(--muted);line-height:1.6;}
@media (max-width:1040px) {.people-grid{grid-template-columns:repeat(2,minmax(0,1fr));}.stat-grid{grid-template-columns:repeat(2,minmax(0,1fr));}.stat-grid.three{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media (max-width:650px) {
 .block-container {padding:1.05rem .85rem 2rem;}
 [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] {flex-wrap:wrap!important;gap:.75rem!important;}
 [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {flex:1 1 100%!important;min-width:0!important;width:100%!important;}
 .feature-list{display:none;} .hero{padding:21px 18px;border-radius:15px}.hero .eyebrow{margin-bottom:8px}.hero .hero-date{margin-top:14px}
 .stat-grid,.stat-grid.three{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;}
 .stat-grid.three .stat:last-child{grid-column:1/-1;}.stat{padding:13px 12px;}.stat .key{font-size:12px;}.stat .value{font-size:1.4rem}
 .people-grid{grid-template-columns:repeat(1,minmax(0,1fr));gap:9px;}.welcome-card{padding:15px;}.history-row{grid-template-columns:1fr 1fr;gap:12px;padding:13px;}
 .history-row .status-pill{justify-self:start}.st-key-admin_nav [data-testid="stRadio"] label{padding:6px 9px;font-size:13px;}
 .st-key-punch_actions [data-testid="stButton"] button{min-height:57px;}
 [data-testid="stForm"]{padding:1rem!important;}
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
    html_block(f'<div class="neel-brand"><div class="logo">N</div><div><b>Neel Attendance</b><small>{h(subtitle)}</small></div></div>')


def empty(title, message):
    html_block(f'<div class="nice-empty"><b>{h(title)}</b>{h(message)}</div>')


def hero(title, subtitle, eyebrow, show_date=True):
    date_label = f'<span class="hero-date">{h(date.fromisoformat(local_day()).strftime("%A, %d %B %Y"))} · IST</span>' if show_date else ""
    html_block(f'<section class="hero"><div class="eyebrow">{h(eyebrow)}</div><h2>{h(title)}</h2><p>{h(subtitle)}</p>{date_label}</section>')


if len(ADMIN_PASSWORD) < 12 or ADMIN_PASSWORD in {"REPLACE_WITH_A_LONG_RANDOM_PASSWORD", "YOUR_OWN_STRONG_RANDOM_PASSWORD"}:
    brand("Deployment setup")
    st.warning("Set ADMIN_PASSWORD (at least 12 characters) in Streamlit Secrets. Then restart the app.")
    st.stop()

try:
    db = connect_db(DATABASE_PATH, DATABASE_URL)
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


def flash(message):
    st.session_state["_flash"] = message
    st.rerun()


def show_flash():
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))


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
    left, right = st.columns([1.15,1], gap="large")
    with left:
        hero("Your workday, recorded accurately.", "Sign in to mark your arrival and departure. Your office attendance stays in one place.", "OFFICE ATTENDANCE")
        html_block('<div class="feature-list"><div class="feature"><div class="feature-mark">✓</div><div><b>Simple daily attendance</b><small>One punch in and one punch out.</small></div></div><div class="feature"><div class="feature-mark">↻</div><div><b>Automatic server time</b><small>Consistent India Standard Time.</small></div></div><div class="feature"><div class="feature-mark">●</div><div><b>Personal access</b><small>Individual employee ID and PIN.</small></div></div></div>')
    with right:
        with st.container(key="login_panel"):
            mode = st.radio("Sign in as", ["Employee", "Owner / Admin"], horizontal=True, key="login_role")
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
            st.caption("No location, camera or microphone permissions are required.")


def history_cards(records):
    html = []
    for r in records:
        date_label = date.fromisoformat(r["day"]).strftime("%a, %d %b %Y")
        end = r["punch_out"]
        out_text = fmt_time(end) if end is not None else "—"
        if end is not None and local_day(end) != r["day"]:
            out_text += " · " + local_dt(end).strftime("%d %b")
        status = pill(work_duration(r),"green") if end is not None else pill("Open shift","amber")
        html.append(f'<div class="history-row"><div><small>Date</small><b>{h(date_label)}</b></div><div><small>Punch in</small><b>{h(fmt_time(r["punch_in"]))}</b></div><div><small>Punch out</small><b>{h(out_text)}</b></div>{status}</div>')
    html_block(f'<div class="history-list">{"".join(html)}</div>')


def render_employee():
    eid = st.session_state.get("auth_employee")
    employee = db.employee(eid)
    if not employee or not employee["active"]:
        logout("Employee account is inactive. Contact your office.")
    brand(config["company"])
    show_flash()
    html_block(f'<div class="welcome-card"><div class="avatar">{h(initials(employee["name"]))}</div><div><h2>Welcome, {h(employee["name"])}</h2><p>{h(employee["id"])} · {h(employee["role"] or "Employee")}</p></div></div>')
    now = now_ts()
    current_day = local_day(now)
    open_record, today_record = db.employee_status(eid, now)
    record = open_record or today_record
    if open_record:
        status, kind, explanation = "Checked in", "green", "Remember to punch out when you leave."
    elif today_record:
        status, kind, explanation = "Completed", "blue", "Today's attendance has been recorded."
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
        ("Punch in",fmt_time(record["punch_in"]) if record else "—","India Standard Time","teal"),
        ("Punch out",fmt_time(record["punch_out"]) if record else "—","India Standard Time","blue"),
        ("Worked time",work_duration(record) if record and record["punch_out"] is not None else human_hours(now-record["punch_in"]) if open_record else "—",
         "Completed shift" if record and record["punch_out"] is not None else "At last refresh" if open_record else "No shift recorded","gray"),
    ])

    def punch(kind):
        try:
            stamp = db.punch(eid, kind)
            message = f"{employee['name']} • Punch {kind} recorded at {fmt_datetime(stamp)}."
            if st.session_state.get("shared_mode", True):
                logout(message)
            else:
                flash(message)
        except Exception as exc:
            fail_ui(exc)

    with st.container(key="punch_actions"):
        a,b = st.columns(2)
        if a.button("Punch In", type="primary", width="stretch", disabled=bool(open_record or today_record)):
            punch("in")
        if b.button("Punch Out", type="primary" if open_record and not stale_open else "secondary", width="stretch", disabled=not open_record or stale_open):
            punch("out")
    st.caption(f"Server time at last refresh: {fmt_datetime(now)} IST. Punch timestamps are recorded on the server.")
    a,b = st.columns(2)
    if a.button("Refresh attendance", width="stretch"):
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
    chosen = st.date_input("Report month (select any date in the month)", value=today.replace(day=1),
                           max_value=today, key=key)
    return chosen.strftime("%Y-%m")


def attendance_status(record):
    if record is None:
        return "Not checked in"
    return "Open shift" if record["punch_out"] is None else "Completed"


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
        status_color = "green" if status=="Open shift" else "blue" if status=="Completed" else "gray"
        badge = pill(status,status_color) + (pill("Late","amber") if r and late_arrival(r) else "")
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

    hero("Today's attendance", "Track who has arrived, who is still working and who has completed their shift.", config["company"])
    kpis([("Active employees",len(active),"Current employee roster","gray"),
          ("Checked in",checked,"Active staff today","teal"),
          ("Open shifts",open_today,"Checked in today","blue"),
          ("Not checked in",not_in,"Active staff today","amber")])
    if len(active):
        total = len(active)
        bars = [("#268878",complete_today,"Completed"),("#628dc4",open_today,"Open"),("#ced6e0",not_in,"Not checked in")]
        segments = "".join(f'<div class="segment" style="width:{value/total*100:.6f}%;background:{color}"></div>' for color,value,_ in bars)
        legend = "".join(f'<span><i style="background:{color}"></i><b>{value}</b> {name}</span>' for color,value,name in bars)
        html_block(f'<div class="distribution"><b>Attendance breakdown · active staff</b><div class="bar">{segments}</div><div class="legend">{legend}</div></div>')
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
          ("Active",active_count,"Can mark attendance","teal"),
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
    options = ["+ Add new employee"] + [f"{e['id']} — {e['name']}" for e in employees]
    choice = st.selectbox("Choose employee",options)
    previous = next((e for e in employees if choice == f"{e['id']} — {e['name']}"),None)
    existing = previous is not None
    next_id = next((f"EMP{i:03}" for i in range(1,10000) if f"EMP{i:03}" not in {e["id"] for e in employees}),"")
    e = previous or {"id":next_id,"name":"","role":"","active":1}
    with st.form("employee_form_"+(e["id"] or "new"),clear_on_submit=True):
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
    key = f"correct_{eid}_{correction_date}"
    with st.form(key):
        a,b=st.columns(2)
        incoming=a.time_input("Punch-in time (IST)",value=local_dt(previous["punch_in"]).time().replace(tzinfo=None) if previous else time.fromisoformat(config["shift_start"]),step=60)
        outgoing=b.time_input("Punch-out time (IST)",value=prev_out.time().replace(tzinfo=None) if prev_out else time(18,0),step=60)
        has_out=st.checkbox("Save punch-out (completed shift)",value=bool(prev_out) if previous else True)
        overnight=st.checkbox("Punch-out was on the next day",value=bool(prev_out and prev_out.date()>correction_date))
        reason=st.text_area("Correction reason (required)",max_chars=300,placeholder="Example: Employee forgot to punch out.")
        save=st.form_submit_button("Save attendance correction",type="primary",width="stretch")
    if save:
        start=int(datetime.combine(correction_date,incoming,IST).timestamp())
        end=int(datetime.combine(correction_date+timedelta(days=int(overnight)),outgoing,IST).timestamp()) if has_out else None
        try:
            db.correct(eid,correction_date.isoformat(),start,end,reason)
            flash("Attendance correction saved. Audit entry recorded.")
        except Exception as exc:
            fail_ui(exc)


def reports(employees):
    st.subheader("Attendance reports")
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


def office_settings():
    st.subheader("Office configuration")
    with st.form("office_settings"):
        company=st.text_input("Office name",value=config["company"],max_chars=120)
        shift=st.time_input("Office start time (IST)",value=time.fromisoformat(config["shift_start"]),step=60)
        st.caption("An arrival after this clock minute is marked late. This does not change original punch timestamps.")
        save=st.form_submit_button("Save settings",type="primary",width="stretch")
    if save:
        try:
            db.save_settings(company,shift.strftime("%H:%M"))
            flash("Office settings saved.")
        except Exception as exc:
            fail_ui(exc)
    st.info("GPS is disabled. Staff with valid credentials can punch from any location.")


def audit_log():
    st.subheader("Attendance corrections")
    events=db.audit()
    if events:
        table([{"When (IST)":fmt_datetime(e["happened_at"]),"Employee ID":e["employee_id"],"Details":e["detail"]} for e in events])
    else:
        empty("No corrections recorded","Attendance corrections will be listed here with a reason.")


def render_admin():
    a,b=st.columns([4,1])
    with a:
        brand(config["company"]+" · Owner workspace")
    if b.button("Sign out / Employee screen",width="stretch"):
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
