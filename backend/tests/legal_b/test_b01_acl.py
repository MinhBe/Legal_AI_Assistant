"""B01: authorization oracles against bounded in-memory ports, not legacy HTTP."""
import unittest

from app.legal_b.auth.policy import Authority, Denied, Grant, Matter, Membership, Op, Scope, Session

A, A2, B = Scope("org-a", "m1"), Scope("org-a", "m2"), Scope("org-b", "m1")
ACTIONS = frozenset({Op.READ, Op.WRITE, Op.SEARCH, Op.OBJECT, Op.EVENT})
READ = frozenset({Op.READ})
LAWYER = Membership(frozenset({"assigned_lawyer"}))
ADMIN = Membership(frozenset({"org_admin"}), permits=frozenset({"matter.assignment.manage"}))
# Ports are test-only (no URL, HTTP router, files/DB, publisher, or provider).
PORTS = {
    "summary": Op.READ, "metadata": Op.WRITE, "query": Op.SEARCH,
    "storage": Op.OBJECT, "event": Op.EVENT, "export": Op.EXPORT,
}


class FixturePorts:
    def __init__(self, authority):
        self.authority = authority
        self.rows = {"ref-a": A, "ref-a2": A2, "ref-b": B}
        self.cache = {}
        self.effects = []

    def use(self, port, session, scope, ref=None):
        op, effect = self._resolve(port, session, scope, ref)
        return self.authority.execute(session, scope, op, effect)

    def resume(self, port, session, scope, ref=None, **kwargs):
        op, effect = self._resolve(port, session, scope, ref)
        return self.authority.continue_job(session, scope, op, effect, **kwargs)

    def _resolve(self, port, session, scope, ref):
        op = PORTS.get(port)
        if op is None:
            raise Denied()  # no fallback for any unbound operation

        def effect():
            if port in {"storage", "event", "metadata"} and self.rows.get(ref) != scope:
                raise Denied()
            self.effects.append((port, scope))
            if port == "query":
                # Scoped partition + session; a cache hit is still behind execute().
                return self.cache.setdefault((session, scope), tuple(
                    r for r, actual in self.rows.items() if actual == scope))
            if port == "summary":
                return scope.matter  # fixture summary, no artifact bytes
            return ref

        return op, effect


