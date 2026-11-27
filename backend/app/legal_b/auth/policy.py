"""B01 sandbox ACL core; no HTTP, DB, runtime auth, or network bindings.

Session refs, adapters, seeded rows and clocks are server inputs, not request fields.
Only bounded synchronous fixture effects may run under the in-memory fence.
"""
from dataclasses import dataclass, replace
from enum import Enum
from threading import Lock
from time import monotonic


class Denied(PermissionError):
    def __init__(self, status=404):
        self.status = status
        super().__init__("authorization denied")


class Op(Enum):
    READ = "matter.read"
    WRITE = "matter.draft.write"
    SEARCH = "matter.search"
    OBJECT = "matter.artifact.read"
    EVENT = "matter.events.read"
    EXPORT = "unbound-export"


_LAWYER = frozenset({Op.READ, Op.WRITE, Op.SEARCH, Op.OBJECT, Op.EVENT})
_ASSIGNMENT_MANAGE = "matter.assignment.manage"


@dataclass(frozen=True)
class Scope:
    org: str
    matter: str


@dataclass(frozen=True)
class Session:
    subject: str
    realm: str
    expires: float
    active: bool = True


@dataclass(frozen=True)
class Membership:
    roles: frozenset[str]
    active: bool = True
    permits: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Matter:
    state: str
    party_revision: int
    clearance_revision: int | None
    eligible: frozenset[str]
    clearance_expires: float = 0


@dataclass(frozen=True)
class Grant:
    id: str
    scope: Scope
    subject: str
    actions: frozenset[Op]
    expires: float
    revision: int = 1
    active: bool = True


@dataclass(frozen=True)
class Ticket:
    authority: object
    generation: int
    session_ref: str
    scope: Scope
    op: Op
    grant_id: str


class Authority:
    """One-process reference fence. Never serialize Ticket or accept it from HTTP.

    Generation invalidation is deliberately global and conservative in the fake;
    production requires durable scoped epochs and synchronization with sinks.
    """

    def __init__(self, *, sessions, members, matters, grants, mandates, clock=monotonic):
        self._sessions = dict(sessions)
        self._members = dict(members)
        self._matters = dict(matters)
        self._grants = {g.id: g for g in grants}
        self._mandates = dict(mandates)  # (manager subject, Scope) -> action subset
        self._clock = clock
        self._fence = Lock()
        self._generation = 0
        self._identity = object()
        self._audit = []  # fixture history only, not a durable outbox

    def _subject(self, ref, now):
        row = self._sessions.get(ref)
        if row is None or row.realm != "b01-fixture" or not row.active or not now < row.expires:
            raise Denied(401)
        return row.subject

    def _member(self, scope, subject):
        member = self._members.get((scope.org, subject))
        if scope not in self._matters or member is None or not member.active:
            raise Denied()
        return member

    def _ticket(self, ref, scope, op):
        now = self._clock()
        subject = self._subject(ref, now)
        member = self._member(scope, subject)
        matter = self._matters[scope]
        if type(op) is not Op or op not in _LAWYER or "assigned_lawyer" not in member.roles:
            raise Denied()
        if op is Op.READ and matter.state == "INTAKE":
            pass  # caller can only return the minimum summary (no merits)
        elif not (matter.state == "OPEN" and matter.clearance_revision == matter.party_revision
                  and now < matter.clearance_expires and subject in matter.eligible):
            raise Denied()
        for grant in self._grants.values():
            if (grant.scope == scope and grant.subject == subject and grant.active
                    and now < grant.expires and op in grant.actions):
                return Ticket(self._identity, self._generation, ref, scope, op, grant.id)
        raise Denied()

    def prepare(self, session_ref, scope, op):
        """Authorize admission and capture the fence for a new server-owned job."""
        with self._fence:
            return self._ticket(session_ref, scope, op)

    def execute(self, session_ref, scope, op, effect):
        """Run a new synchronous effect, never a queued continuation.

        Effects on both paths must resolve/filter each row in the exact scope
        and must not await, reenter, leak via callbacks or return lazy handles.
        """
        with self._fence:
            self._ticket(session_ref, scope, op)
            return effect()

    def continue_job(self, session_ref, scope, op, effect, *, ticket=None):
        """Require the original ticket at dispatch, commit and each guarded delivery."""
        with self._fence:
            if type(ticket) is not Ticket:
                raise Denied()
            if ticket != self._ticket(session_ref, scope, op):
                raise Denied()
            return effect()

    def _manager(self, ref, scope, actions, now):
        actor = self._subject(ref, now)
        member = self._member(scope, actor)
        allowed = self._mandates.get((actor, scope), frozenset())
        if ("org_admin" not in member.roles or _ASSIGNMENT_MANAGE not in member.permits
                or not actions or not actions <= allowed):
            raise Denied()
        return actor

    def grant(self, manager_ref, grant):
        """Internal seeded command only. The caller resolves the target server-side."""
        with self._fence:
            now = self._clock()
            actor = self._manager(manager_ref, grant.scope, grant.actions, now)
            member = self._member(grant.scope, grant.subject)
            matter = self._matters[grant.scope]
            if (actor == grant.subject or "assigned_lawyer" not in member.roles
                    or grant.id in self._grants or not grant.active or grant.revision != 1
                    or not now < grant.expires or not grant.actions <= _LAWYER):
                raise Denied()
            if matter.state == "INTAKE":
                if grant.actions != frozenset({Op.READ}):
                    raise Denied()
            elif not (matter.state == "OPEN" and grant.subject in matter.eligible
                      and matter.party_revision == matter.clearance_revision
                      and now < matter.clearance_expires):
                raise Denied()
            self._grants[grant.id] = grant
            self._generation += 1
            self._audit.append(("grant", actor, grant.scope, grant.id, 1))

    def revoke(self, manager_ref, scope, grant_id):
        with self._fence:
            now = self._clock()
            self._subject(manager_ref, now)
            grant = self._grants.get(grant_id)
            if grant is None or grant.scope != scope:
                raise Denied()
            actor = self._manager(manager_ref, scope, grant.actions, now)
            if not grant.active:
                return
            revision = grant.revision + 1
            self._grants[grant_id] = replace(grant, active=False, revision=revision)
            self._generation += 1
            self._audit.append(("revoke", actor, scope, grant.id, revision))

    def end_session(self, verified_session_ref):
        """Trusted session-store operation, not an arbitrary client revocation API."""
        with self._fence:
            row = self._sessions.get(verified_session_ref)
            if row is not None and row.active:
                self._sessions[verified_session_ref] = replace(row, active=False)
                self._generation += 1

    def offboard(self, scope_org, subject):
        """Trusted membership-store operator only; preserve revoked/retired rows."""
        with self._fence:
            key = (scope_org, subject)
            row = self._members.get(key)
            if row is not None and row.active:
                self._members[key] = replace(row, active=False)
                self._generation += 1
                for grant_id, grant in self._grants.items():
                    if grant.scope.org == scope_org and grant.subject == subject and grant.active:
                        self._grants[grant_id] = replace(grant, active=False, revision=grant.revision + 1)
                self._audit.append(("offboard", scope_org, subject))
