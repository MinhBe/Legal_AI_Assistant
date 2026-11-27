"""Unbound B02 synthetic reference, not a router, shared schema or grant issuer."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import Enum, auto
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

from app.legal_b.auth.policy import Denied, Op, Scope


class Rejected(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"workflow rejected ({status})")


def require(ok, status):
    if not ok:
        raise Rejected(status)


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)


def packed(value):
    # Manifest keys and values in this profile are ASCII ids/hashes/null/arrays.
    # On that subset sorted compact JSON equals RFC 8785.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(packed(value).encode("ascii")).hexdigest()


def compare(etag, revision):
    require(etag is not None, 428)
    require(isinstance(etag, str) and re.fullmatch(r'"v[1-9][0-9]{0,17}"', etag), 422)
    require(etag == f'"v{revision}"', 412)


class FixtureStore:
    """Synthetic snapshot fake. One live instance/writer per file, sequential restarts only.

    Atomic rename publishes domain + dedup + journal together. File fsync is not
    a host power-loss guarantee. Never use this adapter for actual matter data.
    """

    def __init__(self, path: Path):
        self._path = path
        self._lock = Lock()
        try:
            self._data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._data = {}
        except (OSError, ValueError):
            raise Rejected(503) from None
        require(isinstance(self._data, dict), 503)

    def read(self, partition):
        with self._lock:
            return deepcopy(self._data.get(partition))

    def transact(self, partition, effect):
        with self._lock:
            candidate = deepcopy(self._data.get(partition))
            row, result, changed = effect(candidate)
            if changed:
                snapshot = {**self._data, partition: row}
                scratch = self._path.with_suffix(".pending")
                try:
                    with scratch.open("w", encoding="utf-8") as stream:
                        stream.write(packed(snapshot))
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(scratch, self._path)
                except OSError:
                    raise Rejected(503) from None
                self._data = snapshot
            return deepcopy(result)


@dataclass(frozen=True)
class Seats:
    responsible: str
    reviewer: str


@dataclass(frozen=True)
class Staged:
    scope: Scope
    owner: str
    task: str | None
    base_version: str | None
    expires: float
    content: bytes
    content_hash: str


_FIELDS = {
    "create_task": {"depends_on", "template"},
    "assign": set(), "ready": set(), "start": set(),
    "block": {"reason"}, "withdraw": {"reason"}, "cancel": {"reason"},
    "upload": {"kind", "staged_ref", "evidence_refs"},
    "draft": {"kind", "staged_ref", "evidence_refs"},
    "verify": {"candidate"}, "submit": {"candidate"},
    "decide": {"candidate", "decision", "reason"},
}
_REVIEW = {"verify", "decide"}


class ReviewPermission(Enum):
    """Private B02 fixture permits, not B01 operations or shared grants."""

    VERIFY = auto()
    APPROVE = auto()
    REJECT = auto()


class Workflow:
    """Configure only in a trusted test harness. Session-to-subject mapping must
    come from the SAME trusted seed as B01, never from body or workspace role.
    `opened` enumerates OPEN/cleared fixtures; cannot activate an INTAKE here.
    `evidence` is a synthetic fixture registry mapping scope -> ref -> as_of.
    `review_permits` is a server-seeded (scope, subject, permission) -> expiry
    map using the fixture clock. It is fixed for this instance and defaults to deny.
    """

    def __init__(self, authority, store, *, subjects, opened, stage_lookup, evidence, clock,
                 review_permits=None):
        self._acl, self._store = authority, store
        self._subjects, self._opened = dict(subjects), dict(opened)
        self._stage_lookup, self._evidence = stage_lookup, deepcopy(evidence)
        self._clock = clock
        self._review_permits = dict(review_permits or {})

    @staticmethod
    def _partition(scope):
        require(identifier(scope.org) and identifier(scope.matter), 404)
        return f"{scope.org}:{scope.matter}"

    def _seat(self, scope):
        seat = self._opened.get(scope)
        require(seat is not None and seat.responsible != seat.reviewer, 404)
        return seat

    def _scope_effect(self, session, scope, op, fn):
        try:
            return self._acl.execute(session, scope, op, fn)
        except Denied as exc:
            raise Rejected(exc.status) from None

    @staticmethod
    def _empty(scope):
        return {"case": {"case_id": scope.matter, "state": "OPEN", "version": 1},
                "tasks": {}, "artifacts": {}, "consumed": {}, "dedup": {}, "journal": []}

    def _scoped_read(self, session, scope, op, fn):
        partition = self._partition(scope)

        def effect():
            self._seat(scope)
            return fn(self._store.read(partition) or self._empty(scope))

        return self._scope_effect(session, scope, op, effect)

    def list_cases(self, session, org):
        """No cross-org scan/count. Hidden scopes are skipped before row lookup."""
        summaries = []
        for scope in self._opened:
            if scope.org == org:
                try:
                    summaries.append(self.read_case(session, scope))
                except Rejected as exc:
                    if exc.status != 404:
                        raise
        return summaries

    def read_case(self, session, scope):
        return self._scoped_read(session, scope, Op.READ, lambda row: row["case"])

    def list_tasks(self, session, scope):
        return self._scoped_read(session, scope, Op.READ, lambda row: list(row["tasks"].values()))

    def read_task(self, session, scope, task_id):
        return self._scoped_read(session, scope, Op.READ, lambda row: self._task(row, task_id))

    def read_version(self, session, scope, artifact_id, version_id):
        require(identifier(artifact_id) and identifier(version_id), 404)

        def read(row):
            header = row["artifacts"].get(artifact_id)
            version = header and header["versions"].get(version_id)
            require(version is not None, 404)
            return {"manifest": version["manifest"], "manifest_hash": version["hash"],
                    "state": version["state"]}
        return self._scoped_read(session, scope, Op.OBJECT, read)

    @staticmethod
    def _task(row, task_id):
        require(identifier(task_id) and task_id in row["tasks"], 404)
        return row["tasks"][task_id]

    def command(self, session, scope, action, body, *, key, etag=None, task_id=None):
        """Bounded synchronous fixture effect; caller cannot supply actor/state/grant."""
        require(isinstance(action, str) and action in _FIELDS, 404)
        require(type(body) is dict and body.keys() == _FIELDS[action] and identifier(key), 422)
        require(task_id is None if action in {"create_task", "upload"} else identifier(task_id), 422)
        try:
            body = deepcopy(body)
            request_hash = digest([body, etag])
        except (ValueError, TypeError, RecursionError):
            raise Rejected(422) from None
        partition = self._partition(scope)

        def authorized():
            seat = self._seat(scope)
            actor = self._subjects.get(session)
            require(actor is not None and actor == (seat.reviewer if action in _REVIEW else seat.responsible), 404)
            if action in _REVIEW:
                if action == "verify":
                    permission = ReviewPermission.VERIFY
                else:
                    decision = body["decision"]
                    require(decision in ("APPROVE", "REJECT"), 422)
                    permission = ReviewPermission.APPROVE if decision == "APPROVE" else ReviewPermission.REJECT
                # B01 holds its fence here. Check the action mandate before any
                # store access, including an exact retry of a committed command.
                expires = self._review_permits.get((scope, actor, permission))
                require(expires is not None and self._clock() < expires, 404)
            slot = packed([actor, action, task_id, key])

            def apply(row):
                row = row or self._empty(scope)
                task = self._task(row, task_id) if task_id is not None else None
                prior = row["dedup"].get(slot)
                if prior is not None:
                    require(prior["hash"] == request_hash, 409)
                    return row, prior["result"], False
                compare(etag, (task or row["case"])["version"])
                result = self._apply(row, task, actor, scope, action, body)
                row["journal"].append({"seq": len(row["journal"]) + 1, "action": action,
                                       "actor": actor, "target": result["entity_id"],
                                       "revision": result["version"], "state": result["state"],
                                       "at": datetime.now(timezone.utc).isoformat()})
                row["dedup"][slot] = {"hash": request_hash, "result": result}
                return row, result, True

            return self._store.transact(partition, apply)

        return self._scope_effect(session, scope, Op.OBJECT if action in _REVIEW else Op.WRITE, authorized)

    def _append(self, row, task, actor, scope, body):
        stage_ref, kind, refs = body["staged_ref"], body["kind"], body["evidence_refs"]
        require(identifier(stage_ref) and kind == ("memo" if task else "input"), 422)
        require(isinstance(refs, list) and len(refs) <= 16 and all(map(identifier, refs)), 422)
        require(len(set(refs)) == len(refs), 422)
        require(all(ref in self._evidence.get(scope, {}) for ref in refs), 404)
        stage = self._stage_lookup(stage_ref)  # trusted local synthetic registry, not a URL/blob reader
        prior = task and task["candidate"]
        require(stage and stage.scope == scope and stage.owner == actor
                and stage.task == (task and task["id"])
                and stage.base_version == (prior and prior["version_id"])
                and self._clock() < stage.expires, 404)
        require(stage_ref not in row["consumed"], 409)
        require(type(stage.content) is bytes and stage.content.startswith(b"SYNTHETIC:")
                and len(stage.content) <= 4096
                and sha256(stage.content).hexdigest() == stage.content_hash, 422)
        artifact_id = prior["artifact_id"] if prior else uuid4().hex
        version_id = uuid4().hex
        manifest = {"organization_id": scope.org, "matter_id": scope.matter,
                    "artifact_id": artifact_id, "version_id": version_id, "kind": kind,
                    "content_hash": stage.content_hash, "previous_version_ref": prior and prior["version_id"],
                    "evidence_refs": refs}
        ref = {"artifact_id": artifact_id, "version_id": version_id, "manifest_hash": digest(manifest)}
        header = row["artifacts"].setdefault(artifact_id, {"versions": {}})
        if prior:
            previous = header["versions"][prior["version_id"]]
            if previous["state"] != "REJECTED":
                previous["state"] = "SUPERSEDED"
        header["current"] = version_id
        header["versions"][version_id] = {"manifest": manifest, "hash": ref["manifest_hash"],
                                          "synthetic_bytes_hex": stage.content.hex(), "author": actor,
                                          "state": "DRAFT"}
        row["consumed"][stage_ref] = version_id
        if task:
            task.update(candidate=ref, needs_new_candidate=False)
        return ref

    def _candidate(self, row, task, observed):
        require(type(observed) is dict and observed.keys() == {"artifact_id", "version_id", "manifest_hash"}
                and identifier(observed["artifact_id"]) and identifier(observed["version_id"])
                and isinstance(observed["manifest_hash"], str)
                and re.fullmatch(r"[a-f0-9]{64}", observed["manifest_hash"]), 422)
        header = row["artifacts"].get(observed["artifact_id"])
        require(header and observed["version_id"] in header["versions"], 404)
        require(observed == task["candidate"] and header["current"] == observed["version_id"], 412)
        return header["versions"][observed["version_id"]]

    def _verify_fixture_evidence(self, scope, version):
        manifest = version["manifest"]
        refs = manifest["evidence_refs"]
        registry = self._evidence.get(scope, {})
        dates = {registry.get(ref) for ref in refs}
        require(refs and len(dates) == 1 and None not in dates, 409)
        as_of = next(iter(dates))
        try:
            require(date.fromisoformat(as_of).isoformat() == as_of, 409)
        except (ValueError, TypeError):
            raise Rejected(409) from None
        require(digest(manifest) == version["hash"]
                and sha256(bytes.fromhex(version["synthetic_bytes_hex"])).hexdigest() == manifest["content_hash"], 409)
        return as_of

    def _apply(self, row, task, actor, scope, action, body):
        if action == "upload":
            ref = self._append(row, None, actor, scope, body)
            row["case"]["version"] += 1
            return {"entity_id": ref["artifact_id"], "version": row["case"]["version"],
                    "state": "DRAFT", "candidate": ref}
        if action == "create_task":
            deps = body["depends_on"]
            require(body["template"] in ("fixture-memo-v1", "fixture-research-v1"), 422)
            require(isinstance(deps, list) and len(deps) <= 16 and all(map(identifier, deps)), 422)
            require(len(set(deps)) == len(deps), 422)
            require(all(dep in row["tasks"] for dep in deps), 404)
            # New server ID, dependencies are immutable pointers to existing tasks: DAG by construction.
            tid = uuid4().hex
            task = row["tasks"][tid] = {"id": tid, "version": 1, "state": "BACKLOG", "assignee": None,
                                        "template": body["template"], "deps": deps, "candidate": None,
                                        "needs_new_candidate": False, "submission": None, "decisions": []}
            return self._result(task)

        state = task["state"]
        if "reason" in body:
            reason = body["reason"]  # Bounded codes only in this fake; no legal/private narrative.
            require(reason in ("missing-facts", "needs-revision", "fixture-criteria-met", "abandoned"), 422)
        if action == "assign":
            require(state == "BACKLOG" and task["assignee"] is None, 409)
            task["assignee"] = actor  # only seeded responsible human may take this fixture task
        elif action in {"ready", "start"}:
            require(state in ({"BACKLOG", "BLOCKED", "REWORK"} if action == "ready" else {"READY"}), 409)
            require(task["assignee"] == actor and all(row["tasks"][d]["state"] == "DONE" for d in task["deps"]), 409)
            # Retrying a blocked/reworked task requires explicit human action; fixture has no live runs.
            task["state"] = "READY" if action == "ready" else "IN_PROGRESS"
        elif action in {"block", "withdraw", "cancel"}:
            require(state in ({"REVIEW", "IN_PROGRESS"} if action == "withdraw" else
                              {"BACKLOG", "READY", "IN_PROGRESS", "REVIEW", "BLOCKED", "REWORK"}), 409)
            task["state"] = {"block": "BLOCKED", "withdraw": "REWORK", "cancel": "CANCELLED"}[action]
            if state == "REVIEW" or action == "withdraw":
                task["needs_new_candidate"] = task["candidate"] is not None
            task["submission"] = None
            task["last_reason"] = reason
        elif action == "draft":
            require(state == "IN_PROGRESS" and task["assignee"] == actor, 409)
            self._append(row, task, actor, scope, body)
        elif action in {"verify", "submit", "decide"}:
            observed = body["candidate"]
            version = self._candidate(row, task, observed)
            require(not task["needs_new_candidate"], 409)
            require(version["state"] == ("DRAFT" if action == "verify" else "VERIFIED"), 409)
            require(state == ("REVIEW" if action == "decide" else "IN_PROGRESS"), 409)
            if action in _REVIEW:
                require(actor not in {version["author"], task["assignee"], self._seat(scope).responsible}, 404)
            if action == "verify":
                verified_as_of = self._verify_fixture_evidence(scope, version)
                version.update(state="VERIFIED", verified_as_of=verified_as_of)
            elif action == "submit":
                require(task["assignee"] == actor, 404)
                require(version["verified_as_of"] == self._verify_fixture_evidence(scope, version), 409)
                task.update(state="REVIEW", submission=deepcopy(observed))
            else:
                require(observed == task["submission"], 412)
                decision = body["decision"]
                if decision == "APPROVE":
                    require(reason == "fixture-criteria-met" and version["verified_as_of"] ==
                            self._verify_fixture_evidence(scope, version), 409)
                version["state"] = "APPROVED" if decision == "APPROVE" else "REJECTED"
                task["decisions"].append({"candidate": deepcopy(observed), "decision": decision,
                                          "reviewer": actor, "reason": reason,
                                          "at": datetime.now(timezone.utc).isoformat()})
                task.update(state="DONE" if decision == "APPROVE" else "REWORK", submission=None)
        task["version"] += 1
        return self._result(task)

    @staticmethod
    def _result(task):
        return {"entity_id": task["id"], "version": task["version"],
                "state": task["state"], "candidate": deepcopy(task["candidate"])}