class B01Tests(unittest.TestCase):
    def setUp(self):
        self.now = 10
        self.auth = self.make_authority()
        self.ports = FixturePorts(self.auth)

    def make_authority(self, admin=ADMIN):
        open_matter = Matter("OPEN", 1, 1, frozenset({"a", "b"}), 50)
        return Authority(
            sessions={"s-a": Session("a", "b01-fixture", 70),
                      "s-b": Session("b", "b01-fixture", 70),
                      "s-demo": Session("a", "demo", 70)},
            members={(A.org, "a"): LAWYER, (A.org, "b"): admin, (B.org, "b"): LAWYER},
            matters={A: open_matter, A2: Matter("INTAKE", 1, None, frozenset()), B: open_matter},
            grants=[Grant("ga", A, "a", ACTIONS, 30), Grant("gb", B, "b", ACTIONS, 65)],
            mandates={("b", A): ACTIONS, ("b", A2): READ}, clock=lambda: self.now)

    def deny(self, fn, *args, status=404, **kwargs):
        with self.assertRaises(Denied) as error:
            fn(*args, **kwargs)
        self.assertEqual(error.exception.status, status)

    def test_positive_controls_all_fixture_ports(self):
        self.assertEqual(self.ports.use("summary", "s-a", A), "m1")
        self.assertEqual(self.ports.use("query", "s-a", A), ("ref-a",))
        for port in ("storage", "metadata", "event"):
            self.assertEqual(self.ports.use(port, "s-a", A, "ref-a"), "ref-a")
        self.assertEqual(self.ports.use("query", "s-b", B), ("ref-b",))

    def test_cross_org_and_cross_matter_every_port(self):
        for scope, ref in [(B, "ref-b"), (A2, "ref-a2")]:
            for port in PORTS:
                with self.subTest(scope=scope, port=port):
                    self.deny(self.ports.use, port, "s-a", scope, ref)
        self.assertEqual(self.ports.effects, [])

    def test_refs_rechecked_under_authorized_parent(self):
        for port in ("storage", "metadata", "event"):
            for ref in ("ref-a2", "ref-b", "unknown"):
                self.deny(self.ports.use, port, "s-a", A, ref)
        self.assertEqual(self.ports.effects, [])

    def test_admin_does_not_inherit_merits(self):
        self.deny(self.ports.use, "summary", "s-b", A)
        self.deny(self.ports.use, "query", "s-b", A)
        self.deny(self.auth.grant, "s-b", Grant("self", A, "b", READ, 40))
        self.deny(self.auth.revoke, "s-b", B, "gb")

    def test_admin_with_matter_mandate_but_no_permit_cannot_manage_assignments(self):
        auth = self.make_authority(admin=Membership(frozenset({"org_admin"})))
        self.deny(auth.grant, "s-b", Grant("new", A, "a", READ, 40))
        self.deny(auth.revoke, "s-b", A, "ga")
        self.assertEqual(auth._audit, [])
        self.assertNotIn("new", auth._grants)
        self.assertEqual(auth.prepare("s-a", A, Op.READ).grant_id, "ga")

    def test_export_and_unbound_paths_default_deny(self):
        for port in ("export", "legacy-review-package", "legacy-upload", "legacy-report", "sse-http"):
            self.deny(self.ports.use, port, "s-a", A, "ref-a")
        self.deny(self.auth.prepare, "s-a", A, "matter.read")
        self.assertEqual(self.ports.effects, [])

    def test_warm_cache_is_not_authority(self):
        self.assertEqual(self.ports.use("query", "s-a", A), ("ref-a",))
        self.deny(self.ports.use, "query", "s-b", A)
        self.auth.revoke("s-b", A, "ga")
        self.deny(self.ports.use, "query", "s-a", A)
        self.assertEqual(self.ports.effects, [("query", A)])

    def test_job_continuation_requires_ticket_even_with_current_grant(self):
        ticket = self.auth.prepare("s-a", A, Op.READ)
        self.deny(self.ports.resume, "summary", "s-a", A)
        self.deny(self.ports.resume, "summary", "s-a", A, ticket=None)
        self.assertEqual(self.ports.effects, [])
        self.assertEqual(self.ports.resume("summary", "s-a", A, ticket=ticket), "m1")

    def test_revoke_between_prepare_and_dispatch_commit_or_replay(self):
        jobs = [(port, self.auth.prepare("s-a", A, PORTS[port]))
                for port in ("query", "metadata", "event")]
        self.assertEqual(self.ports.use("event", "s-a", A, "ref-a"), "ref-a")
        self.auth.revoke("s-b", A, "ga")
        self.auth.revoke("s-b", A, "ga")  # idempotent, no duplicate fact in history
        for port, ticket in jobs:
            self.deny(self.ports.resume, port, "s-a", A, "ref-a", ticket=ticket)
        self.deny(self.ports.use, "event", "s-a", A, "ref-a")
        self.assertEqual(self.ports.effects, [("event", A)])
        self.assertEqual(self.auth._audit, [("revoke", "b", A, "ga", 2)])

    def test_fresh_grant_does_not_resurrect_old_work(self):
        ticket = self.auth.prepare("s-a", A, Op.READ)
        self.auth.revoke("s-b", A, "ga")
        self.deny(self.auth.grant, "s-b", Grant("ga", A, "a", READ, 60))
        self.auth.grant("s-b", Grant("ga-new", A, "a", READ, 60))
        self.deny(self.ports.resume, "summary", "s-a", A, ticket=ticket)
        self.deny(self.ports.resume, "summary", "s-a", A)
        self.assertEqual(self.ports.effects, [])
        self.assertEqual(self.ports.use("summary", "s-a", A), "m1")
        fresh_ticket = self.auth.prepare("s-a", A, Op.READ)
        self.assertEqual(self.ports.resume("summary", "s-a", A, ticket=fresh_ticket), "m1")
        self.deny(self.ports.use, "metadata", "s-a", A, "ref-a")

    def test_queued_scope_and_op_are_exact(self):
        ticket = self.auth.prepare("s-a", A, Op.READ)
        self.deny(self.ports.resume, "query", "s-a", A, ticket=ticket)
        self.deny(self.ports.resume, "summary", "s-b", B, ticket=ticket)
        self.ports.resume("summary", "s-a", A, ticket=ticket)

    def test_clearance_expiry_rechecked(self):
        ticket = self.auth.prepare("s-b", B, Op.WRITE)
        self.now = 50
        self.deny(self.ports.resume, "metadata", "s-b", B, "ref-b", ticket=ticket)

    def test_grant_expiry_and_session_invalidation(self):
        ticket = self.auth.prepare("s-a", A, Op.READ)
        self.now = 30
        self.deny(self.ports.resume, "summary", "s-a", A, ticket=ticket)
        ticket = self.auth.prepare("s-b", B, Op.READ)
        self.auth.end_session("s-b")
        self.deny(self.ports.resume, "summary", "s-b", B, ticket=ticket, status=401)

    def test_session_expiry_has_no_grace(self):
        self.now = 70
        self.deny(self.ports.use, "summary", "s-a", A, status=401)

    def test_offboard_is_org_local_and_leaves_no_scope_authority(self):
        self.auth.offboard(A.org, "b")
        self.deny(self.auth.revoke, "s-b", A, "ga")
        self.assertEqual(self.ports.use("summary", "s-b", B), "m1")
        self.auth.offboard(A.org, "a")
        self.deny(self.ports.use, "summary", "s-a", A)

    def test_demo_and_missing_session_never_resolve(self):
        for ref in ("s-demo", "unknown", None):
            self.deny(self.ports.use, "summary", ref, A, status=401)
        self.assertEqual(self.ports.effects, [])

    def test_intake_grant_is_summary_only(self):
        self.deny(self.auth.grant, "s-b", Grant("a2", A2, "a", ACTIONS, 20))
        self.auth.grant("s-b", Grant("a2", A2, "a", READ, 20))
        self.assertEqual(self.ports.use("summary", "s-a", A2), "m2")
        for port in set(PORTS) - {"summary"}:
            self.deny(self.ports.use, port, "s-a", A2, "ref-a2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
