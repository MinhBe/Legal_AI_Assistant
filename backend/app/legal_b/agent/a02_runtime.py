"""Unbound synthetic AgentRun worker. No tool dispatch, router or shared publisher."""
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.legal_b.auth.policy import Denied, Op, Scope
from app.legal_b.case_api.workflow import FixtureStore, identifier, packed


ACTIVE = {"QUEUED", "RUNNING"}
MAX_ATTEMPTS = 3
MAX_RUNS = 64
MAX_SECONDS = 60
PARTITION = "a02-fixture"


class Conflict(ValueError):
    pass


class RunSnapshot:
    """Exclusive local fixture writer (threads share one Runtime).

    The OS drops the lock on process exit. Never unlink the lock file while a
    worker may exist. Reuse B02 atomic snapshots; no power-loss/HA guarantee.
    """

    def __init__(self, path: Path):
        self._handle = path.with_suffix(".writer").open("a+b", buffering=0)
        try:
            self._handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.store = FixtureStore(path)
        except BaseException:
            self._handle.close()
            raise

    def __enter__(self):
        return self.store

    def __exit__(self, *_):
        self._handle.close()


@dataclass(frozen=True)
class Assignment:
    """Trusted sandbox manifest row, never agent/client-supplied."""

    scope: Scope
    task: str
    subject: str
    session: str
    grant: str
    epoch: int
    policy: str
    expires: float


@dataclass(frozen=True)
class Lease:
    run_id: str
    attempt_id: str
    worker: str


def b02_task_reader(store):
    """Private fixture bridge, called only within the SAME B01 authority fence
    used by B02 commands. Does not expose B02 rows/results to the worker.
    """
    def lookup(scope, task_id):
        row = store.read(f"{scope.org}:{scope.matter}") or {}
        return row.get("tasks", {}).get(task_id)
    return lookup


def _transition(run, state, reason, now):
    run["status"] = state
    run["history"].append({"revision": len(run["history"]) + 1, "status": state,
                           "reason": reason, "at": now,
                           "attempt": run["attempts"][-1]["id"] if run["attempts"] else None})


def _end_attempt(run, status, reason, now):
    if run["status"] == "RUNNING":
        run["attempts"][-1].update(status=status, reason=reason, stopped_at=now)


def _retry(run, status, reason, now):
    _end_attempt(run, status, reason, now)
    n = len(run["attempts"])
    delay = min(2 ** (n - 1), 4) + int(run["id"][-2:], 16) / 512
    if n < run["max_attempts"] and now + delay < run["deadline"]:
        run["not_before"] = now + delay
        _transition(run, "QUEUED", reason, now)
    else:
        _transition(run, "FAILED", reason, now)


