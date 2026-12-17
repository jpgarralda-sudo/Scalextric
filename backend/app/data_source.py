"""Where the API reads and writes its data: the CSV files in data/ or the database.

Both sources expose the same methods. DATA_SOURCE picks one ("csv" by default).
"""

import csv
import json
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import psycopg
from psycopg import sql
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.passwords import hash_password

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"  # ignored by git
DATA_DIR = ROOT / "data"


# What the API may show about a user: never the password hash
USER_FIELDS = ("id", "username", "first_name", "last_name", "is_admin")
# What the admin screen shows about a user: still never the hash
ADMIN_USER_FIELDS = ("id", "username", "first_name", "last_name", "email", "is_admin", "active")


def _changed(current: dict, changes: dict) -> dict:
    """Only the fields whose value is really different: those are what audit_log keeps."""
    return {k: v for k, v in changes.items() if current[k] != v}


# Calls this recent are on the map; older ones stay in the history (nothing is deleted)
RECENT = timedelta(hours=24)

# A vehicle on an emergency cannot be retired
BUSY_STATUSES = ("en_route", "on_scene", "returning")
# Leaving the base (AT_BASE -> GOING_OUT) needs no open breakdown, a valid ITV and the minimum crew.
# A vehicle already out is not stopped: someone leaving its crew mid-emergency does not strand it.
GOING_OUT = ("en_route", "on_scene")
AT_BASE = ("available", "out_of_service")


def _plan_update(current: dict, changes: dict) -> tuple[dict, str | None]:
    """Fields that really change, and "retired"/"restored" when the edit flips the retired mark."""
    changes = dict(changes)
    retired = changes.pop("retired", None)
    flip = None
    if retired is True and current["retired_at"] is None:
        flip = "retired"
    elif retired is False and current["retired_at"] is not None:
        flip = "restored"
    return _changed(current, changes), flip


def _plan_close(current: dict, changes: dict) -> tuple[dict, str | None]:
    """Like _plan_update, for maintenance records: they are closed and reopened, not retired."""
    changes = dict(changes)
    closed = changes.pop("closed", None)
    flip = None
    if closed is True and current["closed_at"] is None:
        flip = "closed"
    elif closed is False and current["closed_at"] is not None:
        flip = "reopened"
    return _changed(current, changes), flip


def _check_dispatch(incident: dict, vehicle: dict, assigned: bool) -> None:
    """Why a vehicle cannot be sent to an incident; shared by both sources."""
    if incident["closed_at"] is not None:
        raise Conflict("incident_closed")
    if incident["verification_status"] == "dismissed":
        raise Conflict("incident_dismissed")
    if vehicle["retired_at"] is not None:
        raise Conflict("vehicle_retired")
    if assigned:
        raise Conflict("vehicle_assigned")
    if vehicle["status"] != "available":
        raise Conflict("vehicle_not_available")
    if vehicle["blocked_by"]:
        raise Conflict("vehicle_blocked")
    if vehicle["crew_count"] < vehicle["min_crew"]:
        raise Conflict("crew_incomplete")


class Conflict(Exception):
    """A unique value is already taken; `code` is the API error code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Missing(Exception):
    """A referenced row does not exist; `code` is the API error code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _default_radius(fields: dict) -> float | None:
    """A placed point is exact (0); an incident with no position has no radius either."""
    return None if fields.get("lat") is None else 0


def _relocation(incident: dict, lat, lon, radius_m, municipality: str | None) -> dict | None:
    """audit_log details of moving an incident, or None if nothing changes. municipality None keeps it."""
    old, new = [incident["lat"], incident["lon"], incident["radius_m"]], [lat, lon, radius_m]
    details = {"from": old, "to": new} if old != new else {}
    if municipality and municipality != incident["municipality"]:
        details["municipality"] = [incident["municipality"], municipality]
    return details or None


def _as_json(details: dict | None) -> dict | None:
    """audit_log details as stored in jsonb: dates become ISO text."""
    return json.loads(json.dumps(details, default=str)) if details else None


def _status_details(old: str, new: str, municipality_code: str | None) -> dict:
    """What audit_log keeps about a status change; a dispatch also keeps where it went."""
    details = {"from": old, "to": new}
    if municipality_code:
        details["municipality_code"] = municipality_code
    return details


def _check_verification(incident: dict, status: str) -> None:
    """A closed incident keeps its verification, and asking for the current status changes nothing."""
    if incident["closed_at"] is not None:
        raise Conflict("incident_closed")
    if incident["verification_status"] == status:
        raise Conflict("same_status")


def _verification_fields(status: str, source: str | None, actor: str, now: datetime) -> dict:
    """What an incident stores after a verification change; the history stays in audit_log."""
    if status == "unverified":
        return {"verification_status": status, "verification_source": None, "verified_by": None,
                "verified_at": None}
    return {"verification_status": status, "verification_source": source if status == "confirmed" else None,
            "verified_by": actor, "verified_at": now}


