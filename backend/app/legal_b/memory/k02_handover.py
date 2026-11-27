"""Unbound K02 fixture: one matter/task, one trusted control-plane writer.

No payload ingestion, general retrieval, persistence of K02 state, or public API.
Lock order: K02 -> A02 (when invoked) -> B01 -> B02 store. The A02 lookup
runs under B01 and deliberately never acquires the K02 lock.
"""
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
from threading import Lock

from app.legal_b.agent.a02_runtime import Assignment, Runtime
from app.legal_b.auth.policy import Denied, Grant, Op, Scope
from app.legal_b.case_api.workflow import digest, identifier


ACTION_SET = frozenset({Op.READ, Op.OBJECT, Op.WRITE})  # WRITE required by A02
MISSING_FACTS = ("fixture-notice-receipt-unconfirmed",)
REMAINING_WORK = ("verify-fixture-timeline", "submit-for-human-review")
POLICY = "k02-fixture-v1"


class Conflict(ValueError):
    pass


@dataclass(frozen=True)
class ArtifactRef:
    artifact_id: str
    version_id: str
    manifest_hash: str


@dataclass(frozen=True)
class Plan:
    scope: Scope
    task: str
    task_version: int
    outgoing: Grant
    incoming: Grant
    required: tuple[ArtifactRef, ...]
    expires: int