class Runtime:
    """Single sandbox scheduler with capacity 1, finite deadlines, zero delegation.

    Store and authority adapters are trusted. Keep one Runtime per snapshot;
    clock is a trusted seconds clock with a common origin across restarts.
    Lock order: scheduler -> B01 -> B02 snapshot (read) -> A02 transaction.
    """

    def __init__(self, store, acl, task_lookup, assignments, *, clock):
        self._store, self._acl, self._task, self._clock = store, acl, task_lookup, clock
        self._assignments = {(a.scope, a.task): a for a in assignments}
        self._lock = Lock()

    def replace_assignment(self, row):
        """Fixture control plane only. Restart requires current manifest, not an old seed."""
        with self._lock:
            key = row.scope, row.task
            if key in self._assignments and row.epoch <= self._assignments[key].epoch:
                raise Conflict("assignment epoch must advance")
            self._assignments[key] = row

    @staticmethod
    def _identity(a):
        return [a.scope.org, a.scope.matter, a.task, a.subject, a.grant, a.epoch, a.policy]

    def _authorized(self, a, effect):
        if a is None or not self._clock() < a.expires:
            raise Denied()
        # A fresh B01 ticket is not itself a resume permit: require the pinned
        # grant and assignment epoch and, below, the pinned B02 task version.
        ticket = self._acl.prepare(a.session, a.scope, Op.WRITE)
        if ticket.grant_id != a.grant:
            raise Denied()

        def fenced():
            now = self._clock()
            # B01 fixture resolver runs under continue_job's authority lock.
            principal = self._acl._subject(a.session, now)
            if principal != a.subject or not now < a.expires:
                raise Denied()
            task = self._task(a.scope, a.task)
            if (not task or task["assignee"] != principal
                    or task["state"] not in {"READY", "IN_PROGRESS"}):
                raise Denied()
            return effect(task["version"])

        return self._acl.continue_job(a.session, a.scope, Op.WRITE, fenced, ticket=ticket)

    def _rows(self):
        return self._store.read(PARTITION) or {}

    def _apply(self, change):
        def transact(rows):
            rows = rows or {}
            return rows, change(rows), True
        return self._store.transact(PARTITION, transact)

    def admit(self, session, scope, task, *, key, profile="fixture", attempts=3, seconds=60):
        """Idempotent enqueue and work intent in a single commit. No external queue."""
        if (not all(identifier(x) for x in (scope.org, scope.matter, task, key))
                or profile != "fixture" or type(attempts) is not int or not 1 <= attempts <= MAX_ATTEMPTS
                or type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS):
            raise Conflict("invalid plan")
        with self._lock:
            a = self._assignments.get((scope, task))
            if a is None or a.session != session:
                raise Denied()
            identity, request = self._identity(a), [profile, attempts, seconds]

            def admit_version(version):
                rows = self._rows()
                for prior in rows.values():
                    pin = prior["assignment"]
                    if pin[:4] == identity[:4] and prior["key"] == key:
                        if pin != identity or prior["task_version"] != version:
                            raise Denied()
                        if prior["request"] != request:
                            raise Conflict("idempotency mismatch")
                        return prior["id"]
                    if pin[:3] == identity[:3] and prior["task_version"] == version:
                        raise Conflict("task version already admitted")
                if len(rows) >= MAX_RUNS:
                    raise Conflict("fixture capacity")
                now, run_id = self._clock(), uuid4().hex
                run = {"id": run_id, "assignment": identity, "task_version": version,
                       "key": key, "request": request, "deadline": now + seconds,
                       "not_before": now, "max_attempts": attempts, "attempts": [],
                       "history": [], "checkpoint": None, "effect": None, "result": None}
                _transition(run, "QUEUED", "admitted", now)

                def insert(rows):
                    rows[run_id] = run
                    return run_id
                return self._apply(insert)

            return self._authorized(a, admit_version)

    def _with_run(self, run, effect, *, session=None):
        org, matter, task, *_ = run["assignment"]
        a = self._assignments.get((Scope(org, matter), task))
        if a is None or self._identity(a) != run["assignment"] or (session is not None and session != a.session):
            raise Denied()

        def check(version):
            if version != run["task_version"]:
                raise Denied()
            return effect()
        return self._authorized(a, check)

    def _update(self, run, fn):
        return self._apply(lambda rows: fn(rows[run["id"]]))

    def _reconcile(self):
        for run in self._rows().values():
            if run["status"] not in ACTIVE:
                continue

            def recover():
                now = self._clock()
                if now >= run["deadline"]:
                    self._update(run, lambda r: self._stop(r, "FAILED", "deadline", now, "TIMED_OUT"))
                elif run["status"] == "RUNNING" and now >= run["attempts"][-1]["expires"]:
                    # No remote calls. The local effect either committed with its
                    # checkpoint or did not commit at all; both are replay-safe.
                    self._update(run, lambda r: _retry(r, "LOST", "lease_expired", now))

            try:
                self._with_run(run, recover)
            except Denied:
                self._update(run, lambda r: self._stop(r, "CANCELLED", "authorization_lost", self._clock()))

    def reconcile(self):
        with self._lock:
            self._reconcile()

    @staticmethod
    def _stop(run, state, reason, now, attempt_status=None):
        _end_attempt(run, attempt_status or state, reason, now)
        _transition(run, state, reason, now)

    def claim(self, worker):
        if not identifier(worker):
            raise Conflict("invalid worker")
        with self._lock:
            self._reconcile()
            rows = self._rows()
            if any(r["status"] == "RUNNING" for r in rows.values()):
                return None
            for run in rows.values():
                if run["status"] != "QUEUED" or self._clock() < run["not_before"]:
                    continue

                def start():
                    now = self._clock()
                    if now >= run["deadline"]:
                        return None
                    attempt_id = uuid4().hex

                    def commit(r):
                        r["attempts"].append({"id": attempt_id, "worker": worker, "status": "RUNNING",
                                              "started_at": now, "expires": min(now + 5, r["deadline"])})
                        _transition(r, "RUNNING", "claimed", now)
                        return Lease(r["id"], attempt_id, worker)
                    return self._update(run, commit)

                try:
                    lease = self._with_run(run, start)
                except Denied:
                    self._update(run, lambda r: self._stop(r, "CANCELLED", "authorization_lost", self._clock()))
                    continue
                if lease is not None:
                    return lease
            return None

    def _leased(self, lease, fn):
        with self._lock:
            run = self._rows().get(lease.run_id)
            if not run or run["status"] != "RUNNING":
                raise Conflict("stale lease")
            last = run["attempts"][-1]
            if (last["id"], last["worker"]) != (lease.attempt_id, lease.worker):
                raise Conflict("stale lease")

            def execute():
                now = self._clock()
                if now >= min(last["expires"], run["deadline"]):
                    raise Conflict("expired lease")
                return self._update(run, lambda r: fn(r, now))
            return self._with_run(run, execute)

    def heartbeat(self, lease):
        self._leased(lease, lambda r, now: r["attempts"][-1].update(expires=min(now + 5, r["deadline"])))

    @staticmethod
    def _checkpoint(run):
        # Synthetic reference only; no arbitrary bytes, prompts or external IO.
        ref = "fixture_" + run["id"]
        digest = sha256(packed([ref, run["assignment"], run["task_version"]]).encode("ascii")).hexdigest()
        return {"step": "fixture_effect", "revision": 1, "ref": ref, "sha256": digest}

    @staticmethod
    def _verified(run, expected):
        effect = run["effect"]
        return (effect is not None and effect["ref"] == expected["ref"]
                and any(a["id"] == effect["origin_attempt"] for a in run["attempts"])
                and run["checkpoint"] == expected)

    def commit_fixture_effect(self, lease):
        def commit(r, _):
            expected = self._checkpoint(r)
            if r["effect"] is None and r["checkpoint"] is None:
                # The ONLY side effect. Preserve its original producer on replay.
                r["effect"] = {"ref": expected["ref"], "origin_attempt": lease.attempt_id}
                r["checkpoint"] = expected
            elif not self._verified(r, expected):
                raise Conflict("checkpoint mismatch")
            return expected
        return self._leased(lease, commit)

    def succeed(self, lease):
        def commit(r, now):
            expected = self._checkpoint(r)
            if not self._verified(r, expected):
                raise Conflict("verified checkpoint required")
            r["result"] = expected
            self._stop(r, "SUCCEEDED", "fixture_complete", now)
        self._leased(lease, commit)

    def fail(self, lease, *, retryable=False):
        if retryable is True:
            self._leased(lease, lambda r, now: _retry(r, "FAILED", "transient", now))
        else:
            self._leased(lease, lambda r, now: self._stop(r, "FAILED", "permanent", now))

    def cancel(self, session, run_id):
        with self._lock:
            run = self._rows().get(run_id)
            if run is None or session is None:
                raise Denied()

            def commit():
                if run["status"] in ACTIVE:
                    now = self._clock()
                    state, reason, attempt = (("FAILED", "deadline", "TIMED_OUT") if now >= run["deadline"]
                                              else ("CANCELLED", "requested", "CANCELLED"))
                    self._update(run, lambda r: self._stop(r, state, reason, now, attempt))
            self._with_run(run, commit, session=session)

    def read(self, session, run_id):
        with self._lock:
            run = self._rows().get(run_id)
            if run is None or session is None:
                raise Denied()
            return self._with_run(run, lambda: {"id": run_id, "task_id": run["assignment"][2],
                                               "status": run["status"], "result": run["result"]},
                                  session=session)
