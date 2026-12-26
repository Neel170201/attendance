"""Attendance domain logic and durable database layer; independent of Streamlit."""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import math
import queue
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SCHEMA = [
    """CREATE TABLE IF NOT EXISTS employees (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT '',
        pin_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS attendance (
        employee_id TEXT NOT NULL REFERENCES employees(id), day TEXT NOT NULL,
        punch_in BIGINT NOT NULL, punch_out BIGINT, updated_note TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(employee_id, day), CHECK(punch_out IS NULL OR punch_out >= punch_in)
    )""",
    """CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY, company TEXT NOT NULL, shift_start TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS attempts (
        identity TEXT PRIMARY KEY, count INTEGER NOT NULL, started BIGINT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS audit (
        event_id TEXT PRIMARY KEY, happened_at BIGINT NOT NULL, category TEXT NOT NULL,
        employee_id TEXT NOT NULL, detail TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS offices (
        name TEXT PRIMARY KEY, lat DOUBLE PRECISION NOT NULL, lon DOUBLE PRECISION NOT NULL
    )""",
]


class AppError(Exception):
    pass


def now_ts() -> int:
    return int(time.time())


def local_day(ts: int | None = None) -> str:
    return datetime.fromtimestamp(now_ts() if ts is None else ts, IST).date().isoformat()


def local_dt(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, IST)


def fmt_time(ts: int | None) -> str:
    return local_dt(ts).strftime("%I:%M %p") if ts is not None else "—"


def fmt_datetime(ts: int | None) -> str:
    return local_dt(ts).strftime("%d %b %Y, %I:%M %p") if ts is not None else "—"


def validate_day(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise AppError("Choose a valid date.") from exc


def validate_month(value: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise AppError("Choose a valid month.")
    return value


def normalize_id(value: str) -> str:
    code = value.strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{1,30}", code):
        raise AppError("Employee ID must contain 1–30 letters, numbers, hyphens or underscores.")
    return code


def pin_hash(pin: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 240_000)
    return salt.hex() + ":" + digest.hex()


def verify_pin(pin: str, stored: str) -> bool:
    try:
        salt = bytes.fromhex(stored.split(":")[0])
        return hmac.compare_digest(pin_hash(pin, salt), stored)
    except (ValueError, IndexError):
        return False


def work_hours(record: dict) -> float:
    return max(0.0, (record["punch_out"] - record["punch_in"]) / 3600) if record.get("punch_out") is not None else 0.0


def csv_bytes(rows: list[dict], headers: list[str]) -> bytes:
    def cell(v):
        s = "" if v is None else str(v)
        return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=headers, extrasaction="ignore")
    w.writeheader()
    for row in rows:
        w.writerow({k: cell(row.get(k)) for k in headers})
    return out.getvalue().encode("utf-8-sig")


OFFICE_RADIUS_M = 200
MAX_ACCURACY_M = 200
LOCATION_VALID_SECONDS = 120


def distance_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(a)))


def parse_coordinates(text: str) -> tuple[float, float]:
    try:
        lat, lon = (float(part) for part in text.strip().strip("()").split(","))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    except ValueError as exc:
        raise AppError("Enter coordinates as latitude, longitude. Example: 21.170240, 72.831061") from exc
    return lat, lon


def check_location(offices, location, ts=None, radius=OFFICE_RADIUS_M) -> str:
    """Return a description of the matching office, or raise AppError. No offices means no restriction."""
    if not offices:
        return ""
    ts = now_ts() if ts is None else ts
    if not location or not 0 <= ts - location.get("at", 0) <= LOCATION_VALID_SECONDS:
        raise AppError("Location was not received. Tap the button again.")
    try:
        lat, lon, accuracy = (float(location[k]) for k in ("lat", "lon", "accuracy"))
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("Location could not be read. Check it again.") from exc
    if not 0 <= accuracy <= MAX_ACCURACY_M:
        raise AppError(f"Location is not accurate enough (±{accuracy:.0f} m). Turn on GPS / precise location and check again.")
    distance, name = min((distance_m(lat, lon, o["lat"], o["lon"]), o["name"]) for o in offices)
    if not distance <= radius:
        raise AppError(f"You are {distance:.0f} m from {name}. Attendance is allowed within {radius} m of an office.")
    return f"{name} ({distance:.0f} m)"


