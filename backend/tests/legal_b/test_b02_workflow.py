"""Offline B02 contract tests. Point B02_OUTPUT_DIR at results/B02; uses only synthetic data."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.legal_b.auth.policy import Authority, Grant, Matter, Membership, Op, Scope, Session
from app.legal_b.case_api.workflow import FixtureStore, Rejected, ReviewPermission, Seats, Staged, Workflow

A = Scope("org-a", "matter-1")
B = Scope("org-b", "matter-1")
HIDDEN = Scope("org-a", "matter-2")
NOW = 10
EVIDENCE = {A: {"fixture-evidence": "2000-01-01"}, B: {"other-evidence": "2000-01-01"}}
CASE = {"case_id": A.matter, "state": "OPEN", "version": 1}


def fixture(path, stages=None, grant_author=True, *, review_permissions=tuple(ReviewPermission),
            review_expiry=100, clock=lambda: NOW):
    profiles = {"author": {"assigned_lawyer"}, "reviewer": {"assigned_lawyer", "designated_lawyer_reviewer"},
                "peer": {"assigned_lawyer"}, "admin": {"org_admin"}, "agent": {"worker"},
                "customer": {"customer_recipient"}, "engineer": {"engineering_operator"},
                "other": {"assigned_lawyer"}}
    subjects = {p: f"subject-{p}" for p in profiles}
    realm = {p: Session(subjects[p], "b01-fixture", 100) for p in profiles}
    members = {("org-b" if p == "other" else "org-a", subjects[p]): Membership(
        frozenset(roles), permits=frozenset({"matter.assignment.manage"}) if p == "admin" else frozenset())
        for p, roles in profiles.items()}
    cleared = Matter("OPEN", 1, 1, frozenset(subjects.values()), 100)
    read_write = frozenset({Op.READ, Op.WRITE, Op.OBJECT})
    author_grant = Grant("grant-author", A, subjects["author"], read_write, 100)
    grants = [Grant("grant-reviewer", A, subjects["reviewer"], frozenset({Op.OBJECT}), 100),
              Grant("grant-peer", A, subjects["peer"], read_write, 100),
              Grant("grant-other", B, subjects["other"], read_write, 100)]
    if grant_author:
        grants.append(author_grant)
    acl = Authority(sessions=realm, members=members, matters={A: cleared, B: cleared, HIDDEN: cleared},
                    grants=grants, mandates={(subjects["admin"], A): read_write}, clock=clock)
    review_permits = {(A, subjects["reviewer"], permission): review_expiry
                      for permission in review_permissions}
    opened = {A: Seats(subjects["author"], subjects["reviewer"]),
              B: Seats(subjects["other"], subjects["reviewer"]),
              HIDDEN: Seats(subjects["author"], subjects["reviewer"])}
    lookup = ({} if stages is None else stages).get
    return (Workflow(acl, FixtureStore(path), subjects=subjects, opened=opened, stage_lookup=lookup,
                     evidence=EVIDENCE, clock=clock, review_permits=review_permits), acl, author_grant)


class ContractTests(unittest.TestCase):
    def setUp(self):
        with_output = Path(os.environ["B02_OUTPUT_DIR"]).resolve(strict=True)
        temp = TemporaryDirectory(dir=with_output)
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic.json"
        self.stages = {}
        self.reset()
        self.seq = 0

    def reset(self, *, grant_author=True, **review_config):
        self.wf, self.acl, self.grant = fixture(self.path, self.stages, grant_author, **review_config)

    def status(self, status, fn, *args, **kwargs):
        with self.assertRaises(Rejected) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.status, status)

    def cmd(self, action, task=None, body=None, *, session="author", scope=A, key=None, etag="current"):
        self.seq += 1
        if etag == "current":
            # Explicitly use caller's previously observed version; do not auto-refresh stale commands.
            etag = f'"v{task["version"] if task else 1}"'
        return self.wf.command(session, scope, action, {} if body is None else body,
                               key=key or f"key-{self.seq}", etag=etag,
                               task_id=task["entity_id"] if task else None)

    def make_task(self, deps=()):
        return self.cmd("create_task", body={"depends_on": list(deps), "template": "fixture-memo-v1"})

    def start(self, task=None):
        task = self.cmd("assign", task or self.make_task())
        return self.cmd("start", self.cmd("ready", task))

    def stage(self, tag, task=None, *, scope=A, owner="subject-author", expires=100, content_hash=None):
        content = f"SYNTHETIC:{tag}".encode()
        previous = task and task["candidate"]
        self.stages[tag] = Staged(scope, owner, task and task["entity_id"], previous and previous["version_id"],
                                  expires, content, content_hash or sha256(content).hexdigest())
        return {"kind": "memo" if task else "input", "staged_ref": tag,
                "evidence_refs": ["fixture-evidence"]}

    def review(self, task):
        task = self.cmd("verify", task, {"candidate": task["candidate"]}, session="reviewer")
        return self.cmd("submit", task, {"candidate": task["candidate"]})

    def decision(self, task, mode="APPROVE", **kwargs):
        return self.cmd("decide", task, {"candidate": task["candidate"], "decision": mode,
                        "reason": "fixture-criteria-met" if mode == "APPROVE" else "needs-revision"},
                        **{"session": "reviewer", **kwargs})

    def version(self, ref, session="reviewer"):
        return self.wf.read_version(session, A, ref["artifact_id"], ref["version_id"])

    def test_open_assign_review_and_approve_survive_child_process_restart(self):
        self.reset(grant_author=False)
        self.status(404, self.wf.read_case, "author", A)
        self.acl.grant("admin", self.grant)
        self.assertEqual(self.wf.read_case("author", A), CASE)
        task = self.start()
        body = self.stage("agent-fixture-output", task)
        self.status(404, self.cmd, "draft", task, body, session="agent")
        task = self.cmd("draft", task, body)
        self.assertEqual(task["state"], "IN_PROGRESS")
        self.assertEqual(self.version(task["candidate"])["state"], "DRAFT")
        self.assertEqual(self.wf.read_case("author", A)["state"], "OPEN")
        task = self.review(task)
        self.assertEqual(task["state"], "REVIEW")
        result = self.decision(task, key="review-submit")
        self.assertEqual(result["state"], "DONE")
        done = self.wf.read_task("author", A, result["entity_id"])
        self.assertEqual(done["decisions"][0]["candidate"], task["candidate"])
        # Drop the active workflow/store before child opens the same fixture file.
        self.wf = None
        child = subprocess.run([sys.executable, "-B", __file__, "--restored", str(self.path),
                                result["entity_id"], str(task["version"])],
                               capture_output=True, text=True, timeout=15)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout.strip(), "RESTORED OPEN DONE APPROVED decisions=1 replay=DONE")

    def test_approve_requires_distinct_current_reviewer_and_exact_version(self):
        task = self.start()
        task = self.cmd("draft", task, self.stage("memo", task))
        self.status(409, self.decision, task)
        task = self.review(task)
        for actor in ("author", "peer", "admin", "customer", "engineer", "agent", "other"):
            with self.subTest(actor=actor):
                self.status(404, self.decision, task, session=actor)
        self.status(412, self.decision, task, etag='"v1"')
        self.status(412, self.decision, {**task, "candidate": {**task["candidate"], "manifest_hash": "0" * 64}})
        self.status(404, self.decision, {**task, "candidate": {**task["candidate"], "version_id": "other"}})
        self.assertEqual(self.version(task["candidate"])["state"], "VERIFIED")
        self.assertEqual(self.wf.read_task("author", A, task["entity_id"])["state"], "REVIEW")
        self.acl.end_session("reviewer")
        self.status(401, self.decision, task)

    def test_designated_reviewer_needs_each_permission_even_with_artifact_read(self):
        verify, approve, reject = ReviewPermission
        task = self.start()
        task = self.cmd("draft", task, self.stage("review-permissions", task))
        ref = task["candidate"]
        self.reset(review_permissions=(approve, reject))
        self.assertEqual(self.version(ref)["state"], "DRAFT")
        self.status(404, self.cmd, "verify", task, {"candidate": ref}, session="reviewer")
        self.assertEqual(self.version(ref)["state"], "DRAFT")

        self.reset(review_permissions=(verify, reject))
        task = self.review(task)
        before = self.path.read_bytes()
        self.assertEqual(self.version(ref)["state"], "VERIFIED")
        self.status(404, self.decision, task)
        self.assertEqual(self.path.read_bytes(), before)

        self.reset(review_permissions=(approve,))
        self.status(404, self.decision, task, "REJECT")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.decision(task)["state"], "DONE")

    def test_expired_review_permissions_deny_exact_replay_before_store_access(self):
        for operation, expected in (("verify", "VERIFIED"), ("APPROVE", "APPROVED"), ("REJECT", "REJECTED")):
            with self.subTest(operation=operation):
                now = NOW
                self.reset(review_expiry=NOW + 1, clock=lambda: now)
                task = self.start()
                task = self.cmd("draft", task, self.stage(f"expiry-{operation}", task))
                ref = task["candidate"]
                if operation == "verify":
                    fn, args = self.cmd, ("verify", task, {"candidate": ref})
                else:
                    fn, args = self.decision, (self.review(task), operation)
                key = f"replay-{operation}"
                result = fn(*args, session="reviewer", key=key)
                self.assertEqual(fn(*args, session="reviewer", key=key), result)
                before = self.path.read_bytes()
                now = NOW + 1  # Exact expiry; artifact-read grant and session remain current.
                self.assertEqual(self.version(ref)["state"], expected)
                with patch.object(FixtureStore, "transact", side_effect=AssertionError("store touched")):
                    self.status(404, fn, *args, session="reviewer", key=key)
                self.assertEqual(self.path.read_bytes(), before)

    def test_scoped_list_reads_and_no_authority_from_workspaces(self):
        task = self.start()
        draft = self.cmd("draft", task, self.stage("owned", task))
        ref = draft["candidate"]
        self.assertEqual(self.wf.list_cases("author", "org-a"), [CASE])
        self.assertEqual(self.wf.list_cases("author", "org-b"), [])
        self.assertEqual(len(self.wf.list_tasks("author", A)), 1)
        for actor in ("admin", "engineer", "customer", "agent", "other"):
            self.assertEqual(self.wf.list_cases(actor, "org-a"), [])
            self.status(404, self.wf.read_task, actor, A, task["entity_id"])
            self.status(404, self.version, ref, actor)
        self.status(404, self.wf.read_case, "author", HIDDEN)
        self.status(404, self.wf.read_case, "reviewer", A)
        self.assertEqual(self.version(ref)["state"], "DRAFT")
        self.status(404, self.wf.read_version, "other", B, ref["artifact_id"], ref["version_id"])
        self.status(401, self.wf.read_case, "unverified", A)

    def test_concurrent_exact_double_submit_persists_one_task_and_one_artifact(self):
        body = {"depends_on": [], "template": "fixture-memo-v1"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            submitted = [pool.submit(self.wf.command, "author", A, "create_task", body,
                                     key="same-task", etag='"v1"') for _ in range(2)]
            left, right = (f.result() for f in submitted)
        self.assertEqual(left, right)
        self.assertEqual(len(self.wf.list_tasks("author", A)), 1)
        self.status(409, self.cmd, "create_task", body={**body, "template": "fixture-research-v1"}, key="same-task")
        task = self.start(left)
        draft = self.stage("only-once", task)
        with ThreadPoolExecutor(max_workers=2) as pool:
            submitted = [pool.submit(self.wf.command, "author", A, "draft", draft,
                                     key="same-artifact", etag=f'"v{task["version"]}"',
                                     task_id=task["entity_id"]) for _ in range(2)]
            left, right = (f.result() for f in submitted)
        self.assertEqual(left, right)
        snapshot = FixtureStore(self.path).read("org-a:matter-1")
        self.assertEqual(len(snapshot["artifacts"]), 1)
        self.assertEqual(len(next(iter(snapshot["artifacts"].values()))["versions"]), 1)
        self.assertEqual([r["action"] for r in snapshot["journal"]].count("draft"), 1)
        self.acl.revoke("admin", A, self.grant.id)
        self.status(404, self.cmd, "draft", task, draft, key="same-artifact")

    def test_dependency_blocks_readiness_until_done(self):
        predecessor = self.make_task()
        self.status(404, self.make_task, ("other-matter-task",))
        dependent = self.cmd("assign", self.make_task((predecessor["entity_id"],)))
        self.status(409, self.cmd, "ready", dependent)
        predecessor = self.start(predecessor)
        predecessor = self.cmd("draft", predecessor, self.stage("predecessor", predecessor))
        self.decision(self.review(predecessor))
        self.assertEqual(self.cmd("ready", dependent)["state"], "READY")

    def test_block_review_then_rework_and_immutable_lineage(self):
        task = self.start()
        task = self.cmd("draft", task, self.stage("first", task))
        review = self.review(task)
        first = review["candidate"]
        manifest = self.version(first)["manifest"]
        blocked = self.cmd("block", review, {"reason": "missing-facts"})
        self.status(409, self.decision, blocked)
        self.status(412, self.decision, review)
        task = self.cmd("start", self.cmd("ready", blocked))
        self.status(409, self.cmd, "submit", task, {"candidate": first})
        task = self.cmd("draft", task, self.stage("second", task))
        self.assertEqual(self.version(first)["manifest"], manifest)
        self.assertEqual(self.version(first)["state"], "SUPERSEDED")
        second = task["candidate"]
        self.assertEqual(self.version(second)["manifest"]["previous_version_ref"], first["version_id"])
        task = self.decision(self.review(task), "REJECT")
        self.assertEqual(task["state"], "REWORK")
        self.assertEqual(self.version(second)["state"], "REJECTED")
        task = self.cmd("start", self.cmd("ready", task))
        task = self.cmd("draft", task, self.stage("third", task))
        self.assertEqual(self.version(second)["state"], "REJECTED")
        review = self.review(task)
        self.status(412, self.decision, {**review, "candidate": second})
        self.assertEqual(self.decision(review)["state"], "DONE")

    def test_staging_one_use_hash_scope_evidence_and_etag(self):
        upload = self.stage("staged-input")
        for etag, status in [(None, 428), ("*", 422), ('W/"v1"', 422), ('"v1", "v2"', 422), ('"v2"', 412)]:
            self.status(status, self.cmd, "upload", body=upload, etag=etag)
        self.status(422, self.cmd, "upload", body={**upload, "state": "APPROVED"})
        self.status(404, self.cmd, "upload", body={**upload, "evidence_refs": ["other-evidence"]})
        self.status(404, self.cmd, "upload", body=self.stage("foreign", scope=B))
        self.status(404, self.cmd, "upload", body=self.stage("expired", expires=NOW))
        self.status(422, self.cmd, "upload", body=self.stage("bad-hash", content_hash="0" * 64))
        result = self.cmd("upload", body=upload, key="upload")
        upload["evidence_refs"].clear()
        self.assertEqual(self.version(result["candidate"])["manifest"]["evidence_refs"], ["fixture-evidence"])
        upload["evidence_refs"].append("fixture-evidence")
        self.assertEqual(self.wf.read_case("author", A)["version"], 2)
        self.status(409, self.cmd, "upload", body=upload, etag='"v2"')
        self.assertEqual(self.cmd("upload", body=upload, key="upload"), result)

    def test_no_verification_without_fixture_evidence(self):
        task = self.start()
        draft = {**self.stage("missing-evidence", task), "evidence_refs": []}
        task = self.cmd("draft", task, draft)
        self.status(409, self.cmd, "verify", task, {"candidate": task["candidate"]}, session="reviewer")
        self.status(409, self.cmd, "submit", task, {"candidate": task["candidate"]})

    def test_failed_snapshot_commit_publishes_neither_update_nor_dedup(self):
        upload = self.stage("retry-after-fail")
        with patch("app.legal_b.case_api.workflow.os.replace", side_effect=OSError):
            self.status(503, self.cmd, "upload", body=upload, key="retry")
        self.assertEqual(self.wf.read_case("author", A), CASE)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.cmd("upload", body=upload, key="retry")["version"], 2)


def restored(path, tid, review_revision):
    wf, _, _ = fixture(path)
    done = wf.read_task("author", A, tid)
    ref = done["candidate"]
    result = wf.command("reviewer", A, "decide", {"candidate": ref, "decision": "APPROVE",
                        "reason": "fixture-criteria-met"}, key="review-submit",
                        etag=f'"v{review_revision}"', task_id=tid)
    print("RESTORED", wf.read_case("author", A)["state"], done["state"],
          wf.read_version("reviewer", A, ref["artifact_id"], ref["version_id"])["state"],
          f'decisions={len(wf.read_task("author", A, tid)["decisions"])}', f'replay={result["state"]}')


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--restored":
        restored(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
    else:
        unittest.main(verbosity=2)
