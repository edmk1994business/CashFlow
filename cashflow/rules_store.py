"""Persistent, self-learning rulebook.

Storage layers (all kept in step on every save):
  1. data/learned_rules.json – local copy, human readable.
  2. rules.db (SQLite)       – the same rules + row overrides + approvals + a change log (audit trail).
  3. GitHub (primary durable backend) – the JSON is committed to the repo through the Contents API
     (GITHUB_TOKEN + GITHUB_REPO) after every change and fetched at start-up, so nothing is lost when
     Streamlit Cloud wipes its disk on a reboot / sleep / redeploy.
  4. Dropbox (secondary durable backend, optional) – same JSON pushed to / pulled from Dropbox.
At start-up the newest copy among local, GitHub and Dropbox wins (by updated_at).

A rule has no bank/cash split unless you set one: every vendor and keyword rule applies to both
bank statements and the cash book («Դրամարկղ»).

Rule fields
  id, kind ("vendor" | "keyword" | "gt"), pattern ("a|b|c" = alternatives), group,
  match ("contains" | "word" | "exact"), brand / direction / source filters ("any" = all),
  priority (lower runs first; user rules default to 10, starter rules 100+), origin ("user" | "starter"),
  active, note, hits, created_at, updated_at.
"""
from __future__ import annotations

import base64
import io
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

from . import config as C
from .textnorm import norm

RULE_FIELDS = ["id", "kind", "pattern", "group", "match", "brand", "direction", "source", "priority", "origin",
               "active", "note", "created_at", "updated_at"]
KINDS = ["vendor", "keyword", "gt", "fuzzy"]
MATCHES = ["contains", "word", "exact"]
SCOPES_BRAND = ["any", C.BRAND_CHINA, C.BRAND_NANI]
SCOPES_DIR = ["any", "in", "out"]
SCOPES_SRC = ["any", "bank", "cash"]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _int(v, default: int) -> int:
    n = pd.to_numeric(v, errors="coerce")
    return int(n) if pd.notna(n) else default


def clean_rule(r: dict) -> dict:
    out = {
        "id": str(r.get("id") or f"u-{uuid.uuid4().hex[:10]}"),
        "kind": r.get("kind") if r.get("kind") in KINDS else "keyword",
        "pattern": str(r.get("pattern") or "").strip(),
        "group": C.resolve_group(r.get("group")),
        "match": r.get("match") if r.get("match") in MATCHES else "contains",
        "brand": r.get("brand") if r.get("brand") in SCOPES_BRAND else "any",
        "direction": r.get("direction") if r.get("direction") in SCOPES_DIR else "any",
        "source": r.get("source") if r.get("source") in SCOPES_SRC else "any",
        "priority": _int(r.get("priority"), 10),
        "origin": r.get("origin") if r.get("origin") in ("user", "starter") else "user",
        "active": bool(r.get("active", True)) if not isinstance(r.get("active"), str) else r["active"].lower() not in ("0", "false", "no", "ոչ"),
        "note": str(r.get("note") or ""),
        "created_at": r.get("created_at") or _now(),
        "updated_at": r.get("updated_at") or _now(),
    }
    return out