class Handover:
    """Trusted fixture wiring (not request data). Start only with a current B02 row.

    Use a fresh A02 store or the current fixture authority/manifest, never rehydrate
    an old assignment from a snapshot. Do not bind B02/A02 legacy ports for D;
    the task replacement is a K02 overlay, not a canonical B02 write.
    """

    def __init__(self, acl, cases, runs, plan, *, old_session, new_session,
                 reviewer, review_expires, clock):
        old, new = plan.outgoing, plan.incoming
        if (old.scope != plan.scope or new.scope != plan.scope or old.id == new.id
                or len({old.subject, new.subject, reviewer}) != 3
                or not ACTION_SET <= old.actions or new.actions != ACTION_SET
                or not new.active or new.revision != 1
                or not clock() < plan.expires == new.expires <= old.expires
                or not 1 <= len(plan.required) <= 8
                or len(set(plan.required)) != len(plan.required)
                or not all(map(identifier, (plan.scope.org, plan.scope.matter, plan.task)))):
            raise Conflict("invalid fixture plan")
        self._acl, self._cases, self._plan, self._clock = acl, cases, plan, clock
        self._old_session, self._new_session = old_session, new_session
        self._reviewer, self._review_expires = reviewer, review_expires
        self._lock = Lock()
        self._phase = "OUTGOING"
        self._history, self._versions = [], []
        self._current = self._review = None
        self._review_session = None  # never in plan hash, brief or journal
        self._plan_hash = digest([POLICY, asdict(plan.scope), plan.task, plan.task_version,
                                  [[g.id, g.subject, g.revision, g.expires,
                                    sorted(op.value for op in g.actions)] for g in (old, new)],
                                  [asdict(ref) for ref in plan.required], plan.expires])
        self._runtime = Runtime(runs, acl, self._run_task, [self._assignment(old, old_session, 1)],
                                clock=clock)

    def _assignment(self, grant, session, epoch):
        return Assignment(grant.scope, self._plan.task, grant.subject, session, grant.id,
                          epoch, POLICY, min(grant.expires, self._plan.expires))

    def _record(self, action, **fields):
        self._history.append(dict(seq=len(self._history) + 1, action=action,
                                  at=self._clock(), **fields))

    def _row(self):
        scope = self._plan.scope
        return self._cases.read(f"{scope.org}:{scope.matter}") or {}

    def _base_task(self, row):
        task = row.get("tasks", {}).get(self._plan.task)
        if (not task or task["version"] != self._plan.task_version
                or task["assignee"] != self._plan.outgoing.subject
                or task["state"] not in {"READY", "IN_PROGRESS"}
                or task["candidate"] is not None or task["submission"] is not None):
            raise Denied()
        return task

    def _source(self, row, ref):
        """Pure authoritative validity check. Caller must also authorize access."""
        header = row.get("artifacts", {}).get(ref.artifact_id) or {}
        item = header.get("versions", {}).get(ref.version_id)
        if item and header.get("current") == ref.version_id and item["state"] == "APPROVED":
            manifest = item["manifest"]
            s = self._plan.scope
            if ((manifest["organization_id"], manifest["matter_id"], manifest["artifact_id"],
                 manifest["version_id"]) == (s.org, s.matter, ref.artifact_id, ref.version_id)
                    and item["hash"] == ref.manifest_hash == digest(manifest)
                    and manifest["evidence_refs"] and item.get("verified_as_of")):
                try:
                    content = bytes.fromhex(item["synthetic_bytes_hex"])
                except (KeyError, TypeError, ValueError):
                    return None
                if (len(content) <= 4096 and content.startswith(b"SYNTHETIC:")
                        and sha256(content).hexdigest() == manifest["content_hash"]):
                    return item
        return None

    def _inputs(self, row):
        items = [self._source(row, ref) for ref in self._plan.required]
        if any(item is None for item in items):
            raise Denied()
        return items

    def _run_task(self, scope, task_id):
        # A02 calls with its B01 WRITE fence already held. Pins the same approved
        # input set at admit, claim, every effect, and commit, without a cache.
        if (scope, task_id) != (self._plan.scope, self._plan.task) or self._phase == "HELD":
            return None
        try:
            row = self._row()
            task = self._base_task(row)
            if self._phase == "INCOMING":
                self._ticket(self._new_session, self._plan.incoming, Op.OBJECT)
            self._inputs(row)
            if self._phase == "INCOMING":
                return {**task, "assignee": self._plan.incoming.subject, "version": task["version"] + 1}
            return task
        except Denied:
            return None

    def _ticket(self, session, grant, op):
        # All _ticket/_subject calls here are under the B01 fixture lock.
        ticket = self._acl._ticket(session, self._plan.scope, op)
        if ticket.grant_id != grant.id or self._acl._subject(session, self._clock()) != grant.subject:
            raise Denied()

    def _participant(self, session, scope, phase=None):
        if (scope != self._plan.scope or self._phase == "HELD"
                or (phase is not None and self._phase != phase)
                or not self._clock() < self._plan.expires):
            raise Denied()
        old = self._phase == "OUTGOING"
        if session != (self._old_session if old else self._new_session):
            raise Denied()
        grant = self._plan.outgoing if old else self._plan.incoming
        self._ticket(session, grant, Op.OBJECT)
        self._ticket(session, grant, Op.READ)
        self._base_task(self._row())
        return grant.subject

    def _reviewer_now(self, session):
        self._acl._ticket(session, self._plan.scope, Op.OBJECT)
        if (self._acl._subject(session, self._clock()) != self._reviewer
                or not self._clock() < self._review_expires):
            raise Denied()

    def review_plan(self, reviewer_session):
        with self._lock, self._acl._fence:
            self._reviewer_now(reviewer_session)
            if self._phase != "OUTGOING" or not self._clock() < self._plan.expires:
                raise Denied()
            row = self._row()
            self._base_task(row)
            self._inputs(row)
            if self._review is None:
                self._review = self._plan_hash
                self._record("HANDOVER_APPROVED", actor=self._reviewer, digest=self._review)
            self._review_session = reviewer_session
            return self._review

    def _exclusive(self, *, outgoing):
        """Check ALL live matter grants, not just the selected session's ticket."""
        plan = self._plan
        expected = {plan.outgoing} if outgoing else set()
        found = {g for g in self._acl._grants.values() if g.scope == plan.scope and g.active
                 and self._clock() < g.expires and g.subject in {plan.outgoing.subject, plan.incoming.subject}}
        if found != expected:
            raise Denied()

    def apply(self, manager_session, approved_digest):
        """Revoke -> cancel/recheck -> grant separately. Partial failure stays HELD.

        Only the trusted fixture control plane can change grants/assignments. B01
        independently checks the manager's scoped mandate on both mutations.
        """
        with self._lock:
            p = self._plan
            with self._acl._fence:
                if self._phase != "OUTGOING" or self._review is None or self._review != approved_digest:
                    raise Denied()
                self._reviewer_now(self._review_session)
                self._participant(self._old_session, p.scope, "OUTGOING")
                self._exclusive(outgoing=True)
                row = self._row()
                self._base_task(row)
                self._inputs(row)
            self._acl.revoke(manager_session, p.scope, p.outgoing.id)
            self._phase = "HELD"
            self._record("OUTGOING_REVOKED", grant=p.outgoing.id)
            self._runtime.reconcile()
            self._record("RUNS_RECHECKED")
            with self._acl._fence:
                self._exclusive(outgoing=False)
                self._reviewer_now(self._review_session)
                self._base_task(row := self._row())
                self._inputs(row)
                if (not self._clock() < p.expires
                        or self._acl._subject(self._new_session, self._clock()) != p.incoming.subject):
                    raise Denied()
            self._acl.grant(manager_session, p.incoming)
            try:
                self._runtime.replace_assignment(self._assignment(p.incoming, self._new_session, 2))
                with self._acl._fence:
                    self._ticket(self._new_session, p.incoming, Op.OBJECT)
                    self._ticket(self._new_session, p.incoming, Op.WRITE)
                    self._base_task(row := self._row())
                    self._inputs(row)
                    self._phase = "INCOMING"
            except Exception:
                self._acl.revoke(manager_session, p.scope, p.incoming.id)
                raise
            self._record("INCOMING_ASSIGNED", grant=p.incoming.id, task_version=p.task_version + 1)

    def rollback_handover(self, manager_session):
        with self._lock:
            if self._phase != "INCOMING":
                raise Denied()
            p = self._plan
            self._acl.revoke(manager_session, p.scope, p.incoming.id)
            self._phase = "HELD"
            self._record("HANDOVER_HELD", grant=p.incoming.id)
            self._runtime.reconcile()

    def brief(self, session, scope):
        with self._lock, self._acl._fence:
            self._participant(session, scope, "INCOMING")
            row = self._row()
            task, items = self._base_task(row), self._inputs(row)
            return {"task": task["id"], "task_version": task["version"] + 1,
                    "status": task["state"], "owner": asdict(scope),
                    "required_artifacts": [asdict(ref) for ref in self._plan.required],
                    "evidence": [{"refs": list(i["manifest"]["evidence_refs"]),
                                  "as_of": i["verified_as_of"]} for i in items],
                    "missing_facts": MISSING_FACTS, "remaining_work": REMAINING_WORK}

    def read_artifact(self, session, scope, ref):
        with self._lock, self._acl._fence:
            self._participant(session, scope, "INCOMING")
            if ref not in self._plan.required:
                raise Denied()
            item = self._inputs(self._row())[self._plan.required.index(ref)]
            return bytes.fromhex(item["synthetic_bytes_hex"])

    def resume(self, session, scope, *, key):
        with self._lock:
            if scope != self._plan.scope or self._phase != "INCOMING" or session != self._new_session:
                raise Denied()
            return self._runtime.admit(session, scope, self._plan.task, key=key)

    def _draft(self, actor, ref, expires, restored):
        if (len(self._versions) >= 32 or type(expires) is not int
                or not self._clock() < expires <= self._plan.expires
                or ref not in self._plan.required or not self._source(self._row(), ref)):
            raise Denied()
        version = len(self._versions) + 1
        entry = {"scope": "matter", "binding": asdict(self._plan.scope), "task": self._plan.task,
                 "entry": "fixture-input-hint", "version": version, "previous": version - 1 or None,
                 "restores": restored, "source": asdict(ref), "creator": actor,
                 "created": self._clock(), "policy": POLICY, "expires": expires}
        value = digest(entry)
        self._versions.append(dict(body=entry, digest=value, state="DRAFT", review=None))
        self._record("MEMORY_DRAFT", actor=actor, version=version, digest=value)
        return version, value

    def propose_hint(self, session, scope, ref, *, expires, restore_version=None):
        with self._lock, self._acl._fence:
            actor = self._participant(session, scope)
            if restore_version is not None:
                prior = self._version(restore_version)
                if (prior["state"] != "SUPERSEDED" or prior["body"]["source"] != asdict(ref)
                        or type(expires) is not int or expires > prior["body"]["expires"]):
                    raise Denied()
            return self._draft(actor, ref, expires, restore_version)

    def _version(self, version):
        if type(version) is not int or not 1 <= version <= len(self._versions):
            raise Denied()
        return self._versions[version - 1]

    def _fresh(self, row):
        body = row["body"]
        return (self._clock() < body["expires"] and row["digest"] == digest(body)
                and self._source(self._row(), ArtifactRef(**body["source"])) is not None)

    def approve_hint(self, session, version, observed_digest):
        with self._lock, self._acl._fence:
            self._reviewer_now(session)
            row = self._version(version)
            if (self._phase == "HELD" or version != len(self._versions) or row["state"] != "DRAFT"
                    or row["digest"] != observed_digest or row["body"]["creator"] == self._reviewer):
                raise Denied()
            if not self._fresh(row):
                self._quarantine(row, "stale")
                raise Denied()
            if self._current:
                current = self._version(self._current)
                if self._fresh(current):
                    current["state"] = "SUPERSEDED"
                    self._record("MEMORY_SUPERSEDED", version=self._current)
                else:
                    self._quarantine(current, "stale")
            self._current = version
            row.update(state="ACTIVE", review={"actor": self._reviewer, "at": self._clock(),
                                               "digest": observed_digest})
            self._record("MEMORY_APPROVED", version=version, actor=self._reviewer, digest=observed_digest)

    def _quarantine(self, row, reason):
        version = row["body"]["version"]
        row["state"] = "QUARANTINED"
        if self._current == version:
            self._current = None
        self._record("MEMORY_QUARANTINED", version=version, reason=reason)

    def _expire_current_locked(self):
        if self._current is not None:
            row = self._version(self._current)
            if self._clock() >= row["body"]["expires"]:
                self._quarantine(row, "retention-expired")

    def _reconcile_memory_expiry(self):
        """Trusted fixture maintenance only; never bind to a request handler."""
        with self._lock:
            self._expire_current_locked()

    def quarantine_hint(self, session):
        with self._lock, self._acl._fence:
            self._reviewer_now(session)
            self._quarantine(self._version(self._current), "review-hold")

    def hint(self, session, scope):
        with self._lock, self._acl._fence:
            self._participant(session, scope)
            row = self._version(self._current)
            if not self._fresh(row):
                self._quarantine(row, "stale")
                raise Denied()
            return {"version": self._current, "candidate_source": dict(row["body"]["source"]),
                    "use": "lookup-only-not-authority"}

    def review_history(self, session):
        with self._lock, self._acl._fence:
            self._reviewer_now(session)
            self._expire_current_locked()
            return deepcopy({"decisions": self._history, "memory_versions": self._versions})
