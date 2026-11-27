"""Only synthetic rows. Scratch snapshots stay under K02_OUTPUT_DIR."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.legal_b.agent.a02_runtime import Conflict as RunConflict, PARTITION
from app.legal_b.auth.policy import Authority, Denied, Grant, Matter, Membership, Op, Scope, Session
from app.legal_b.case_api.workflow import FixtureStore, Rejected, ReviewPermission, Seats, Staged, Workflow
from app.legal_b.memory.k02_handover import ACTION_SET, ArtifactRef, Handover, Plan


class HandoverTests(unittest.TestCase):
    def setUp(self):
        f = self.fixture = json.loads(Path(__file__).with_name("handover_fixture.json").read_text("utf-8"))
        output = Path(os.environ["K02_OUTPUT_DIR"]).resolve(strict=True)
        temp = TemporaryDirectory(dir=output)
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        self.cases, self.runs = [FixtureStore(directory / f"{name}.json") for name in ("cases", "runs")]
        self.now = f["clock_start"]
        self.scope = s = Scope(f["organization"], f["matter"])
        self.other_scope = Scope(s.org, f["unrelated_matter"])
        self.cross_org = Scope("other-org", s.matter)
        roles = {"B": f["outgoing"], "D": f["incoming"], "R": f["reviewer"], "M": f["manager"]}
        self.roles = roles
        sessions = {k: Session(v, "b01-fixture", 100) for k, v in roles.items()}
        sessions["another-B-session"] = sessions["B"]
        members = {(s.org, v): Membership(frozenset({"org_admin"} if k == "M" else {"assigned_lawyer"}),
                                         permits=frozenset({"matter.assignment.manage"} if k == "M" else ()))
                   for k, v in roles.items()}
        opened = Matter(f["case_state"], 1, 1, frozenset(roles.values()), 100)
        self.old = Grant("grant-B", s, roles["B"], ACTION_SET, 100)
        self.new = Grant("grant-D", s, roles["D"], ACTION_SET, f["handover_expires"])
        grants = [self.old, Grant("grant-R", s, roles["R"], frozenset({Op.OBJECT}), 100),
                  Grant("grant-B-unrelated", self.other_scope, roles["B"], ACTION_SET, 100)]
        self.acl = Authority(sessions=sessions, members=members, matters={s: opened, self.other_scope: opened},
                             grants=grants, mandates={(roles["M"], s): ACTION_SET}, clock=lambda: self.now)
        self.stages, self.seq = {}, 0
        self.workflow = Workflow(self.acl, self.cases, subjects=roles,
                                 opened={s: Seats(roles["B"], roles["R"])},
                                 stage_lookup=self.stages.get, evidence={s: {f["evidence_ref"]: f["as_of"]}},
                                 clock=lambda: self.now,
                                 review_permits={(s, roles["R"], p): 100 for p in ReviewPermission})
        source_task = self.make_ready()
        source_task = self.command("start", source_task)
        self.bytes = f["approved_artifact_bytes"].encode("ascii")
        self.stages["stage"] = Staged(s, roles["B"], source_task["entity_id"], None, 100,
                                      self.bytes, sha256(self.bytes).hexdigest())
        source_task = self.command("draft", source_task, {"kind": "memo", "staged_ref": "stage",
                                                          "evidence_refs": [f["evidence_ref"]]})
        pin = {"candidate": source_task["candidate"]}
        source_task = self.command("verify", source_task, pin, session="R")
        source_task = self.command("submit", source_task, pin)
        approved = self.command("decide", source_task, dict(pin, decision="APPROVE",
                                                            reason="fixture-criteria-met"), session="R")
        self.assertEqual(approved["state"], "DONE")
        self.ref = ArtifactRef(**approved["candidate"])
        ready = self.make_ready([approved["entity_id"]])
        self.task, self.version = ready["entity_id"], ready["version"]
        plan = Plan(s, self.task, self.version, self.old, self.new, (self.ref,), f["handover_expires"])
        self.flow = Handover(self.acl, self.cases, self.runs, plan, old_session="B", new_session="D",
                             reviewer=roles["R"], review_expires=90, clock=lambda: self.now)
        self.runtime = self.flow._runtime  # trusted worker harness, never client-accessible

    def command(self, action, task=None, body=None, *, session="B"):
        self.seq += 1
        version = task["version"] if task else 1
        return self.workflow.command(session, self.scope, action, body or {}, key=f"cmd-{self.seq}",
                                     task_id=task and task["entity_id"], etag=f'"v{version}"')

    def make_ready(self, deps=()):
        new = self.command("create_task", body={"template": "fixture-memo-v1", "depends_on": list(deps)})
        return self.command("ready", self.command("assign", new))

    def transfer(self):
        self.flow.apply("M", self.flow.review_plan("R"))

    def publish(self, author, expires, restore=None):
        version, digest = self.flow.propose_hint(author, self.scope, self.ref, expires=expires,
                                                 restore_version=restore)
        self.flow.approve_hint("R", version, digest)
        return version

    def invalidate_source(self):
        # Trusted fixture authority simulates quarantine at the source. This does
        # not register a new B02 operation or a K02 right to mutate artifacts.
        def update(row):
            row["artifacts"][self.ref.artifact_id]["versions"][self.ref.version_id]["state"] = "SUPERSEDED"
            return row, None, True
        self.cases.transact(f"{self.scope.org}:{self.scope.matter}", update)

    def test_revoke_running_B_then_D_resumes_same_task_with_artifact(self):
        old_id = self.runtime.admit("B", self.scope, self.task, key="old-run")
        old_lease = self.runtime.claim("worker-old")
        self.assertEqual(old_lease.run_id, old_id)
        self.transfer()
        old = self.runs.read(PARTITION)[old_id]
        self.assertEqual((old["status"], old["attempts"][-1]["status"], old["history"][-1]["reason"]),
                         ("CANCELLED", "CANCELLED", "authorization_lost"))
        self.assertIsNone(old["effect"])
        with self.assertRaises(RunConflict):
            self.runtime.commit_fixture_effect(old_lease)
        for session in ("B", "another-B-session"):
            with self.assertRaises(Denied):
                self.acl.prepare(session, self.scope, Op.OBJECT)
            with self.assertRaises(Denied):
                self.flow.brief(session, self.scope)
        self.assertEqual(self.acl.prepare("B", self.other_scope, Op.OBJECT).grant_id, "grant-B-unrelated")
        with self.assertRaises(Rejected):
            self.workflow.read_version("B", self.scope, self.ref.artifact_id, self.ref.version_id)
        with self.assertRaises(Denied):
            self.runtime.read("D", old_id)
        with self.assertRaises(Denied):
            self.flow.resume("B", self.scope, key="retry-B")
        brief = self.flow.brief("D", self.scope)
        self.assertEqual(set(brief), {"task", "task_version", "status", "owner", "required_artifacts", "evidence",
                                     "missing_facts", "remaining_work"})
        self.assertEqual((brief["task"], brief["task_version"], brief["status"]),
                         (self.task, self.version + 1, "READY"))
        self.assertEqual(brief["owner"], {"org": self.scope.org, "matter": self.scope.matter})
        self.assertEqual(brief["missing_facts"], (self.fixture["missing_fact"],))
        self.assertEqual(list(brief["remaining_work"]), self.fixture["remaining_work"])
        self.assertEqual(brief["evidence"], [{"refs": [self.fixture["evidence_ref"]], "as_of": self.fixture["as_of"]}])
        self.assertEqual(self.flow.read_artifact("D", self.scope, ArtifactRef(**brief["required_artifacts"][0])), self.bytes)
        new_id = self.flow.resume("D", self.scope, key="new-run")
        self.assertEqual(self.flow.resume("D", self.scope, key="new-run"), new_id)
        self.assertNotEqual(new_id, old_id)
        new_lease = self.runtime.claim("worker-new")
        self.assertNotEqual(new_lease.attempt_id, old_lease.attempt_id)
        self.assertEqual(new_lease.run_id, new_id)
        self.assertIsNone(self.runs.read(PARTITION)[new_id]["checkpoint"])
        self.runtime.commit_fixture_effect(new_lease)
        self.runtime.succeed(new_lease)
        self.assertEqual(self.runtime.read("D", new_id)["status"], "SUCCEEDED")
        self.assertEqual(self.flow.brief("D", self.scope), brief)  # run does not approve/own task
        base = self.cases.read(f"{self.scope.org}:{self.scope.matter}")
        artifact = base["artifacts"][self.ref.artifact_id]["versions"][self.ref.version_id]
        self.assertEqual((artifact["manifest"]["matter_id"], artifact["author"], artifact["state"]),
                         (self.scope.matter, self.roles["B"], "APPROVED"))
        self.assertEqual([x["action"] for x in self.flow.review_history("R")["decisions"]],
                         ["HANDOVER_APPROVED", "OUTGOING_REVOKED", "RUNS_RECHECKED", "INCOMING_ASSIGNED"])

    def test_wrong_scope_or_unapproved_ref_hidden_even_with_valid_session(self):
        self.transfer()
        for scope in (self.other_scope, self.cross_org):
            with self.assertRaises(Denied):
                self.flow.read_artifact("D", scope, self.ref)
            with self.assertRaises(Denied):
                self.flow.brief("D", scope)
            with self.assertRaises(Denied):
                self.flow.resume("D", scope, key="cross-scope")
        with self.assertRaises(Denied):
            self.flow.read_artifact("D", self.scope, replace(self.ref, manifest_hash="0" * 64))

    def test_missing_review_alternate_grant_and_wrong_manager_do_not_cut(self):
        with self.assertRaises(Denied):
            self.flow.apply("M", None)
        with self.assertRaises(Denied):
            self.flow.review_plan("B")
        approved = self.flow.review_plan("R")
        for actor, pin in (("M", "wrong-digest"), ("B", approved)):
            with self.assertRaises(Denied):
                self.flow.apply(actor, pin)
        extra = replace(self.old, id="alternate-B")
        self.acl.grant("M", extra)
        with self.assertRaises(Denied):
            self.flow.apply("M", approved)
        self.assertEqual(self.acl.prepare("B", self.scope, Op.OBJECT).grant_id, self.old.id)
        self.acl.revoke("M", self.scope, extra.id)
        self.flow.apply("M", approved)
        with self.assertRaises(Denied):
            self.flow.apply("M", approved)

    def test_grant_failure_stays_held_and_queued_run_is_cancelled(self):
        queued = self.runtime.admit("B", self.scope, self.task, key="queued")
        approved = self.flow.review_plan("R")
        with patch.object(self.acl, "grant", side_effect=Denied()):
            with self.assertRaises(Denied):
                self.flow.apply("M", approved)
        self.assertEqual(self.runs.read(PARTITION)[queued]["status"], "CANCELLED")
        for session in ("B", "D"):
            with self.assertRaises(Denied):
                self.acl.prepare(session, self.scope, Op.OBJECT)
            with self.assertRaises(Denied):
                self.flow.brief(session, self.scope)

    def test_rollback_cancels_D_without_restoring_B(self):
        self.transfer()
        new = self.flow.resume("D", self.scope, key="new")
        lease = self.runtime.claim("D-worker")
        self.flow.rollback_handover("M")
        self.assertEqual(self.runs.read(PARTITION)[new]["status"], "CANCELLED")
        with self.assertRaises(RunConflict):
            self.runtime.commit_fixture_effect(lease)
        for session in ("B", "D"):
            with self.assertRaises(Denied):
                self.acl.prepare(session, self.scope, Op.OBJECT)
        self.assertEqual(self.flow.review_history("R")["decisions"][-1]["action"], "HANDOVER_HELD")

    def test_memory_draft_exact_review_history_and_reapproved_rollback(self):
        v1, digest = self.flow.propose_hint("B", self.scope, self.ref, expires=40)
        with self.assertRaises(Denied):
            self.flow.hint("B", self.scope)
        with self.assertRaises(Denied):
            self.flow.approve_hint("B", v1, digest)
        with self.assertRaises(Denied):
            self.flow.approve_hint("R", v1, "wrong")
        self.flow.approve_hint("R", v1, digest)
        self.transfer()
        self.assertEqual(self.flow.hint("D", self.scope)["use"], "lookup-only-not-authority")
        with self.assertRaises(Denied):
            self.flow.hint("B", self.scope)
        with self.assertRaises(Denied):
            self.flow.review_history("D")
        v2 = self.publish("D", 60)
        self.flow.quarantine_hint("R")
        with self.assertRaises(Denied):
            self.flow.hint("D", self.scope)
        with self.assertRaises(Denied):
            self.flow.propose_hint("D", self.scope, self.ref, expires=41, restore_version=v1)
        with self.assertRaises(Denied):
            self.flow.propose_hint("D", self.scope, self.ref, expires=30, restore_version=v2)
        v3 = self.publish("D", 35, restore=v1)
        rows = self.flow.review_history("R")["memory_versions"]
        self.assertEqual([r["state"] for r in rows], ["SUPERSEDED", "QUARANTINED", "ACTIVE"])
        self.assertEqual([r["body"]["previous"] for r in rows], [None, v1, v2])
        self.assertEqual(rows[2]["body"]["restores"], v1)
        self.assertNotEqual(rows[0]["digest"], rows[2]["digest"])
        self.assertEqual(self.flow.hint("D", self.scope)["version"], v3)

    def test_expired_retention_quarantines_memory_at_exact_cutoff(self):
        self.publish("B", 15)
        self.transfer()
        self.now = 14
        self.assertEqual(self.flow.hint("D", self.scope)["version"], 1)
        self.now = 15
        with self.assertRaises(Denied):
            self.flow.hint("D", self.scope)
        history = self.flow.review_history("R")
        self.assertEqual(history["memory_versions"][0]["state"], "QUARANTINED")
        self.assertEqual(history["decisions"][-1]["reason"], "stale")
        self.assertEqual(self.flow.read_artifact("D", self.scope, self.ref), self.bytes)

    def test_trusted_reconcile_quarantines_at_coincident_expiry(self):
        cutoff = self.fixture["handover_expires"]
        version = self.publish("B", cutoff)
        self.transfer()
        self.now = cutoff - 1
        before = self.flow.review_history("R")
        self.flow._reconcile_memory_expiry()
        self.assertEqual(self.flow.review_history("R"), before)
        self.assertEqual(self.flow.hint("D", self.scope)["version"], version)

        self.now = cutoff
        for session in ("B", "D"):
            with self.assertRaises(Denied):
                self.flow.hint(session, self.scope)
        with self.assertRaises(Denied):
            self.flow.review_history("D")
        self.flow._reconcile_memory_expiry()
        self.assertIsNone(self.flow._current)
        after = self.flow.review_history("R")
        self.assertEqual(after["memory_versions"],
                         [{**before["memory_versions"][0], "state": "QUARANTINED"}])
        self.assertEqual(after["decisions"][len(before["decisions"]):], [dict(
            seq=len(before["decisions"]) + 1, action="MEMORY_QUARANTINED", at=cutoff,
            version=version, reason="retention-expired")])
        self.now += 1
        self.flow._reconcile_memory_expiry()
        self.assertEqual(self.flow.review_history("R"), after)

    def test_review_history_reconciles_coincident_expiry_without_tick(self):
        cutoff = self.fixture["handover_expires"]
        self.publish("B", cutoff)
        self.transfer()
        self.now = cutoff
        history = self.flow.review_history("R")
        self.assertEqual(history["memory_versions"][0]["state"], "QUARANTINED")
        self.assertEqual(history["decisions"][-1]["reason"], "retention-expired")

    def test_incoming_grant_and_run_are_fenced_at_handover_expiry(self):
        self.transfer()
        self.now = self.fixture["handover_expires"] - 1
        run = self.flow.resume("D", self.scope, key="expiry")
        lease = self.runtime.claim("D-worker")
        self.now += 1
        with self.assertRaises(Denied):
            self.acl.prepare("D", self.scope, Op.OBJECT)
        with self.assertRaises(Denied):
            self.flow.brief("D", self.scope)
        with self.assertRaises(Denied):
            self.runtime.commit_fixture_effect(lease)
        self.runtime.reconcile()
        self.assertEqual(self.runs.read(PARTITION)[run]["status"], "CANCELLED")

    def test_source_invalidation_blocks_memory_and_late_run_effect(self):
        self.publish("B", 60)
        self.transfer()
        hint = self.flow.hint("D", self.scope)
        run = self.flow.resume("D", self.scope, key="D-before-stale")
        lease = self.runtime.claim("D-worker")
        self.invalidate_source()
        for read in (lambda: self.flow.read_artifact("D", self.scope, ArtifactRef(**hint["candidate_source"])),
                     lambda: self.flow.hint("D", self.scope), lambda: self.flow.brief("D", self.scope),
                     lambda: self.runtime.commit_fixture_effect(lease)):
            with self.assertRaises(Denied):
                read()
        self.runtime.reconcile()
        snapshot = self.runs.read(PARTITION)[run]
        self.assertEqual((snapshot["status"], snapshot["effect"]), ("CANCELLED", None))
        self.assertEqual(self.flow.review_history("R")["memory_versions"][0]["state"], "QUARANTINED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