class DB:
    def offices(self):
        with self.tx() as con:
            return self.rows(con, "SELECT name,lat,lon FROM offices ORDER BY name")

    def save_office(self, name, coordinates):
        name = name.strip()[:80]
        if not name:
            raise AppError("Enter a name for this office.")
        lat, lon = parse_coordinates(coordinates)
        with self.tx(True) as con:
            self.query(con, """INSERT INTO offices(name,lat,lon) VALUES(?,?,?)
                ON CONFLICT(name) DO UPDATE SET lat=excluded.lat, lon=excluded.lon""", (name, lat, lon))
            self._audit(con, "office_saved", "", f"{name}: {lat:.6f}, {lon:.6f}")

    def delete_office(self, name):
        with self.tx(True) as con:
            self.query(con, "DELETE FROM offices WHERE name=?", (name,))
            self._audit(con, "office_removed", "", name)

    def log_location(self, employee_id, detail):
        with self.tx(True) as con:
            self._audit(con, "punch_location", employee_id, detail)

    def __init__(self, path: str = "data/attendance.db", url: str = ""):
        self.path, self.url = path, url
        # Idle PostgreSQL connections, reused so each query skips the slow network handshake.
        self._idle = queue.LifoQueue(maxsize=5)
        if not url:
            Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    def _borrow(self):
        import psycopg
        from psycopg.rows import dict_row
        while True:
            try:
                con, returned = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                # A connection left idle may have been dropped by the server: test it first.
                if time.monotonic() - returned > 30:
                    con.execute("SELECT 1")
                    con.rollback()
                if not con.closed:
                    return con
            except psycopg.Error:
                pass
            con.close()
        # prepare_threshold=None keeps transaction poolers (e.g. Supabase port 6543) working.
        return psycopg.connect(self.url, row_factory=dict_row, prepare_threshold=None,
                               connect_timeout=15)

    def _give_back(self, con):
        if con.closed or getattr(con, "broken", False):
            con.close()
            return
        try:
            self._idle.put_nowait((con, time.monotonic()))
        except queue.Full:
            con.close()

    @contextmanager
    def tx(self, write: bool = False):
        if self.url:
            con = self._borrow()
        else:
            con = sqlite3.connect(self.path, timeout=20)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("PRAGMA busy_timeout=20000")
            if write:
                con.execute("BEGIN IMMEDIATE")
        reusable = False
        try:
            yield con
            con.commit()
            reusable = True
        except BaseException:
            con.rollback()
            reusable = True
            raise
        finally:
            if self.url and reusable:
                self._give_back(con)
            else:
                con.close()

    def query(self, con, sql, args=()):
        return con.execute(sql.replace("?", "%s") if self.url else sql, args)

    def one(self, con, sql, args=()):
        r = self.query(con, sql, args).fetchone()
        return dict(r) if r is not None else None

    def rows(self, con, sql, args=()):
        return [dict(r) for r in self.query(con, sql, args).fetchall()]

    def columns(self, con, table):
        # Only these fixed tables are inspected for legacy schema compatibility.
        if table not in ("employees", "settings"):
            raise ValueError("Unsupported table")
        if self.url:
            rows = self.rows(con, """SELECT column_name FROM information_schema.columns
                WHERE table_schema=current_schema() AND table_name=?""", (table,))
            return {r["column_name"] for r in rows}
        rows = self.rows(con, f"PRAGMA table_info({table})")
        return {r["name"] for r in rows}

    def init(self):
        with self.tx(True) as con:
            if self.url:
                con.execute("SELECT pg_advisory_xact_lock(90782411)")
            for statement in SCHEMA:
                self.query(con, statement)
            self.query(con, "CREATE INDEX IF NOT EXISTS attendance_day_idx ON attendance(day)")
            self.query(con, "CREATE INDEX IF NOT EXISTS attendance_open_idx ON attendance(employee_id,punch_out)")
            # Reuse legacy records without dropping any tables or columns.
            cols = self.columns(con, "settings")
            if "payable_days" in cols:
                self.query(con, """INSERT INTO settings(id,company,shift_start,full_hours,half_hours,payable_days)
                            VALUES(1,'Bright Office','09:30',8,4,26) ON CONFLICT(id) DO NOTHING""")
            else:
                self.query(con, """INSERT INTO settings(id,company,shift_start)
                            VALUES(1,'Bright Office','09:30') ON CONFLICT(id) DO NOTHING""")
            # Rename the old default office name already saved in an existing database.
            self.query(con, "UPDATE settings SET company='Bright Office' WHERE company='Neel Office'")
            cols = self.columns(con, "settings")
            if "shift_end" not in cols:
                self.query(con, "ALTER TABLE settings ADD COLUMN shift_end TEXT NOT NULL DEFAULT '18:00'")
            if "radius_m" not in cols:
                self.query(con, "ALTER TABLE settings ADD COLUMN radius_m INTEGER NOT NULL DEFAULT 200")

    def config(self):
        with self.tx() as con:
            return self.one(con, "SELECT id,company,shift_start,shift_end,radius_m FROM settings WHERE id=1")

    def save_settings(self, company, shift_start, shift_end=None, radius_m=None):
        """shift_end and radius_m keep their saved values when omitted."""
        if not company.strip():
            raise AppError("Enter the office name.")
        current = self.config()
        shift_end = current["shift_end"] if shift_end is None else shift_end
        radius_m = current["radius_m"] if radius_m is None else int(radius_m)
        for value in (shift_start, shift_end):
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                raise AppError("Choose a valid office time.")
        if shift_end <= shift_start:
            raise AppError("Office end time must be after the start time.")
        if not 20 <= radius_m <= 5000:
            raise AppError("Allowed distance must be between 20 and 5000 meters.")
        with self.tx(True) as con:
            self.query(con, "UPDATE settings SET company=?,shift_start=?,shift_end=?,radius_m=? WHERE id=1",
                       (company.strip()[:120], shift_start, shift_end, radius_m))

    def employees(self):
        with self.tx() as con:
            return self.rows(con, "SELECT id,name,role,active FROM employees ORDER BY id")

    def employee(self, employee_id):
        with self.tx() as con:
            return self.one(con, "SELECT id,name,role,active FROM employees WHERE id=?", (employee_id,))

    def save_employee(self, employee_id, name, role, pin, active=True, existing=False):
        code = normalize_id(employee_id)
        if not name.strip():
            raise AppError("Enter the employee name.")
        if (not existing or pin) and not re.fullmatch(r"\d{6,12}", pin):
            raise AppError("Employee PIN must be 6–12 digits.")
        with self.tx(True) as con:
            old = self.one(con, "SELECT id,pin_hash FROM employees WHERE id=?" + (" FOR UPDATE" if self.url else ""), (code,))
            if old and not existing:
                raise AppError("This employee ID already exists.")
            if existing and not old:
                raise AppError("This employee no longer exists.")
            secure_pin = pin_hash(pin) if pin else old["pin_hash"]
            if old:
                self.query(con, "UPDATE employees SET name=?,role=?,pin_hash=?,active=? WHERE id=?",
                           (name.strip()[:120], role.strip()[:100], secure_pin, int(active), code))
            elif "salary_type" in self.columns(con, "employees"):
                # Existing first-version databases have two required legacy columns.
                # Supply neutral values only when inserting a new employee; never
                # read or overwrite the former financial fields on existing records.
                self.query(con, """INSERT INTO employees(id,name,role,pin_hash,active,salary_type,rate)
                    VALUES(?,?,?,?,?,'daily',0)""",
                    (code,name.strip()[:120],role.strip()[:100],secure_pin,int(active)))
            else:
                self.query(con, """INSERT INTO employees(id,name,role,pin_hash,active)
                    VALUES(?,?,?,?,?)""",
                    (code,name.strip()[:120],role.strip()[:100],secure_pin,int(active)))

    def _auth(self, identity, verdict):
        """Serialize attempts by identity and commit failures before reporting them."""
        ts = now_ts()
        with self.tx(True) as con:
            if self.url:
                self.query(con, "SELECT pg_advisory_xact_lock(hashtext(?))", (identity,))
            prior = self.one(con, "SELECT * FROM attempts WHERE identity=?", (identity,))
            if prior and ts - prior["started"] < 900 and prior["count"] >= 8:
                return False, "Too many attempts. Try again in 15 minutes."
            if verdict(con):
                self.query(con, "DELETE FROM attempts WHERE identity=?", (identity,))
                return True, ""
            count = prior["count"] + 1 if prior and ts - prior["started"] < 900 else 1
            started = prior["started"] if count > 1 else ts
            self.query(con, """INSERT INTO attempts(identity,count,started) VALUES(?,?,?)
                ON CONFLICT(identity) DO UPDATE SET count=excluded.count,started=excluded.started""", (identity, count, started))
            return False, "Incorrect ID or password/PIN."

    def authenticate_admin(self, entered, expected):
        if len(entered) > 256:
            return False, "Incorrect password."
        return self._auth("admin", lambda _: hmac.compare_digest(entered.encode(), expected.encode()))

    def authenticate_employee(self, employee_id, pin):
        try:
            code = normalize_id(employee_id)
        except AppError:
            return False, "Incorrect ID or password/PIN."
        if len(pin) > 30:
            return False, "Incorrect ID or password/PIN."
        # A single unknown-ID bucket avoids creating unlimited DB rows.
        employee = self.employee(code)
        identity = "emp:" + code if employee else "emp:unknown"
        def verdict(con):
            e = self.one(con, "SELECT pin_hash,active FROM employees WHERE id=?", (code,))
            return bool(e and e["active"] and verify_pin(pin, e["pin_hash"]))
        return self._auth(identity, verdict)

    def records(self, month=None, employee_id=None, day=None, limit=None):
        clauses, args = [], []
        if month:
            clauses.append("day LIKE ?")
            args.append(validate_month(month) + "%")
        if day:
            clauses.append("day=?")
            args.append(validate_day(day))
        if employee_id:
            clauses.append("employee_id=?")
            args.append(employee_id)
        sql = "SELECT * FROM attendance" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY day DESC,punch_in DESC"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(max(1,min(int(limit),366)))
        with self.tx() as con:
            return self.rows(con, sql, tuple(args))

    def open_records(self):
        with self.tx() as con:
            return self.rows(con, "SELECT * FROM attendance WHERE punch_out IS NULL ORDER BY punch_in")

    def employee_status(self, employee_id, ts=None):
        today = local_day(ts)
        with self.tx() as con:
            open_record = self.one(con, "SELECT * FROM attendance WHERE employee_id=? AND punch_out IS NULL ORDER BY punch_in DESC LIMIT 1", (employee_id,))
            today_record = self.one(con, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (employee_id,today))
            return open_record, today_record

    def punch(self, employee_id, kind, ts=None):
        requested_ts = ts
        with self.tx(True) as con:
            e = self.one(con, "SELECT id,active FROM employees WHERE id=?" + (" FOR UPDATE" if self.url else ""), (employee_id,))
            if not e or not e["active"]:
                raise AppError("Employee is inactive. Contact the office owner.")
            ts = now_ts() if requested_ts is None else int(requested_ts)
            today = local_day(ts)
            open_record = self.one(con, "SELECT * FROM attendance WHERE employee_id=? AND punch_out IS NULL ORDER BY punch_in DESC LIMIT 1", (employee_id,))
            if kind == "in":
                if open_record:
                    raise AppError("An earlier punch-in is still open. Punch out first or contact admin.")
                if self.one(con, "SELECT day FROM attendance WHERE employee_id=? AND day=?", (employee_id,today)):
                    raise AppError("Attendance is already completed for today.")
                if self.one(con, "SELECT day FROM attendance WHERE employee_id=? AND punch_out>? AND punch_in<=?", (employee_id,ts,ts)):
                    raise AppError("A previous recorded shift overlaps this time. Contact admin.")
                self.query(con, "INSERT INTO attendance(employee_id,day,punch_in) VALUES(?,?,?)", (employee_id,today,ts))
            elif kind == "out":
                if not open_record or ts < open_record["punch_in"]:
                    raise AppError("There is no open punch-in to close.")
                if ts-open_record["punch_in"]>86400:
                    raise AppError("This shift is open for over 24 hours. Ask admin to correct the actual punch-out time.")
                self.query(con, "UPDATE attendance SET punch_out=? WHERE employee_id=? AND day=? AND punch_out IS NULL",
                            (ts,employee_id,open_record["day"]))
            else:
                raise AppError("Invalid punch action.")
        return ts

    def correct(self, employee_id, day, punch_in, punch_out, reason):
        day = validate_day(day)
        if not reason.strip():
            raise AppError("A reason is required for attendance corrections.")
        if local_day(punch_in) != day or (punch_out is not None and punch_out < punch_in):
            raise AppError("Punch times do not match the selected date/order.")
        if punch_out is not None and punch_out-punch_in>86400:
            raise AppError("A corrected shift cannot exceed 24 hours. Verify the actual dates and times.")
        if punch_in > now_ts() or (punch_out is not None and punch_out > now_ts()):
            raise AppError("Attendance cannot be recorded in the future.")
        with self.tx(True) as con:
            e = self.one(con, "SELECT id FROM employees WHERE id=?" + (" FOR UPDATE" if self.url else ""), (employee_id,))
            if not e:
                raise AppError("Unknown employee.")
            old = self.one(con, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (employee_id, day))
            if punch_out is None and self.one(con, "SELECT day FROM attendance WHERE employee_id=? AND day<>? AND punch_out IS NULL", (employee_id,day)):
                raise AppError("Another open shift already exists.")
            end_bound = int(punch_out) if punch_out is not None else 9223372036854775807
            overlap = self.one(con, """SELECT day FROM attendance WHERE employee_id=? AND day<>?
                AND punch_in<? AND (punch_out IS NULL OR punch_out>?) LIMIT 1""",
                (employee_id,day,end_bound,int(punch_in)))
            if overlap:
                raise AppError("This correction overlaps another attendance record ("+overlap["day"]+"). Review both shifts.")
            note = reason.strip()[:300]
            self.query(con, """INSERT INTO attendance(employee_id,day,punch_in,punch_out,updated_note)
                VALUES(?,?,?,?,?) ON CONFLICT(employee_id,day) DO UPDATE SET punch_in=excluded.punch_in,
                punch_out=excluded.punch_out,updated_note=excluded.updated_note""",
                (employee_id,day,int(punch_in),int(punch_out) if punch_out is not None else None,note))
            self._audit(con,"Attendance correction",employee_id, f"{day}: previous {fmt_datetime(old['punch_in']) if old else 'none'} / {fmt_datetime(old['punch_out']) if old else 'none'}; new {fmt_datetime(punch_in)} / {fmt_datetime(punch_out)}; reason: {note}")

    def _audit(self, con, category, employee_id, detail):
        self.query(con, "INSERT INTO audit(event_id,happened_at,category,employee_id,detail) VALUES(?,?,?,?,?)",
                   (secrets.token_hex(16),now_ts(),category,employee_id,detail[:1000]))

    def audit(self):
        with self.tx() as con:
            return self.rows(con, "SELECT * FROM audit WHERE category='Attendance correction' ORDER BY happened_at DESC LIMIT 300")