# ---------------------------------------------------------------------------
# Optional Dropbox sync
# ---------------------------------------------------------------------------
class DropboxSync:
    name = "Dropbox"

    """Pushes/pulls rules_store.json with the Dropbox HTTP API (no SDK needed).

    Configure in secrets either a long-lived refresh token (recommended):
        DROPBOX_APP_KEY, DROPBOX_APP_SECRET, DROPBOX_REFRESH_TOKEN
    or a short-lived DROPBOX_ACCESS_TOKEN (expires after ~4h). Optional DROPBOX_RULES_PATH.
    """

    def __init__(self, secrets: dict | None = None):
        s = secrets or {}
        self.access = s.get("DROPBOX_ACCESS_TOKEN", "")
        self.refresh = s.get("DROPBOX_REFRESH_TOKEN", "")
        self.app_key = s.get("DROPBOX_APP_KEY", "")
        self.app_secret = s.get("DROPBOX_APP_SECRET", "")
        self.path = s.get("DROPBOX_RULES_PATH", "") or C.DROPBOX_RULES_PATH
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return bool(self.access or (self.refresh and self.app_key and self.app_secret))

    @property
    def where(self) -> str:
        return self.path

    def _token(self) -> str:
        if self.refresh and self.app_key and self.app_secret:
            r = requests.post("https://api.dropboxapi.com/oauth2/token", timeout=20,
                              data={"grant_type": "refresh_token", "refresh_token": self.refresh},
                              auth=(self.app_key, self.app_secret))
            r.raise_for_status()
            return r.json()["access_token"]
        return self.access

    def pull(self) -> dict | None:
        if not self.enabled:
            return None
        try:
            r = requests.post("https://content.dropboxapi.com/2/files/download", timeout=30, headers={
                "Authorization": f"Bearer {self._token()}", "Dropbox-API-Arg": json.dumps({"path": self.path})})
            if r.status_code == 409:  # not found yet
                return None
            r.raise_for_status()
            self.last_error = ""
            return json.loads(r.content.decode("utf-8"))
        except Exception as exc:
            self.last_error = str(exc)[:200]
            return None

    def push(self, payload: dict) -> bool:
        if not self.enabled:
            return False
        try:
            r = requests.post("https://content.dropboxapi.com/2/files/upload", timeout=30, headers={
                "Authorization": f"Bearer {self._token()}", "Content-Type": "application/octet-stream",
                "Dropbox-API-Arg": json.dumps({"path": self.path, "mode": "overwrite", "mute": True})},
                data=json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8"))
            r.raise_for_status()
            self.last_error = ""
            return True
        except Exception as exc:
            self.last_error = str(exc)[:200]
            return False


class GitHubSync:
    """Commits the rulebook JSON to a GitHub repo with the Contents API (no git needed).

    Secrets: GITHUB_TOKEN (fine-grained token with Contents: Read and write on the repo),
             GITHUB_REPO ("owner/name"), optional GITHUB_BRANCH and GITHUB_RULES_PATH.
    The branch is created from the default branch on first save if it does not exist.
    """

    API = "https://api.github.com"
    name = "GitHub"

    def __init__(self, secrets: dict | None = None):
        s = secrets or {}
        self.token = s.get("GITHUB_TOKEN", "")
        self.repo = s.get("GITHUB_REPO", "").strip().strip("/")
        self.branch = s.get("GITHUB_BRANCH", "") or C.GITHUB_RULES_BRANCH
        self.path = s.get("GITHUB_RULES_PATH", "") or C.GITHUB_RULES_PATH
        self.sha: str | None = None
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.repo and "/" in self.repo)

    @property
    def where(self) -> str:
        return f"{self.repo}@{self.branch}:{self.path}"

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "cashflow-app"}

    def _get(self) -> tuple[dict | None, str | None]:
        r = requests.get(f"{self.API}/repos/{self.repo}/contents/{self.path}", params={"ref": self.branch},
                         headers=self._h(), timeout=20)
        if r.status_code == 404:
            return None, None
        r.raise_for_status()
        meta = r.json()
        raw = meta.get("content")
        if raw:
            text = base64.b64decode(raw).decode("utf-8")
        else:  # files > 1 MB come without inline content
            dl = requests.get(meta["download_url"], headers=self._h(), timeout=30)
            dl.raise_for_status()
            text = dl.text
        return json.loads(text), meta.get("sha")

    def _ensure_branch(self) -> None:
        r = requests.get(f"{self.API}/repos/{self.repo}/branches/{self.branch}", headers=self._h(), timeout=20)
        if r.status_code != 404:
            return
        repo = requests.get(f"{self.API}/repos/{self.repo}", headers=self._h(), timeout=20)
        repo.raise_for_status()
        base = repo.json()["default_branch"]
        ref = requests.get(f"{self.API}/repos/{self.repo}/git/ref/heads/{base}", headers=self._h(), timeout=20)
        ref.raise_for_status()
        requests.post(f"{self.API}/repos/{self.repo}/git/refs", headers=self._h(), timeout=20,
                      json={"ref": f"refs/heads/{self.branch}", "sha": ref.json()["object"]["sha"]}).raise_for_status()

    def pull(self) -> dict | None:
        if not self.enabled:
            return None
        try:
            payload, self.sha = self._get()
            self.last_error = ""
            return payload
        except Exception as exc:
            self.last_error = str(exc)[:200]
            return None

    def push(self, payload: dict) -> bool:
        if not self.enabled:
            return False
        body = base64.b64encode(json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")).decode()
        for attempt in range(2):
            try:
                if self.sha is None:
                    self._ensure_branch()
                    _, self.sha = self._get()
                data = {"message": f"cashflow rules: {payload.get('updated_at', '')}", "content": body,
                        "branch": self.branch}
                if self.sha:
                    data["sha"] = self.sha
                r = requests.put(f"{self.API}/repos/{self.repo}/contents/{self.path}", headers=self._h(),
                                 json=data, timeout=30)
                if r.status_code in (409, 422) and attempt == 0:  # stale sha: re-read and retry once
                    self.sha = None
                    continue
                r.raise_for_status()
                self.sha = r.json()["content"]["sha"]
                self.last_error = ""
                return True
            except Exception as exc:
                self.last_error = str(exc)[:200]
                self.sha = None
        return False


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
class RulesStore:
    def __init__(self, json_path: Path = C.RULES_JSON, db_path: Path = C.RULES_DB, sync=None, syncs: list | None = None):
        self.json_path = Path(json_path)
        self.db_path = Path(db_path)
        self.syncs = [s for s in (syncs if syncs is not None else ([sync] if sync else [])) if s is not None]
        self.sync_log: dict[str, str] = {}
        self.rules: list[dict] = []
        self.overrides: dict[str, dict] = {}
        self.approvals: list[dict] = []
        self.deleted_starters: list[str] = []
        self.starter_version = 0
        self.updated_at = ""
        self.version = 0
        self.loaded_from = "new"
        self.load()

    # ---------------- persistence ----------------
    def _payload(self) -> dict:
        return {"schema": 1, "updated_at": self.updated_at, "rules": self.rules, "overrides": self.overrides,
                "approvals": self.approvals, "deleted_starters": self.deleted_starters,
                "starter_version": self.starter_version}

    def _apply(self, p: dict) -> None:
        self.rules = [clean_rule(r) for r in p.get("rules", []) if str(r.get("pattern", "")).strip()]
        self.overrides = dict(p.get("overrides", {}))
        self.approvals = list(p.get("approvals", []))
        self.deleted_starters = list(p.get("deleted_starters", []))
        self.starter_version = int(p.get("starter_version", 0) or 0)
        self.updated_at = p.get("updated_at", "")

    def load(self) -> None:
        local = None
        if self.json_path.exists():
            try:
                local = json.loads(self.json_path.read_text("utf-8"))
            except (OSError, ValueError):
                local = None
        legacy = self.json_path.with_name(C.LEGACY_RULES_JSON.name)
        if local is None and legacy.exists():
            try:
                local = json.loads(legacy.read_text("utf-8"))
            except (OSError, ValueError):
                local = None
        if local is None and self.db_path.exists():
            local = self._load_db()
        candidates = [("local", local)] if local else []
        for s in self.syncs:
            if s.enabled:
                remote = s.pull()
                self.sync_log[s.name] = (f"↓ {_now()}" if remote is not None else
                                         (f"⚠️ {s.last_error}" if s.last_error else "դեռ ֆայլ չկա"))
                if remote:
                    candidates.append((s.name, remote))
        if candidates:
            name, chosen = max(candidates, key=lambda c: str(c[1].get("updated_at", "")))
            self._apply(chosen)
            self.loaded_from = name
            if name != "local":
                self._write_local()
            # bring backends that are behind (e.g. a fresh GitHub branch) up to date
            for s in self.syncs:
                if s.enabled and not any(n == s.name and str(p.get("updated_at", "")) >= self.updated_at
                                         for n, p in candidates):
                    if self.updated_at and s.push(self._payload()):
                        self.sync_log[s.name] = f"↑ {_now()}"
        self.version += 1

    def _write_local(self) -> None:
        try:
            self.json_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.json_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._payload(), ensure_ascii=False, indent=1), "utf-8")
            tmp.replace(self.json_path)
        except OSError:
            pass

    def save(self, action: str = "save", detail: str = "") -> None:
        self.updated_at = _now()
        self._write_local()
        self._write_db(action, detail)
        payload = self._payload()
        for s in self.syncs:
            if s.enabled:
                ok = s.push(payload)
                self.sync_log[s.name] = f"↑ {_now()}" if ok else f"⚠️ {s.last_error}"
        self.version += 1

    @property
    def durable(self) -> bool:
        """True when at least one cloud backend (GitHub / Dropbox) is configured."""
        return any(s.enabled for s in self.syncs)

    def sync_status(self) -> list[str]:
        out = []
        for s in self.syncs:
            state = "միացված" if s.enabled else "անջատված"
            out.append(f"{s.name}: {state}" + (f" · {s.where}" if s.enabled else "")
                       + (f" · {self.sync_log[s.name]}" if s.name in self.sync_log else ""))
        return out

    # ---------------- SQLite mirror ----------------
    def _conn(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.db_path)
        con.executescript("""
            CREATE TABLE IF NOT EXISTS rules (id TEXT PRIMARY KEY, kind TEXT, pattern TEXT, grp TEXT, match TEXT,
              brand TEXT, direction TEXT, source TEXT, priority INTEGER, origin TEXT, active INTEGER, note TEXT,
              created_at TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS overrides (fingerprint TEXT PRIMARY KEY, grp TEXT, at TEXT, info TEXT);
            CREATE TABLE IF NOT EXISTS approvals (at TEXT, brand TEXT, periods TEXT, rows INTEGER,
              unclassified INTEGER, totals TEXT, note TEXT);
            CREATE TABLE IF NOT EXISTS changelog (at TEXT, action TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
        """)
        return con

    def _write_db(self, action: str, detail: str) -> None:
        try:
            con = self._conn()
            with con:
                con.execute("DELETE FROM rules")
                con.executemany("INSERT INTO rules VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
                    (r["id"], r["kind"], r["pattern"], r["group"], r["match"], r["brand"], r["direction"], r["source"],
                     r["priority"], r["origin"], int(r["active"]), r["note"], r["created_at"], r["updated_at"])
                    for r in self.rules])
                con.execute("DELETE FROM overrides")
                con.executemany("INSERT INTO overrides VALUES (?,?,?,?)", [
                    (fp, o.get("group"), o.get("at", ""), json.dumps(o, ensure_ascii=False)) for fp, o in self.overrides.items()])
                con.execute("DELETE FROM approvals")
                con.executemany("INSERT INTO approvals VALUES (?,?,?,?,?,?,?)", [
                    (a.get("at"), a.get("brand"), ",".join(a.get("periods", [])), a.get("rows", 0), a.get("unclassified", 0),
                     json.dumps(a.get("totals", {}), ensure_ascii=False), a.get("note", "")) for a in self.approvals])
                con.execute("INSERT OR REPLACE INTO meta VALUES ('deleted_starters', ?)", (json.dumps(self.deleted_starters),))
                con.execute("INSERT OR REPLACE INTO meta VALUES ('updated_at', ?)", (self.updated_at,))
                con.execute("INSERT OR REPLACE INTO meta VALUES ('starter_version', ?)", (str(self.starter_version),))
                con.execute("INSERT INTO changelog VALUES (?,?,?)", (self.updated_at, action, detail[:2000]))
            con.close()
        except sqlite3.Error:
            pass

    def _load_db(self) -> dict | None:
        try:
            con = self._conn()
            rules = [dict(zip(["id", "kind", "pattern", "group", "match", "brand", "direction", "source", "priority",
                               "origin", "active", "note", "created_at", "updated_at"], row))
                     for row in con.execute("SELECT * FROM rules")]
            overrides = {fp: json.loads(info) if info else {"group": g, "at": at}
                         for fp, g, at, info in con.execute("SELECT * FROM overrides")}
            meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
            con.close()
            if not rules:
                return None
            return {"rules": rules, "overrides": overrides, "updated_at": meta.get("updated_at", ""),
                    "starter_version": int(meta.get("starter_version", "0") or 0),
                    "deleted_starters": json.loads(meta.get("deleted_starters", "[]"))}
        except (sqlite3.Error, ValueError):
            return None

    def changelog(self, limit: int = 200) -> pd.DataFrame:
        try:
            con = self._conn()
            df = pd.read_sql_query("SELECT at, action, detail FROM changelog ORDER BY at DESC LIMIT ?", con, params=(limit,))
            con.close()
            return df
        except Exception:
            return pd.DataFrame(columns=["at", "action", "detail"])

    # ---------------- rules API ----------------
    def seed_starters(self, starters: list[dict], force: bool = False, version: int = 1) -> int:
        """Add missing starter rules. When the app ships a newer starter set (version bump), starter rules
        are refreshed to the new definitions (their on/off switch is kept) and retired ones are removed.
        Your own rules (origin «user») are never touched."""
        added = 0
        if version > self.starter_version:
            new_by_id = {s["id"]: s for s in starters}
            refreshed = []
            for r in self.rules:
                if r["origin"] != "starter":
                    refreshed.append(r)
                elif r["id"] in new_by_id:
                    refreshed.append(clean_rule(new_by_id[r["id"]] | {"origin": "starter", "active": r["active"],
                                                                      "created_at": r["created_at"]}))
            self.rules = refreshed
            self.starter_version = version
            added = -1  # forces a save below
        have = {r["id"] for r in self.rules}
        for s in starters:
            if s["id"] in have or (s["id"] in self.deleted_starters and not force):
                continue
            self.rules.append(clean_rule(s | {"origin": "starter"}))
            added += 1
        if force:
            self.deleted_starters = []
        if added:
            self.save("seed", f"starter rules v{self.starter_version}")
        return max(added, 0)

    def find(self, kind: str, pattern: str, brand="any", direction="any", source="any") -> dict | None:
        key = norm(pattern)
        for r in self.rules:
            if (r["kind"] == kind and norm(r["pattern"]) == key and r["brand"] == brand
                    and r["direction"] == direction and r["source"] == source):
                return r
        return None

    def upsert(self, kind: str, pattern: str, group: str, *, brand="any", direction="any", source="any",
               match="contains", priority: int = 10, note: str = "", save: bool = True) -> dict:
        existing = self.find(kind, pattern, brand, direction, source)
        if existing:
            existing.update(group=group, match=match, active=True, updated_at=_now(),
                            note=note or existing["note"], priority=min(existing["priority"], priority))
            rule = existing
        else:
            rule = clean_rule({"kind": kind, "pattern": pattern, "group": group, "brand": brand, "direction": direction,
                               "source": source, "match": match, "priority": priority, "origin": "user", "note": note})
            self.rules.append(rule)
        if save:
            self.save("upsert", f"{kind}:{pattern} → {group}")
        return rule

    def replace_all(self, rules: list[dict], action: str = "edit") -> None:
        before = {r["id"] for r in self.rules if r["origin"] == "starter"}
        self.rules = [clean_rule(r) for r in rules if str(r.get("pattern", "")).strip()]
        after = {r["id"] for r in self.rules}
        self.deleted_starters = sorted(set(self.deleted_starters) | (before - after))
        self.save(action, f"{len(self.rules)} rules")

    def set_override(self, fingerprint: str, group: str, info: dict | None = None, save: bool = True) -> None:
        self.overrides[fingerprint] = {"group": group, "at": _now()} | (info or {})
        if save:
            self.save("override", f"{fingerprint} → {group}")

    def record_approval(self, brand: str, periods: list[str], rows: int, unclassified: int, totals: dict,
                        note: str = "") -> dict:
        rec = {"at": _now(), "brand": brand, "periods": periods, "rows": rows, "unclassified": unclassified,
               "totals": totals, "note": note}
        self.approvals.append(rec)
        self.save("approve", f"{brand} {','.join(periods)}")
        return rec

    def approval_for(self, brand: str, periods: list[str]) -> dict | None:
        for a in reversed(self.approvals):
            if a.get("brand") == brand and sorted(a.get("periods", [])) == sorted(periods):
                return a
        return None

    # ---------------- import / export ----------------
    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rules, columns=RULE_FIELDS)

    def export_xlsx(self) -> bytes:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
            df = self.to_frame()
            df.insert(4, "group_label", df["group"].map(lambda g: C.group_label(g)))
            df.to_excel(xw, sheet_name="rules", index=False)
            pd.DataFrame([{"fingerprint": k} | v for k, v in self.overrides.items()]).to_excel(
                xw, sheet_name="overrides", index=False)
            pd.DataFrame([{"key": k, "label": g["label"], "block": g["block"], "pl_code": g["pl"]}
                          for k, g in C.GROUPS.items()]).to_excel(xw, sheet_name="groups", index=False)
            for ws in xw.sheets.values():
                ws.set_column(0, 15, 22)
        return buf.getvalue()

    def export_json(self) -> bytes:
        return json.dumps(self._payload(), ensure_ascii=False, indent=1).encode("utf-8")

    def import_json(self, content: bytes, mode: str = "merge") -> int:
        p = json.loads(content.decode("utf-8"))
        incoming = [clean_rule(r) for r in p.get("rules", []) if str(r.get("pattern", "")).strip()]
        if mode == "replace":
            self.rules = incoming
            self.overrides = dict(p.get("overrides", {}))
        else:
            by_id = {r["id"]: r for r in self.rules}
            by_id.update({r["id"]: r for r in incoming})
            self.rules = list(by_id.values())
            self.overrides.update(p.get("overrides", {}))
        self.approvals = self.approvals or list(p.get("approvals", []))
        self.save("import-json", f"{mode}: {len(incoming)} rules")
        return len(incoming)

    def import_xlsx(self, content: bytes, mode: str = "merge") -> int:
        xl = pd.ExcelFile(io.BytesIO(content))
        df = pd.read_excel(xl, "rules" if "rules" in xl.sheet_names else 0).fillna("")
        if "group" not in df.columns and "group_label" in df.columns:
            inv = {g["label"]: k for k, g in C.GROUPS.items()}
            df["group"] = df["group_label"].map(inv)
        incoming = [clean_rule(r) for r in df.to_dict("records") if str(r.get("pattern", "")).strip()]
        if mode == "replace":
            self.rules = incoming
        else:
            by_id = {r["id"]: r for r in self.rules}
            for r in incoming:
                by_id[r["id"]] = r
            self.rules = list(by_id.values())
        if "overrides" in xl.sheet_names:
            ov = pd.read_excel(xl, "overrides").fillna("")
            for rec in ov.to_dict("records"):
                fp = str(rec.pop("fingerprint", "")).strip()
                if fp and rec.get("group") in C.GROUPS:
                    self.overrides[fp] = rec
        self.save("import", f"{mode}: {len(incoming)} rules")
        return len(incoming)