def _available_after(item: dict, quantity: int) -> int:
    """Units left in the store after a movement; shared by both sources."""
    if item["retired_at"] is not None:
        raise Conflict("equipment_retired")
    available = item["available_quantity"] + quantity
    if available < 0:
        raise Conflict("insufficient_stock")
    if available > item["total_quantity"]:
        raise Conflict("exceeds_total")
    return available


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class CsvSource:
    """Reads data/*.csv once; changes live in memory and are lost on restart.

    Ids follow the row order of each file, the order T13 should load them in.
    """

    def __init__(self, data_dir: Path = DATA_DIR):
        self._data_dir = data_dir
        # No users file on purpose (no passwords in the repo); tests add them with add_user
        self._users: dict[str, dict] = {}
        self._sessions: dict[str, dict] = {}
        self.audit: list[dict] = []  # audit_log rows, in memory
        self._bases = [
            {"id": i, "name": row["name"], "municipality_code": row["municipality_code"] or None,
             "lat": float(row["lat"]), "lon": float(row["lon"]), "retired_at": None}
            for i, row in enumerate(_read_csv(data_dir / "bases.csv"), 1)
        ]
        base_ids = {base["name"]: base["id"] for base in self._bases}
        self._vehicles = {}
        for i, row in enumerate(_read_csv(data_dir / "vehicles.csv"), 1):
            if row["base"] and row["base"] not in base_ids:
                raise ValueError(f"vehicles.csv: unknown base {row['base']!r} for {row['call_sign']}")
            self._vehicles[i] = {
                "id": i,
                "call_sign": row["call_sign"],
                "type": row["type"],
                "status": row["status"],
                "base_id": base_ids.get(row["base"]),
                "min_crew": int(row["min_crew"]),
                "crew_count": 0,  # set by _recount
                "water_capacity_l": int(row["water_capacity_l"]),
                "fuel_percent": int(row["fuel_percent"]),
                "retired_at": None,
            }
        vehicle_ids = {v["call_sign"]: v["id"] for v in self._vehicles.values()}
        self._personnel = {
            i: {"id": i, "call_sign": row["call_sign"], "role": row["role"], "shift": row["shift"],
                "base_id": base_ids.get(row["base"]), "vehicle_id": vehicle_ids.get(row["vehicle"]),
                "status": row["status"], "retired_at": None}
            for i, row in enumerate(_read_csv(data_dir / "personnel.csv"), 1)
        }
        self._equipment: dict[int, dict] = {}  # no CSV: it starts empty, like the database
        self._maintenance: dict[int, dict] = {}  # same
        self._incidents: dict[int, dict] = {}  # same
        self._road_closures: dict[int, dict] = {}  # starts empty, like the database
        self._assignments: dict[int, dict] = {}  # same
        self._calls: list[dict] = []  # arrive through POST /api/calls; calls.json is the simulator's script
        self._recount()

    def _recount(self) -> None:
        """Crew of each vehicle (people in use; retired ones no longer count) and what blocks it."""
        crew = Counter(p["vehicle_id"] for p in self._personnel.values() if p["retired_at"] is None)
        for vehicle in self._vehicles.values():
            vehicle["crew_count"] = crew[vehicle["id"]]
            records = sorted((m for m in self._maintenance.values() if m["vehicle_id"] == vehicle["id"]),
                             key=lambda m: (m["opened_at"], m["id"]))
            itv = [m["itv_expiry_date"] for m in records if m["itv_expiry_date"] is not None]
            vehicle["blocked_by"] = (
                ["breakdown"] * any(m["kind"] == "breakdown" and m["closed_at"] is None for m in records)
                + ["itv_expired"] * bool(itv and itv[-1] < date.today())
            )

    def add_user(self, username: str, password: str, *, is_admin: bool = False, active: bool = True,
                 first_name: str = "Prueba", last_name: str = "Simulada") -> dict:
        user = {"id": len(self._users) + 1, "username": username, "password_hash": hash_password(password),
                "first_name": first_name, "last_name": last_name, "email": f"{username.lower()}@example.com",
                "is_admin": is_admin, "active": active}
        self._users[username] = user
        return user

    def _user_by_id(self, user_id: int) -> dict | None:
        return next((u for u in self._users.values() if u["id"] == user_id), None)

    def _check_email(self, email: str, user_id: int | None = None) -> None:
        if any(u["email"] == email and u["id"] != user_id for u in self._users.values()):
            raise Conflict("email_taken")

    def list_users(self) -> list[dict]:
        return [{k: u[k] for k in ADMIN_USER_FIELDS} for u in sorted(self._users.values(), key=lambda u: u["id"])]

    def create_user(self, fields: dict, password_hash: str, actor: str, reason: str | None = None) -> dict:
        if fields["username"] in self._users:
            raise Conflict("username_taken")
        self._check_email(fields["email"])
        user = {**fields, "id": len(self._users) + 1, "password_hash": password_hash}
        self._users[user["username"]] = user
        self.log(actor, "user.created", "user", user["id"], reason=reason)
        return {k: user[k] for k in ADMIN_USER_FIELDS}

    def update_user(self, user_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        user = self._user_by_id(user_id)
        if user is None:
            return None
        changes = _changed(user, changes)
        if "email" in changes:
            self._check_email(changes["email"], user_id)
        if changes:
            user.update(changes)
            self.log(actor, "user.updated", "user", user_id, details=changes, reason=reason)
        return {k: user[k] for k in ADMIN_USER_FIELDS}

    def set_password(self, user_id: int, password_hash: str, actor: str, reason: str | None = None) -> bool:
        user = self._user_by_id(user_id)
        if user is None:
            return False
        user["password_hash"] = password_hash
        self._sessions = {k: v for k, v in self._sessions.items() if v["user_id"] != user_id}
        self.log(actor, "user.password_changed", "user", user_id, reason=reason)
        return True

    def list_audit(self, actor: str | None = None, limit: int = 200) -> list[dict]:
        rows = [{"id": i, **e} for i, e in enumerate(self.audit, 1) if actor is None or e["actor"] == actor]
        return rows[::-1][:limit]

    def find_user(self, username: str) -> dict | None:
        return self._users.get(username)

    def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None:
        now = datetime.now(timezone.utc)
        self._sessions = {k: v for k, v in self._sessions.items() if v["expires_at"] > now}
        self._sessions[token_hash] = {"user_id": user_id, "expires_at": expires_at}

    def session_user(self, token_hash: str) -> dict | None:
        session = self._sessions.get(token_hash)
        if session is None or session["expires_at"] <= datetime.now(timezone.utc):
            return None
        user = next((u for u in self._users.values() if u["id"] == session["user_id"]), None)
        return {k: user[k] for k in USER_FIELDS} if user and user["active"] else None

    def delete_session(self, token_hash: str) -> None:
        self._sessions.pop(token_hash, None)

    def list_municipalities(self) -> list[dict]:
        return [{"ine_code": row["ine_code"], "name": row["name"], "lat": float(row["lat"]), "lon": float(row["lon"])}
                for row in _read_csv(self._data_dir / "municipalities.csv")]

    def list_localities(self) -> list[dict]:
        # Villages that belong to a municipality (type "locality" in the gazetteer)
        return [{"ine_code": row["ine_code"], "name": row["name"], "municipality": row["municipality"],
                 "lat": float(row["lat"]), "lon": float(row["lon"])}
                for row in _read_csv(self._data_dir / "gazetteer.csv") if row["type"] == "locality"]

    def list_bases(self, include_retired: bool = False) -> list[dict]:
        return [dict(b) for b in self._bases if include_retired or b["retired_at"] is None]

    def list_vehicles(self, status: str | None = None, include_retired: bool = False) -> list[dict]:
        self._recount()  # the ITV may have expired since the last change
        return [dict(v) for v in self._vehicles.values()
                if (status is None or v["status"] == status) and (include_retired or v["retired_at"] is None)]

    def _apply(self, kind: str, item: dict, changes: dict, actor: str, reason: str | None = None) -> dict:
        """Edit an in-memory base or vehicle and log it, like DbSource does in one transaction."""
        fields, flip = _plan_update(item, changes)
        if fields:
            item.update(fields)
            self.log(actor, f"{kind}.updated", kind, item["id"], details=fields, reason=reason)
        if flip:
            item["retired_at"] = datetime.now(timezone.utc) if flip == "retired" else None
            self.log(actor, f"{kind}.{flip}", kind, item["id"], reason=reason)
        return dict(item)

    def create_base(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        if any(b["name"] == fields["name"] for b in self._bases):
            raise Conflict("name_taken")
        base = {**fields, "id": len(self._bases) + 1, "retired_at": None}
        self._bases.append(base)
        self.log(actor, "base.created", "base", base["id"], reason=reason)
        return dict(base)

    def update_base(self, base_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        base = next((b for b in self._bases if b["id"] == base_id), None)
        if base is None:
            return None
        if any(b["name"] == changes.get("name") and b["id"] != base_id for b in self._bases):
            raise Conflict("name_taken")
        if _plan_update(base, changes)[1] == "retired":
            if any(v["base_id"] == base_id and v["retired_at"] is None for v in self._vehicles.values()):
                raise Conflict("base_has_vehicles")
            if any(p["base_id"] == base_id and p["retired_at"] is None for p in self._personnel.values()):
                raise Conflict("base_has_personnel")
        return self._apply("base", base, changes, actor, reason=reason)

    def create_vehicle(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        if any(v["call_sign"] == fields["call_sign"] for v in self._vehicles.values()):
            raise Conflict("call_sign_taken")
        vehicle = {**fields, "id": len(self._vehicles) + 1, "status": "available", "crew_count": 0,
                   "retired_at": None}
        self._vehicles[vehicle["id"]] = vehicle
        self._recount()
        self.log(actor, "vehicle.created", "vehicle", vehicle["id"], reason=reason)
        return dict(vehicle)

    def update_vehicle(self, vehicle_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        vehicle = self._vehicles.get(vehicle_id)
        if vehicle is None:
            return None
        if any(v["call_sign"] == changes.get("call_sign") and v["id"] != vehicle_id for v in self._vehicles.values()):
            raise Conflict("call_sign_taken")
        flip = _plan_update(vehicle, changes)[1]
        if flip == "retired" and vehicle["status"] in BUSY_STATUSES:
            raise Conflict("vehicle_busy")
        base_id = changes.get("base_id", vehicle["base_id"])
        if flip == "restored" and not any(b["id"] == base_id and b["retired_at"] is None for b in self._bases):
            raise Conflict("base_retired")
        return self._apply("vehicle", vehicle, changes, actor, reason=reason)

    def log(self, actor: str, action: str, entity_type: str, entity_id: int | None = None,
            reason: str | None = None, details: dict | None = None) -> None:
        self.audit.append({"actor": actor, "action": action, "entity_type": entity_type,
                           "entity_id": entity_id, "reason": reason, "details": _as_json(details),
                           "occurred_at": datetime.now(timezone.utc)})

    def failed_logins_since(self, username: str, since: datetime) -> int:
        mine = [e for e in self.audit if e["actor"] == username]
        start = max([since] + [e["occurred_at"] for e in mine if e["action"] == "auth.login"])
        return sum(e["action"] == "auth.login_failed" and e["occurred_at"] > start for e in mine)

    def list_personnel(self) -> list[dict]:
        return [dict(p) for p in self._personnel.values()]

    def create_personnel(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        if any(p["call_sign"] == fields["call_sign"] for p in self._personnel.values()):
            raise Conflict("call_sign_taken")
        person = {"vehicle_id": None, **fields, "id": len(self._personnel) + 1, "status": "available",
                  "retired_at": None}
        self._personnel[person["id"]] = person
        self.log(actor, "personnel.created", "personnel", person["id"], reason=reason)
        self._recount()
        return dict(person)

    def update_personnel(self, person_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        person = self._personnel.get(person_id)
        if person is None:
            return None
        if any(p["call_sign"] == changes.get("call_sign") and p["id"] != person_id for p in self._personnel.values()):
            raise Conflict("call_sign_taken")
        if _plan_update(person, changes)[1] == "restored":
            base_id = changes.get("base_id", person["base_id"])
            vehicle_id = changes.get("vehicle_id", person["vehicle_id"])
            if not any(b["id"] == base_id and b["retired_at"] is None for b in self._bases):
                raise Conflict("base_retired")
            if vehicle_id is not None and self._vehicles[vehicle_id]["retired_at"] is not None:
                raise Conflict("vehicle_retired")
        saved = self._apply("personnel", person, changes, actor, reason=reason)
        self._recount()
        return saved

    def list_calls(self, include_history: bool = False) -> list[dict]:
        since = datetime.now(timezone.utc) - RECENT
        return [dict(c) for c in sorted(self._calls, key=lambda c: (c["received_at"], c["id"]), reverse=True)
                if include_history or c["received_at"] >= since]

    def create_call(self, fields: dict, actor: str) -> dict:
        if any(c["code"] == fields["code"] for c in self._calls):
            raise Conflict("call_code_taken")
        call = {**fields, "id": len(self._calls) + 1, "observed_bearing": None, "extraction": None,
                "incident_id": None, "grouping_reason": None}
        self._calls.append(call)
        self.log(actor, "call.received", "call", call["id"])
        return dict(call)

    def seed_calls(self, calls: list[dict], actor: str, reason: str | None) -> int:
        """All or nothing: any code already taken stops the whole load."""
        taken = {c["code"] for c in self._calls}
        if any(call["code"] in taken for call in calls):
            raise Conflict("seed_already_loaded")
        for call in calls:
            self.create_call(call, actor)
        self.log(actor, "calls.seeded", "call", reason=reason, details={"count": len(calls)})
        return len(calls)

    def list_maintenance(self) -> list[dict]:
        return [dict(m) for m in self._maintenance.values()]

    def create_maintenance(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        record = {"notes": None, "next_check_date": None, "itv_expiry_date": None, **fields,
                  "id": len(self._maintenance) + 1, "opened_at": datetime.now(timezone.utc), "closed_at": None}
        self._maintenance[record["id"]] = record
        self.log(actor, "maintenance.created", "maintenance", record["id"], reason=reason)
        self._recount()
        return dict(record)

    def update_maintenance(self, record_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        record = self._maintenance.get(record_id)
        if record is None:
            return None
        fields, flip = _plan_close(record, changes)
        if fields:
            record.update(fields)
            self.log(actor, "maintenance.updated", "maintenance", record_id, details=fields, reason=reason)
        if flip:
            record["closed_at"] = datetime.now(timezone.utc) if flip == "closed" else None
            self.log(actor, f"maintenance.{flip}", "maintenance", record_id, reason=reason)
        self._recount()
        return dict(record)

    @staticmethod
    def _with_minimum(item: dict) -> dict:
        return {**item, "below_minimum": item["available_quantity"] < item["min_recommended"]}

    def list_equipment(self) -> list[dict]:
        return [self._with_minimum(e) for e in self._equipment.values()]

    def create_equipment(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        item = {"check_due_date": None, **fields, "id": len(self._equipment) + 1,
                "available_quantity": fields["total_quantity"], "retired_at": None}
        self._equipment[item["id"]] = item
        self.log(actor, "equipment.created", "equipment", item["id"], reason=reason)
        return self._with_minimum(item)

    def update_equipment(self, item_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        item = self._equipment.get(item_id)
        if item is None:
            return None
        out = item["total_quantity"] - item["available_quantity"]
        if changes.get("total_quantity", out) < out or (
                _plan_update(item, changes)[1] == "retired" and out > 0):
            raise Conflict("equipment_in_use")
        item["available_quantity"] = changes.get("total_quantity", item["total_quantity"]) - out
        return self._with_minimum(self._apply("equipment", item, changes, actor, reason=reason))

    def move_equipment(self, item_id: int, quantity: int, actor: str, reason: str | None = None) -> dict | None:
        item = self._equipment.get(item_id)
        if item is None:
            return None
        before = item["available_quantity"]
        item["available_quantity"] = _available_after(item, quantity)
        self.log(actor, "equipment.movement", "equipment", item_id, reason=reason,
                 details={"quantity": quantity, "from": before, "to": item["available_quantity"]})
        return self._with_minimum(item)

    def set_vehicle_status(self, vehicle_id: int, status: str, actor: str, reason: str | None = None,
                           municipality_code: str | None = None) -> dict | None:
        vehicle = self._vehicles.get(vehicle_id)
        if vehicle is None:
            return None
        if vehicle["retired_at"] is not None:
            raise Conflict("vehicle_retired")
        self._recount()
        if status in GOING_OUT and vehicle["status"] in AT_BASE:
            if vehicle["blocked_by"]:
                raise Conflict("vehicle_blocked")
            if vehicle["crew_count"] < vehicle["min_crew"]:
                raise Conflict("crew_incomplete")
        details = _status_details(vehicle["status"], status, municipality_code)
        vehicle["status"] = status
        self.log(actor, "vehicle.status_changed", "vehicle", vehicle_id, reason, details)
        if status in AT_BASE:  # back at base or out of service: it no longer works on an incident
            for assignment in self._active_assignments(vehicle_id=vehicle_id):
                self._release(assignment, actor, reason)
        return dict(vehicle)

    def _active_assignments(self, **match) -> list[dict]:
        return [a for a in self._assignments.values()
                if a["released_at"] is None and all(a[key] == value for key, value in match.items())]

    def _release(self, assignment: dict, actor: str, reason: str | None = None) -> None:
        assignment["released_at"] = datetime.now(timezone.utc)
        self.log(actor, "assignment.released", "assignment", assignment["id"], reason,
                 {"incident_id": assignment["incident_id"], "vehicle_id": assignment["vehicle_id"]})

    def list_assignments(self, active: bool = False) -> list[dict]:
        return [dict(a) for a in self._assignments.values() if not active or a["released_at"] is None]

    def assign_vehicle(self, incident_id: int, vehicle_id: int, actor: str) -> dict:
        incident, vehicle = self._incidents.get(incident_id), self._vehicles.get(vehicle_id)
        if incident is None:
            raise Missing("incident_not_found")
        if vehicle is None:
            raise Missing("vehicle_not_found")
        self._recount()
        _check_dispatch(incident, vehicle, bool(self._active_assignments(vehicle_id=vehicle_id)))
        assignment = {"id": len(self._assignments) + 1, "incident_id": incident_id, "vehicle_id": vehicle_id,
                      "personnel_id": None, "assigned_by": actor, "assigned_at": datetime.now(timezone.utc),
                      "released_at": None}
        self._assignments[assignment["id"]] = assignment
        self.log(actor, "assignment.created", "assignment", assignment["id"],
                 details={"incident_id": incident_id, "vehicle_id": vehicle_id})
        self.set_vehicle_status(vehicle_id, "en_route", actor)
        return dict(assignment)

    def release_assignment(self, assignment_id: int, actor: str) -> dict:
        assignment = self._assignments.get(assignment_id)
        if assignment is None:
            raise Missing("assignment_not_found")
        if assignment["released_at"] is not None:
            raise Conflict("already_released")
        self._release(assignment, actor)
        if self._vehicles[assignment["vehicle_id"]]["status"] in BUSY_STATUSES:
            self.set_vehicle_status(assignment["vehicle_id"], "available", actor)
        return dict(assignment)

    def list_incidents(self, include_closed: bool = False) -> list[dict]:
        return [dict(i) for i in sorted(self._incidents.values(), key=lambda i: i["id"], reverse=True)
                if include_closed or i["closed_at"] is None]

    def create_incident(self, fields: dict, actor: str, origin: str = "manual", details: dict | None = None) -> dict:
        incident = {"radius_m": _default_radius(fields), **fields, "id": len(self._incidents) + 1,
                    "origin": origin, "created_by": actor,
                    "created_at": datetime.now(timezone.utc), "verification_status": "unverified",
                    "verification_source": None, "verified_by": None, "verified_at": None,
                    "closed_at": None, "closed_by": None, "closure_reason": None}
        self._incidents[incident["id"]] = incident
        self.log(actor, "incident.created", "incident", incident["id"], details=details)
        return dict(incident)

    def relocate_incident(self, incident_id: int, lat: float | None, lon: float | None, radius_m: float | None,
                          actor: str, municipality: str | None = None) -> None:
        incident = self._incidents[incident_id]
        details = _relocation(incident, lat, lon, radius_m, municipality)
        if details:
            incident.update(lat=lat, lon=lon, radius_m=radius_m, municipality=municipality or incident["municipality"])
            self.log(actor, "incident.relocated", "incident", incident_id, details=details)

    def _call(self, call_id: int) -> dict | None:
        return next((c for c in self._calls if c["id"] == call_id), None)

    def save_extraction(self, call_id: int, extraction: dict, bearing: float | None) -> None:
        self._call(call_id).update(extraction=extraction, observed_bearing=bearing)

    def set_call_incident(self, call_id: int, incident_id: int | None, grouping_reason: str, actor: str,
                          action: str, reason: str | None = None, details: dict | None = None,
                          only_if_ungrouped: bool = False) -> dict | None:
        call = self._call(call_id)
        if call is None:
            return None
        if only_if_ungrouped and call["incident_id"] is not None:
            raise Conflict("call_already_grouped")
        call.update(incident_id=incident_id, grouping_reason=grouping_reason)
        self.log(actor, action, "call", call_id, reason, details)
        return dict(call)

    def verify_incident(self, incident_id: int, status: str, source: str | None, actor: str,
                        reason: str | None) -> dict | None:
        incident = self._incidents.get(incident_id)
        if incident is None:
            return None
        _check_verification(incident, status)
        details = {"from": incident["verification_status"], "to": status, "source": source}
        incident.update(_verification_fields(status, source, actor, datetime.now(timezone.utc)))
        self.log(actor, "incident.verified", "incident", incident_id, reason, details)
        return dict(incident)

    def close_incident(self, incident_id: int, actor: str, reason: str) -> dict | None:
        incident = self._incidents.get(incident_id)
        if incident is None:
            return None
        if incident["closed_at"] is not None:
            raise Conflict("incident_closed")
        incident.update(closed_at=datetime.now(timezone.utc), closed_by=actor, closure_reason=reason)
        self.log(actor, "incident.closed", "incident", incident_id, reason)
        for assignment in self._active_assignments(incident_id=incident_id):
            self.release_assignment(assignment["id"], actor)
        return dict(incident)

    def reopen_incident(self, incident_id: int, actor: str, reason: str) -> dict | None:
        incident = self._incidents.get(incident_id)
        if incident is None:
            return None
        if incident["closed_at"] is None:
            raise Conflict("incident_open")
        incident.update(closed_at=None, closed_by=None, closure_reason=None)
        self.log(actor, "incident.reopened", "incident", incident_id, reason)
        return dict(incident)

    def list_road_closures(self) -> list[dict]:
        return [dict(c) for c in sorted(self._road_closures.values(), key=lambda c: c["id"], reverse=True)]

    def create_road_closure(self, fields: dict, actor: str) -> dict:
        closure = {**fields, "id": len(self._road_closures) + 1, "verification_status": "unverified",
                   "verification_source": None, "verified_by": None, "verified_at": None,
                   "created_at": datetime.now(timezone.utc)}
        self._road_closures[closure["id"]] = closure
        self.log(actor, "road_closure.created", "road_closure", closure["id"], details={"call_id": fields["call_id"]})
        return dict(closure)

    def verify_road_closure(self, closure_id: int, status: str, source: str | None, actor: str,
                            reason: str | None) -> dict | None:
        closure = self._road_closures.get(closure_id)
        if closure is None:
            return None
        if closure["verification_status"] == status:
            raise Conflict("same_status")
        details = {"from": closure["verification_status"], "to": status, "source": source}
        closure.update(_verification_fields(status, source, actor, datetime.now(timezone.utc)))
        self.log(actor, "road_closure.verified", "road_closure", closure_id, reason, details)
        return dict(closure)


_LAT_LON = (
    "extensions.st_y(location::extensions.geometry) AS lat, "
    "extensions.st_x(location::extensions.geometry) AS lon"
)

_USER_SELECT = "SELECT " + ", ".join(ADMIN_USER_FIELDS) + " FROM users"


# Unique constraints (Postgres default names) and the API code for each
_UNIQUE_CODES = {"users_username_key": "username_taken", "users_email_key": "email_taken",
                 "bases_name_key": "name_taken", "vehicles_call_sign_key": "call_sign_taken",
                 "personnel_call_sign_key": "call_sign_taken", "calls_code_key": "call_code_taken"}


def _taken(error: psycopg.errors.UniqueViolation) -> str:
    return _UNIQUE_CODES.get(error.diag.constraint_name or "", "duplicate")


_PERSONNEL_SELECT = "SELECT id, call_sign, role, shift, base_id, vehicle_id, status, retired_at FROM personnel"
_EQUIPMENT_SELECT = (
    "SELECT id, type, total_quantity, available_quantity, min_recommended,"
    " available_quantity < min_recommended AS below_minimum, location, check_due_date, retired_at FROM equipment"
)
_BASE_SELECT = "SELECT id, name, municipality_code, " + _LAT_LON + ", retired_at FROM bases"
_POINT = "extensions.st_setsrid(extensions.st_makepoint(%(lon)s, %(lat)s), 4326)::extensions.geography"
_CALL_SELECT = (
    "SELECT id, code, received_at, text,"
    " extensions.st_y(caller_location::extensions.geometry) AS caller_lat,"
    " extensions.st_x(caller_location::extensions.geometry) AS caller_lon,"
    " observed_bearing, extraction, incident_id, grouping_reason FROM calls"
)


_VEHICLE_SELECT = """
    SELECT v.id, v.call_sign, v.type, v.status, v.base_id, v.min_crew,
           (SELECT count(*) FROM personnel p WHERE p.vehicle_id = v.id AND p.retired_at IS NULL)::int AS crew_count,
           v.water_capacity_l, v.fuel_percent, v.retired_at,
           array_remove(ARRAY[
               CASE WHEN EXISTS (SELECT 1 FROM maintenance_records m WHERE m.vehicle_id = v.id
                                 AND m.kind = 'breakdown' AND m.closed_at IS NULL) THEN 'breakdown' END,
               -- shortcut: current_date is the database's (UTC) day, so the ITV ends at 01:00 Spanish time;
               -- use (now() AT TIME ZONE 'Europe/Madrid')::date if that hour matters
               CASE WHEN (SELECT m.itv_expiry_date FROM maintenance_records m
                          WHERE m.vehicle_id = v.id AND m.itv_expiry_date IS NOT NULL
                          ORDER BY m.opened_at DESC, m.id DESC LIMIT 1) < current_date THEN 'itv_expired' END
           ], NULL) AS blocked_by
    FROM vehicles v
"""

_INCIDENT_SELECT = (
    "SELECT id, event_type, custom_type, municipality, description,"
    " extensions.st_y(estimated_zone::extensions.geometry) AS lat,"
    " extensions.st_x(estimated_zone::extensions.geometry) AS lon,"
    " estimated_radius_m::float8 AS radius_m,"
    " origin, created_by, created_at, verification_status, verification_source, verified_by, verified_at,"
    " closed_at, closed_by, closure_reason FROM incidents"
)

# segment comes back as a GeoJSON dict ([lon, lat]), the same shape the API receives
_ROAD_CLOSURE_SELECT = (
    "SELECT id, description, extensions.st_asgeojson(segment::extensions.geometry)::json AS segment,"
    " call_id, verification_status, verification_source, verified_by, verified_at, created_at FROM road_closures"
)

_ASSIGNMENT_SELECT = (
    "SELECT id, incident_id, vehicle_id, personnel_id, assigned_by, assigned_at, released_at FROM assignments"
)

_MAINTENANCE_SELECT = (
    "SELECT id, vehicle_id, kind, opened_at, closed_at, next_check_date, itv_expiry_date, notes"
    " FROM maintenance_records"
)


class DbSource:
    """Reads and writes the database at DATABASE_URL (Supabase, direct connection)."""

    def __init__(self, url: str):
        self._url = url

    def _connect(self):
        # shortcut: one connection per request, no pool; add psycopg_pool if load grows.
        # prepare_threshold=None keeps it working behind Supabase's poolers.
        return psycopg.connect(self._url, row_factory=dict_row, prepare_threshold=None)

    def find_user(self, username: str) -> dict | None:
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, username, password_hash, first_name, last_name, is_admin, active"
                " FROM users WHERE username = %s", (username,)
            ).fetchone()

    def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
            conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                         (token_hash, user_id, expires_at))

    def session_user(self, token_hash: str) -> dict | None:
        with self._connect() as conn:
            return conn.execute(
                "SELECT u.id, u.username, u.first_name, u.last_name, u.is_admin"
                " FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE s.token_hash = %s AND s.expires_at > now() AND u.active", (token_hash,)
            ).fetchone()

    def delete_session(self, token_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))

    def list_municipalities(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT ine_code, name, " + _LAT_LON + " FROM municipalities ORDER BY ine_code"
            ).fetchall()

    def list_localities(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT ine_code, name, municipality, " + _LAT_LON
                + " FROM gazetteer WHERE type = 'locality' ORDER BY ine_code"
            ).fetchall()

    def list_bases(self, include_retired: bool = False) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                _BASE_SELECT + " WHERE %(all)s OR retired_at IS NULL ORDER BY id", {"all": include_retired}
            ).fetchall()

    def list_vehicles(self, status: str | None = None, include_retired: bool = False) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                _VEHICLE_SELECT + " WHERE (%(status)s::text IS NULL OR v.status = %(status)s)"
                " AND (%(all)s OR v.retired_at IS NULL) ORDER BY v.id",
                {"status": status, "all": include_retired},
            ).fetchall()

    def _apply(self, conn, kind: str, table: str, current: dict, changes: dict, actor: str,
               extra_sql: list | None = None, reason: str | None = None) -> None:
        """Write the changed columns, the retired mark and their audit_log rows (caller's transaction)."""
        fields, flip = _plan_update(current, changes)
        columns = {k: v for k, v in fields.items() if k not in ("lat", "lon")}
        sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in columns] + (extra_sql or [])
        values = list(columns.values())
        if flip:
            sets.append(sql.SQL("retired_at = " + ("now()" if flip == "retired" else "NULL")))
        if sets:
            conn.execute(sql.SQL("UPDATE {} SET {} WHERE id = %s").format(sql.Identifier(table), sql.SQL(", ").join(sets)),
                         [*values, current["id"]])
        if fields:
            self._log(conn, actor, f"{kind}.updated", kind, current["id"], details=fields, reason=reason)
        if flip:
            self._log(conn, actor, f"{kind}.{flip}", kind, current["id"], reason=reason)

    def create_base(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        try:
            with self._connect() as conn:
                base_id = conn.execute(
                    "INSERT INTO bases (name, municipality_code, location)"
                    " VALUES (%(name)s, %(municipality_code)s, " + _POINT + ") RETURNING id", fields
                ).fetchone()["id"]
                self._log(conn, actor, "base.created", "base", base_id, reason=reason)
                return conn.execute(_BASE_SELECT + " WHERE id = %s", (base_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def update_base(self, base_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        try:
            with self._connect() as conn:
                base = conn.execute(_BASE_SELECT + " WHERE id = %s FOR UPDATE", (base_id,)).fetchone()
                if base is None:
                    return None
                fields, flip = _plan_update(base, changes)
                if flip == "retired":
                    for table, code in (("vehicles", "base_has_vehicles"), ("personnel", "base_has_personnel")):
                        if conn.execute(sql.SQL("SELECT 1 FROM {} WHERE base_id = %s AND retired_at IS NULL")
                                        .format(sql.Identifier(table)), (base_id,)).fetchone():
                            raise Conflict(code)
                # The point is rebuilt from the new coordinates, falling back to the current ones
                moved = [] if not ({"lat", "lon"} & fields.keys()) else [sql.SQL(
                    "location = extensions.st_setsrid(extensions.st_makepoint({}, {}), 4326)::extensions.geography"
                ).format(sql.Literal(fields.get("lon", base["lon"])), sql.Literal(fields.get("lat", base["lat"])))]
                self._apply(conn, "base", "bases", base, changes, actor, moved, reason=reason)
                return conn.execute(_BASE_SELECT + " WHERE id = %s", (base_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def create_vehicle(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        try:
            with self._connect() as conn:
                vehicle_id = conn.execute(
                    "INSERT INTO vehicles (call_sign, type, min_crew, water_capacity_l, fuel_percent, base_id)"
                    " VALUES (%(call_sign)s, %(type)s, %(min_crew)s, %(water_capacity_l)s, %(fuel_percent)s,"
                    " %(base_id)s) RETURNING id", fields
                ).fetchone()["id"]
                self._log(conn, actor, "vehicle.created", "vehicle", vehicle_id, reason=reason)
                return conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def update_vehicle(self, vehicle_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        try:
            with self._connect() as conn:
                vehicle = conn.execute(
                    "SELECT id, call_sign, type, status, base_id, min_crew, water_capacity_l, fuel_percent, retired_at"
                    " FROM vehicles WHERE id = %s FOR UPDATE", (vehicle_id,)).fetchone()
                if vehicle is None:
                    return None
                flip = _plan_update(vehicle, changes)[1]
                if flip == "retired" and vehicle["status"] in BUSY_STATUSES:
                    raise Conflict("vehicle_busy")
                # A vehicle back in use needs a base in use (its own or the one it moves to)
                if flip == "restored" and not conn.execute(
                        "SELECT 1 FROM bases WHERE id = %s AND retired_at IS NULL",
                        (changes.get("base_id", vehicle["base_id"]),)).fetchone():
                    raise Conflict("base_retired")
                self._apply(conn, "vehicle", "vehicles", vehicle, changes, actor, reason=reason)
                return conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def list_personnel(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_PERSONNEL_SELECT + " ORDER BY id").fetchall()

    def create_personnel(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        try:
            with self._connect() as conn:
                person_id = conn.execute(
                    "INSERT INTO personnel (call_sign, role, shift, base_id, vehicle_id)"
                    " VALUES (%(call_sign)s, %(role)s, %(shift)s, %(base_id)s, %(vehicle_id)s) RETURNING id",
                    {"vehicle_id": None, **fields},
                ).fetchone()["id"]
                self._log(conn, actor, "personnel.created", "personnel", person_id, reason=reason)
                return conn.execute(_PERSONNEL_SELECT + " WHERE id = %s", (person_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def update_personnel(self, person_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        try:
            with self._connect() as conn:
                person = conn.execute(_PERSONNEL_SELECT + " WHERE id = %s FOR UPDATE", (person_id,)).fetchone()
                if person is None:
                    return None
                if _plan_update(person, changes)[1] == "restored":
                    base_id = changes.get("base_id", person["base_id"])
                    vehicle_id = changes.get("vehicle_id", person["vehicle_id"])
                    if not conn.execute("SELECT 1 FROM bases WHERE id = %s AND retired_at IS NULL",
                                        (base_id,)).fetchone():
                        raise Conflict("base_retired")
                    if vehicle_id is not None and conn.execute(
                            "SELECT retired_at FROM vehicles WHERE id = %s", (vehicle_id,)).fetchone()["retired_at"]:
                        raise Conflict("vehicle_retired")
                self._apply(conn, "personnel", "personnel", person, changes, actor, reason=reason)
                return conn.execute(_PERSONNEL_SELECT + " WHERE id = %s", (person_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def list_calls(self, include_history: bool = False) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                _CALL_SELECT + " WHERE %(all)s OR received_at >= now() - %(recent)s"
                " ORDER BY received_at DESC, id DESC", {"all": include_history, "recent": RECENT}
            ).fetchall()

    def create_call(self, fields: dict, actor: str) -> dict:
        try:
            with self._connect() as conn:  # the call and its audit_log row in one transaction
                # PostGIS functions return NULL on NULL input: no position means an empty caller_location
                call_id = conn.execute(
                    "INSERT INTO calls (code, received_at, text, caller_location)"
                    " VALUES (%(code)s, %(received_at)s, %(text)s, " + _POINT + ") RETURNING id",
                    {**fields, "lat": fields["caller_lat"], "lon": fields["caller_lon"]},
                ).fetchone()["id"]
                self._log(conn, actor, "call.received", "call", call_id)
                return conn.execute(_CALL_SELECT + " WHERE id = %s", (call_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def seed_calls(self, calls: list[dict], actor: str, reason: str | None) -> int:
        """All or nothing: one transaction, so a code already taken rolls back the whole load."""
        try:
            with self._connect() as conn:
                for call in calls:
                    call_id = conn.execute(
                        "INSERT INTO calls (code, received_at, text, caller_location)"
                        " VALUES (%(code)s, %(received_at)s, %(text)s, " + _POINT + ") RETURNING id",
                        {**call, "lat": call["caller_lat"], "lon": call["caller_lon"]},
                    ).fetchone()["id"]
                    self._log(conn, actor, "call.received", "call", call_id)
                self._log(conn, actor, "calls.seeded", "call", reason=reason, details={"count": len(calls)})
                return len(calls)
        except psycopg.errors.UniqueViolation as error:
            raise Conflict("seed_already_loaded") from error

    def list_maintenance(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_MAINTENANCE_SELECT + " ORDER BY id").fetchall()

    def create_maintenance(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        with self._connect() as conn:
            record_id = conn.execute(
                "INSERT INTO maintenance_records (vehicle_id, kind, notes, next_check_date, itv_expiry_date)"
                " VALUES (%(vehicle_id)s, %(kind)s, %(notes)s, %(next_check_date)s, %(itv_expiry_date)s)"
                " RETURNING id", {"notes": None, "next_check_date": None, "itv_expiry_date": None, **fields},
            ).fetchone()["id"]
            self._log(conn, actor, "maintenance.created", "maintenance", record_id, reason=reason)
            return conn.execute(_MAINTENANCE_SELECT + " WHERE id = %s", (record_id,)).fetchone()

    def update_maintenance(self, record_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        with self._connect() as conn:
            record = conn.execute(_MAINTENANCE_SELECT + " WHERE id = %s FOR UPDATE", (record_id,)).fetchone()
            if record is None:
                return None
            fields, flip = _plan_close(record, changes)
            sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in fields]
            if flip:
                sets.append(sql.SQL("closed_at = " + ("now()" if flip == "closed" else "NULL")))
            if sets:
                conn.execute(sql.SQL("UPDATE maintenance_records SET {} WHERE id = %s").format(sql.SQL(", ").join(sets)),
                             [*fields.values(), record_id])
            if fields:
                self._log(conn, actor, "maintenance.updated", "maintenance", record_id, details=fields, reason=reason)
            if flip:
                self._log(conn, actor, f"maintenance.{flip}", "maintenance", record_id, reason=reason)
            return conn.execute(_MAINTENANCE_SELECT + " WHERE id = %s", (record_id,)).fetchone()

    def list_incidents(self, include_closed: bool = False) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_INCIDENT_SELECT + " WHERE %(all)s OR closed_at IS NULL ORDER BY id DESC",
                                {"all": include_closed}).fetchall()

    def create_incident(self, fields: dict, actor: str, origin: str = "manual", details: dict | None = None) -> dict:
        with self._connect() as conn:
            incident_id = conn.execute(
                "INSERT INTO incidents (event_type, custom_type, municipality, description, estimated_zone,"
                " estimated_radius_m, origin, created_by) VALUES (%(event_type)s, %(custom_type)s, %(municipality)s,"
                " %(description)s, " + _POINT + ", %(radius_m)s, %(origin)s, %(actor)s) RETURNING id",
                {"radius_m": _default_radius(fields), **fields, "origin": origin, "actor": actor},
            ).fetchone()["id"]
            self._log(conn, actor, "incident.created", "incident", incident_id, details=details)
            return conn.execute(_INCIDENT_SELECT + " WHERE id = %s", (incident_id,)).fetchone()

    def relocate_incident(self, incident_id: int, lat: float | None, lon: float | None, radius_m: float | None,
                          actor: str, municipality: str | None = None) -> None:
        with self._connect() as conn:
            current = conn.execute(_INCIDENT_SELECT + " WHERE id = %s FOR UPDATE", (incident_id,)).fetchone()
            details = _relocation(current, lat, lon, radius_m, municipality)
            if not details:
                return
            conn.execute("UPDATE incidents SET estimated_zone = " + _POINT + ", estimated_radius_m = %(radius_m)s,"
                         " municipality = %(municipality)s WHERE id = %(id)s",
                         {"lat": lat, "lon": lon, "radius_m": radius_m, "id": incident_id,
                          "municipality": municipality or current["municipality"]})
            self._log(conn, actor, "incident.relocated", "incident", incident_id, details=details)

    def save_extraction(self, call_id: int, extraction: dict, bearing: float | None) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE calls SET extraction = %s, observed_bearing = %s WHERE id = %s",
                         (Jsonb(extraction), bearing, call_id))

    def set_call_incident(self, call_id: int, incident_id: int | None, grouping_reason: str, actor: str,
                          action: str, reason: str | None = None, details: dict | None = None,
                          only_if_ungrouped: bool = False) -> dict | None:
        with self._connect() as conn:  # the change and its audit_log row in one transaction
            # The condition sits in the UPDATE so two requests for the same call cannot both group it
            updated = conn.execute(
                "UPDATE calls SET incident_id = %(incident)s, grouping_reason = %(why)s"
                " WHERE id = %(id)s AND (NOT %(only)s OR incident_id IS NULL) RETURNING id",
                {"incident": incident_id, "why": grouping_reason, "id": call_id, "only": only_if_ungrouped},
            ).fetchone()
            if updated is None:
                if conn.execute("SELECT 1 FROM calls WHERE id = %s", (call_id,)).fetchone() is None:
                    return None
                raise Conflict("call_already_grouped")
            self._log(conn, actor, action, "call", call_id, reason, details)
            return conn.execute(_CALL_SELECT + " WHERE id = %s", (call_id,)).fetchone()

    def verify_incident(self, incident_id: int, status: str, source: str | None, actor: str,
                        reason: str | None) -> dict | None:
        with self._connect() as conn:
            incident = conn.execute(_INCIDENT_SELECT + " WHERE id = %s FOR UPDATE", (incident_id,)).fetchone()
            if incident is None:
                return None
            _check_verification(incident, status)
            fields = _verification_fields(status, source, actor, datetime.now(timezone.utc))
            conn.execute("UPDATE incidents SET verification_status = %(verification_status)s,"
                         " verification_source = %(verification_source)s, verified_by = %(verified_by)s,"
                         " verified_at = %(verified_at)s WHERE id = %(id)s", {**fields, "id": incident_id})
            self._log(conn, actor, "incident.verified", "incident", incident_id, reason,
                      {"from": incident["verification_status"], "to": status, "source": source})
            return conn.execute(_INCIDENT_SELECT + " WHERE id = %s", (incident_id,)).fetchone()

    def close_incident(self, incident_id: int, actor: str, reason: str) -> dict | None:
        with self._connect() as conn:
            incident = conn.execute(_INCIDENT_SELECT + " WHERE id = %s FOR UPDATE", (incident_id,)).fetchone()
            if incident is None:
                return None
            if incident["closed_at"] is not None:
                raise Conflict("incident_closed")
            conn.execute("UPDATE incidents SET closed_at = now(), closed_by = %s, closure_reason = %s WHERE id = %s",
                         (actor, reason, incident_id))
            self._log(conn, actor, "incident.closed", "incident", incident_id, reason)
            # Same transaction: a closed incident never keeps vehicles. Lock order: incident, vehicle, assignment
            deployed = conn.execute(
                "SELECT v.id, v.status FROM vehicles v JOIN assignments a ON a.vehicle_id = v.id"
                " WHERE a.incident_id = %s AND a.released_at IS NULL ORDER BY v.id FOR UPDATE OF v",
                (incident_id,)).fetchall()
            for vehicle in deployed:
                self._release(conn, actor, vehicle_id=vehicle["id"])
                if vehicle["status"] in BUSY_STATUSES:
                    self._set_status(conn, vehicle["id"], vehicle["status"], "available", actor)
            return conn.execute(_INCIDENT_SELECT + " WHERE id = %s", (incident_id,)).fetchone()

    def reopen_incident(self, incident_id: int, actor: str, reason: str) -> dict | None:
        with self._connect() as conn:
            incident = conn.execute(_INCIDENT_SELECT + " WHERE id = %s FOR UPDATE", (incident_id,)).fetchone()
            if incident is None:
                return None
            if incident["closed_at"] is None:
                raise Conflict("incident_open")
            conn.execute("UPDATE incidents SET closed_at = NULL, closed_by = NULL, closure_reason = NULL"
                         " WHERE id = %s", (incident_id,))
            self._log(conn, actor, "incident.reopened", "incident", incident_id, reason)
            return conn.execute(_INCIDENT_SELECT + " WHERE id = %s", (incident_id,)).fetchone()

    def list_road_closures(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_ROAD_CLOSURE_SELECT + " ORDER BY id DESC").fetchall()

    def create_road_closure(self, fields: dict, actor: str) -> dict:
        with self._connect() as conn:
            closure_id = conn.execute(
                "INSERT INTO road_closures (description, segment, call_id) VALUES (%(description)s,"
                " extensions.st_geomfromgeojson(%(segment)s::text)::extensions.geography, %(call_id)s) RETURNING id",
                {**fields, "segment": fields["segment"] and json.dumps(fields["segment"])},
            ).fetchone()["id"]
            self._log(conn, actor, "road_closure.created", "road_closure", closure_id,
                      details={"call_id": fields["call_id"]})
            return conn.execute(_ROAD_CLOSURE_SELECT + " WHERE id = %s", (closure_id,)).fetchone()

    def verify_road_closure(self, closure_id: int, status: str, source: str | None, actor: str,
                            reason: str | None) -> dict | None:
        with self._connect() as conn:
            closure = conn.execute(_ROAD_CLOSURE_SELECT + " WHERE id = %s FOR UPDATE", (closure_id,)).fetchone()
            if closure is None:
                return None
            if closure["verification_status"] == status:
                raise Conflict("same_status")
            fields = _verification_fields(status, source, actor, datetime.now(timezone.utc))
            conn.execute("UPDATE road_closures SET verification_status = %(verification_status)s,"
                         " verification_source = %(verification_source)s, verified_by = %(verified_by)s,"
                         " verified_at = %(verified_at)s WHERE id = %(id)s", {**fields, "id": closure_id})
            self._log(conn, actor, "road_closure.verified", "road_closure", closure_id, reason,
                      {"from": closure["verification_status"], "to": status, "source": source})
            return conn.execute(_ROAD_CLOSURE_SELECT + " WHERE id = %s", (closure_id,)).fetchone()

    def list_equipment(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_EQUIPMENT_SELECT + " ORDER BY id").fetchall()

    def create_equipment(self, fields: dict, actor: str, reason: str | None = None) -> dict:
        with self._connect() as conn:
            item_id = conn.execute(
                "INSERT INTO equipment (type, total_quantity, available_quantity, min_recommended, location,"
                " check_due_date) VALUES (%(type)s, %(total_quantity)s, %(total_quantity)s, %(min_recommended)s,"
                " %(location)s, %(check_due_date)s) RETURNING id", {"check_due_date": None, **fields},
            ).fetchone()["id"]
            self._log(conn, actor, "equipment.created", "equipment", item_id, reason=reason)
            return conn.execute(_EQUIPMENT_SELECT + " WHERE id = %s", (item_id,)).fetchone()

    def update_equipment(self, item_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        with self._connect() as conn:
            item = conn.execute(_EQUIPMENT_SELECT + " WHERE id = %s FOR UPDATE", (item_id,)).fetchone()
            if item is None:
                return None
            out = item["total_quantity"] - item["available_quantity"]
            if changes.get("total_quantity", out) < out or (
                    _plan_update(item, changes)[1] == "retired" and out > 0):
                raise Conflict("equipment_in_use")
            # The units out stay out: available follows the new total
            available = [] if "total_quantity" not in changes else [
                sql.SQL("available_quantity = {}").format(sql.Literal(changes["total_quantity"] - out))]
            self._apply(conn, "equipment", "equipment", item, changes, actor, available, reason=reason)
            return conn.execute(_EQUIPMENT_SELECT + " WHERE id = %s", (item_id,)).fetchone()

    def move_equipment(self, item_id: int, quantity: int, actor: str, reason: str | None = None) -> dict | None:
        with self._connect() as conn:
            # The row stays locked so two movements cannot spend the same units
            item = conn.execute(_EQUIPMENT_SELECT + " WHERE id = %s FOR UPDATE", (item_id,)).fetchone()
            if item is None:
                return None
            available = _available_after(item, quantity)
            conn.execute("UPDATE equipment SET available_quantity = %s WHERE id = %s", (available, item_id))
            self._log(conn, actor, "equipment.movement", "equipment", item_id, reason=reason,
                      details={"quantity": quantity, "from": item["available_quantity"], "to": available})
            return conn.execute(_EQUIPMENT_SELECT + " WHERE id = %s", (item_id,)).fetchone()

    @staticmethod
    def _log(conn, actor, action, entity_type, entity_id=None, reason=None, details=None) -> None:
        conn.execute(
            "INSERT INTO audit_log (actor, action, entity_type, entity_id, reason, details)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            (actor, action, entity_type, entity_id, reason, Jsonb(_as_json(details)) if details else None),
        )

    def log(self, actor: str, action: str, entity_type: str, entity_id: int | None = None,
            reason: str | None = None, details: dict | None = None) -> None:
        with self._connect() as conn:
            self._log(conn, actor, action, entity_type, entity_id, reason, details)

    def list_users(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_USER_SELECT + " ORDER BY id").fetchall()

    def create_user(self, fields: dict, password_hash: str, actor: str, reason: str | None = None) -> dict:
        try:
            with self._connect() as conn:  # user and audit row in one transaction
                user = conn.execute(
                    "INSERT INTO users (username, password_hash, first_name, last_name, email, is_admin, active)"
                    " VALUES (%(username)s, %(hash)s, %(first_name)s, %(last_name)s, %(email)s, %(is_admin)s, %(active)s)"
                    " RETURNING " + ", ".join(ADMIN_USER_FIELDS),
                    {**fields, "hash": password_hash},
                ).fetchone()
                self._log(conn, actor, "user.created", "user", user["id"], reason=reason)
                return user
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def update_user(self, user_id: int, changes: dict, actor: str, reason: str | None = None) -> dict | None:
        try:
            with self._connect() as conn:
                user = conn.execute(_USER_SELECT + " WHERE id = %s FOR UPDATE", (user_id,)).fetchone()
                if user is None:
                    return None
                changes = _changed(user, changes)
                if not changes:
                    return user
                # Column names come from the API model (a fixed set), quoted as identifiers anyway
                assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes)
                conn.execute(sql.SQL("UPDATE users SET {} WHERE id = %s").format(assignments),
                             [*changes.values(), user_id])
                self._log(conn, actor, "user.updated", "user", user_id, details=changes, reason=reason)
                return {**user, **changes}
        except psycopg.errors.UniqueViolation as error:
            raise Conflict(_taken(error)) from error

    def set_password(self, user_id: int, password_hash: str, actor: str, reason: str | None = None) -> bool:
        with self._connect() as conn:
            if conn.execute("UPDATE users SET password_hash = %s WHERE id = %s RETURNING id",
                            (password_hash, user_id)).fetchone() is None:
                return False
            conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
            self._log(conn, actor, "user.password_changed", "user", user_id, reason=reason)
            return True

    def list_audit(self, actor: str | None = None, limit: int = 200) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, occurred_at, actor, action, entity_type, entity_id, reason, details FROM audit_log"
                " WHERE %(actor)s::text IS NULL OR actor = %(actor)s ORDER BY id DESC LIMIT %(limit)s",
                {"actor": actor, "limit": limit},
            ).fetchall()

    def failed_logins_since(self, username: str, since: datetime) -> int:
        """Failed logins after `since` and after this username's last good login."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT count(*)::int AS n FROM audit_log"
                " WHERE actor = %(u)s AND action = 'auth.login_failed' AND occurred_at > greatest("
                "   %(since)s, (SELECT max(occurred_at) FROM audit_log WHERE actor = %(u)s AND action = 'auth.login'))",
                {"u": username, "since": since},
            ).fetchone()["n"]

    def set_vehicle_status(self, vehicle_id: int, status: str, actor: str, reason: str | None = None,
                           municipality_code: str | None = None) -> dict | None:
        # One transaction: the change and its audit_log row are saved together or not at all
        with self._connect() as conn:
            old = conn.execute("SELECT status, retired_at FROM vehicles WHERE id = %s FOR UPDATE",
                               (vehicle_id,)).fetchone()
            if old is None:
                return None
            if old["retired_at"] is not None:
                raise Conflict("vehicle_retired")
            if status in GOING_OUT and old["status"] in AT_BASE:
                current = conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()
                if current["blocked_by"]:
                    raise Conflict("vehicle_blocked")
                if current["crew_count"] < current["min_crew"]:
                    raise Conflict("crew_incomplete")
            self._set_status(conn, vehicle_id, old["status"], status, actor, reason, municipality_code)
            if status in AT_BASE:  # back at base or out of service: it no longer works on an incident
                self._release(conn, actor, reason, vehicle_id=vehicle_id)
            return conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()

    def _set_status(self, conn, vehicle_id, old, new, actor, reason=None, municipality_code=None) -> None:
        conn.execute("UPDATE vehicles SET status = %s WHERE id = %s", (new, vehicle_id))
        self._log(conn, actor, "vehicle.status_changed", "vehicle", vehicle_id, reason,
                  _status_details(old, new, municipality_code))

    def _release(self, conn, actor, reason=None, *, vehicle_id: int) -> None:
        """Ends the vehicle's active assignment, if it has one."""
        row = conn.execute(
            "UPDATE assignments SET released_at = now() WHERE vehicle_id = %s AND released_at IS NULL"
            " RETURNING id, incident_id, vehicle_id", (vehicle_id,)).fetchone()
        if row:
            self._log(conn, actor, "assignment.released", "assignment", row["id"], reason,
                      {"incident_id": row["incident_id"], "vehicle_id": row["vehicle_id"]})

    def list_assignments(self, active: bool = False) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(_ASSIGNMENT_SELECT + " WHERE NOT %s OR released_at IS NULL ORDER BY id",
                                (active,)).fetchall()

    def assign_vehicle(self, incident_id: int, vehicle_id: int, actor: str) -> dict:
        try:
            with self._connect() as conn:  # assignment, new status and audit rows together
                incident = conn.execute(_INCIDENT_SELECT + " WHERE id = %s FOR UPDATE", (incident_id,)).fetchone()
                if incident is None:
                    raise Missing("incident_not_found")
                if not conn.execute("SELECT 1 FROM vehicles WHERE id = %s FOR UPDATE", (vehicle_id,)).fetchone():
                    raise Missing("vehicle_not_found")
                vehicle = conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()
                assigned = conn.execute("SELECT 1 FROM assignments WHERE vehicle_id = %s AND released_at IS NULL",
                                        (vehicle_id,)).fetchone()
                _check_dispatch(incident, vehicle, bool(assigned))
                assignment_id = conn.execute(
                    "INSERT INTO assignments (incident_id, vehicle_id, assigned_by) VALUES (%s, %s, %s)"
                    " RETURNING id", (incident_id, vehicle_id, actor)).fetchone()["id"]
                self._log(conn, actor, "assignment.created", "assignment", assignment_id,
                          details={"incident_id": incident_id, "vehicle_id": vehicle_id})
                self._set_status(conn, vehicle_id, vehicle["status"], "en_route", actor)
                return conn.execute(_ASSIGNMENT_SELECT + " WHERE id = %s", (assignment_id,)).fetchone()
        except psycopg.errors.UniqueViolation as error:
            raise Conflict("vehicle_assigned") from error

    def release_assignment(self, assignment_id: int, actor: str) -> dict:
        with self._connect() as conn:
            found = conn.execute("SELECT vehicle_id FROM assignments WHERE id = %s", (assignment_id,)).fetchone()
            if found is None:
                raise Missing("assignment_not_found")
            vehicle = conn.execute("SELECT status FROM vehicles WHERE id = %s FOR UPDATE",
                                   (found["vehicle_id"],)).fetchone()
            # Read again with the vehicle locked: someone may have released it meanwhile
            current = conn.execute(_ASSIGNMENT_SELECT + " WHERE id = %s", (assignment_id,)).fetchone()
            if current["released_at"] is not None:
                raise Conflict("already_released")
            self._release(conn, actor, vehicle_id=found["vehicle_id"])
            if vehicle["status"] in BUSY_STATUSES:
                self._set_status(conn, found["vehicle_id"], vehicle["status"], "available", actor)
            return conn.execute(_ASSIGNMENT_SELECT + " WHERE id = %s", (assignment_id,)).fetchone()


@lru_cache
def get_source() -> CsvSource | DbSource:
    """FastAPI dependency; cached so the CSV changes survive between requests."""
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    kind = os.environ.get("DATA_SOURCE", "csv").strip() or "csv"
    if kind == "csv":
        return CsvSource()
    if kind == "db":
        url = os.environ.get("DATABASE_URL", "").strip()
        if not url:
            raise RuntimeError("DATA_SOURCE=db needs DATABASE_URL in the .env file")
        return DbSource(url)
    raise RuntimeError(f"DATA_SOURCE must be 'csv' or 'db', not {kind!r}")
