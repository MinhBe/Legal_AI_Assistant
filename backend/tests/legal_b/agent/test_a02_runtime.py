"""Only synthetic A02/B01/B02 fixtures. Scratch lives in A02_OUTPUT_DIR."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import perf_counter, sleep
import unittest
from unittest.mock import patch

from app.legal_b.agent.a02_runtime import (
    Assignment, Conflict, PARTITION, RunSnapshot, Runtime, b02_task_reader,
)
from app.legal_b.auth.policy import (
    Authority, Denied, Grant, Matter, Membership, Op, Scope, Session,
)
from app.legal_b.case_api.workflow import FixtureStore, Rejected, Seats, Workflow


SCOPE = Scope("org_a", "matter_a")
OTHER = Scope("org_b", "matter_a")


class Fixture:
    def __init__(self, root, now=100, *, resume_subject="B"):
        self.now = now
        self.root = root
        self.clock = lambda: self.now
        write = frozenset({Op.READ, Op.WRITE})
        lawyer = Membership(frozenset({"assigned_lawyer"}))
        self.acl = Authority(
            sessions={ref: Session(subject, "b01-fixture", 1000)
                      for ref, subject in (("B", "B"), ("D", "D"), ("M", "M"), ("resume", resume_subject))},
            members={("org_a", "B"): lawyer, ("org_a", "D"): lawyer, ("org_b", "B"): lawyer,
                     ("org_a", "M"): Membership(frozenset({"org_admin"}),
                                                permits=frozenset({"matter.assignment.manage"}))},
            matters={s: Matter("OPEN", 1, 1, frozenset({"B", "D"}), 1000) for s in (SCOPE, OTHER)},
            grants=[Grant("grant_b", SCOPE, resume_subject, write, 1000),
                    Grant("grant_d", SCOPE, "D", write, 1000),
                    Grant("grant_other", OTHER, "B", write, 1000)],
            mandates={("M", SCOPE): write}, clock=self.clock,
        )
        self.case_store = FixtureStore(root / "case.json")
        self.workflow = Workflow(self.acl, self.case_store, subjects={"B": "B", "D": "D"},
                                 opened={s: Seats("B", "D") for s in (SCOPE, OTHER)},
                                 stage_lookup=lambda _: None, evidence={}, clock=self.clock)
        self.run_path = root / "runs.json"

    def task(self, index=1, scope=SCOPE):
        case = self.workflow.read_case("B", scope)
        result = self.workflow.command("B", scope, "create_task",
                                       {"depends_on": [], "template": "fixture-memo-v1"},
                                       key=f"create_{index}", etag=f'"v{case["version"]}"')
        task = result["entity_id"]
        for action in ("assign", "ready"):
            result = self.workflow.command("B", scope, action, {}, key=f"{action}_{index}",
                                           etag=f'"v{result["version"]}"', task_id=task)
        return task

    @staticmethod
    def assignment(task, *, scope=SCOPE):
        return Assignment(scope, task, "B", "B", "grant_b" if scope == SCOPE else "grant_other", 1, "p1", 900)

    def runtime(self, store, *assignments):
        return Runtime(store, self.acl, b02_task_reader(self.case_store), assignments, clock=self.clock)


def child(root, task, stage):
    f = Fixture(root)
    with RunSnapshot(f.run_path) as store:
        runtime = f.runtime(store, f.assignment(task))
        if stage != "queued":
            lease = runtime.claim("crash_worker")
            assert lease is not None
            if stage == "checkpoint":
                runtime.commit_fixture_effect(lease)
        (root / "ready.flag").touch()
        # Parent kills the process; no finally/cleanup on the expected path.
        Event().wait(15)
        raise RuntimeError("parent did not kill worker")


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=os.environ["A02_OUTPUT_DIR"], prefix="a02_fixture_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.f = Fixture(self.root)
        self.task = self.f.task()
        self.a = self.f.assignment(self.task)

    def runtime(self, *assignments):
        store = self.enterContext(RunSnapshot(self.f.run_path))
        return self.f.runtime(store, *(assignments or (self.a,))), store

    def admit(self, runtime, **options):
        return runtime.admit("B", SCOPE, self.task, key="idem", **options)

    @staticmethod
    def row(store, rid):
        return store.read(PARTITION)[rid]

    def test_idempotency_scope_and_duplicate_claim(self):
        task2 = self.f.task(2, scope=OTHER)
        r, s = self.runtime(self.a, self.f.assignment(task2, scope=OTHER))
        barrier = Barrier(2, timeout=3)

        def duplicate(_):
            barrier.wait()
            return self.admit(r)

        with ThreadPoolExecutor(2) as pool:
            ids = list(pool.map(duplicate, range(2)))
        self.assertEqual(ids[0], ids[1])
        with self.assertRaises(Conflict):
            self.admit(r, seconds=20)
        with self.assertRaises(Conflict):
            r.admit("B", SCOPE, self.task, key="other_key")
        with self.assertRaises(Denied):
            r.admit("D", SCOPE, self.task, key="idem")
        with self.assertRaises(Denied):
            r.admit("B", OTHER, self.task, key="idem")
        with self.assertRaises(Denied):
            r.read("D", ids[0])
        rid2 = r.admit("B", OTHER, task2, key="idem")
        self.assertNotEqual(ids[0], rid2)

        def compete(i):
            barrier.wait()
            return r.claim(f"worker_{i}")

        with ThreadPoolExecutor(2) as pool:
            leases = [x for x in pool.map(compete, range(2)) if x]
        self.assertEqual(len(leases), 1)
        self.assertEqual(sorted(x["status"] for x in s.read(PARTITION).values()), ["QUEUED", "RUNNING"])

    def test_success_is_not_task_approval(self):
        r, s = self.runtime()
        initial = self.f.workflow.read_task("B", SCOPE, self.task)
        rid = self.admit(r)
        self.assertEqual(r.read("B", rid)["status"], "QUEUED")
        lease = r.claim("worker")
        self.assertEqual(r.read("B", rid)["status"], "RUNNING")
        with self.assertRaises(Conflict):
            r.succeed(lease)
        cp = r.commit_fixture_effect(lease)
        self.assertEqual(cp, r.commit_fixture_effect(lease))
        r.succeed(lease)
        r.cancel("B", rid)  # terminal immutable
        self.assertEqual(r.read("B", rid)["result"], cp)
        self.assertEqual(self.row(s, rid)["status"], "SUCCEEDED")
        self.assertEqual(self.f.workflow.read_task("B", SCOPE, self.task), initial)

    def test_success_cancel_race(self):
        r, s = self.runtime()
        rid = self.admit(r)
        lease = r.claim("worker")
        r.commit_fixture_effect(lease)
        barrier = Barrier(2, timeout=3)

        def finish():
            barrier.wait()
            try:
                r.succeed(lease)
            except Conflict:
                return "CANCELLED"
            return "SUCCEEDED"

        def cancel():
            barrier.wait()
            r.cancel("B", rid)

        with ThreadPoolExecutor(2) as pool:
            one, two = pool.submit(finish), pool.submit(cancel)
            expected = one.result()
            two.result()
        row = self.row(s, rid)
        self.assertEqual(row["status"], expected)
        self.assertEqual([x["status"] for x in row["history"]], ["QUEUED", "RUNNING", expected])
        self.assertEqual(row["result"] is not None, expected == "SUCCEEDED")
        with self.assertRaises(Conflict):
            r.commit_fixture_effect(lease)

    def test_retry_cap_and_fencing(self):
        r, s = self.runtime()
        with self.assertRaises(Conflict):
            self.admit(r, attempts=4)
        with self.assertRaises(TypeError):
            self.admit(r, parent="unsupported")
        rid = self.admit(r)
        prior = None
        for attempt in range(3):
            lease = r.claim("same_worker")
            self.assertIsNotNone(lease)
            if prior:
                with self.assertRaises(Conflict):
                    r.commit_fixture_effect(prior)
            r.fail(lease, retryable=True)
            self.assertIsNone(r.claim("same_worker"))
            self.f.now += 6
            prior = lease
        r.reconcile()
        self.assertIsNone(r.claim("same_worker"))
        row = self.row(s, rid)
        self.assertEqual(row["status"], "FAILED")
        self.assertEqual([a["status"] for a in row["attempts"]], ["FAILED"] * 3)
        self.assertEqual(len({a["id"] for a in row["attempts"]}), 3)

    def test_timeout_including_capped_heartbeat(self):
        r, s = self.runtime()
        rid = self.admit(r, seconds=6)
        lease = r.claim("worker")
        self.f.now = 104
        r.heartbeat(lease)
        self.assertEqual(self.row(s, rid)["attempts"][0]["expires"], 106)
        self.f.now = 106
        with self.assertRaises(Conflict):
            r.commit_fixture_effect(lease)
        r.reconcile()
        row = self.row(s, rid)
        self.assertEqual((row["status"], row["attempts"][0]["status"], row["effect"]),
                         ("FAILED", "TIMED_OUT", None))

    def test_b02_revision_change_cancels_before_effect(self):
        r, s = self.runtime()
        rid = self.admit(r)
        lease = r.claim("worker")
        task = self.f.workflow.read_task("B", SCOPE, self.task)
        self.f.workflow.command("B", SCOPE, "start", {}, key="start", etag=f'"v{task["version"]}"',
                                task_id=self.task)
        with self.assertRaises(Denied):
            r.commit_fixture_effect(lease)
        r.reconcile()
        self.assertEqual(self.row(s, rid)["status"], "CANCELLED")
        self.assertEqual(self.f.workflow.read_task("B", SCOPE, self.task)["state"], "IN_PROGRESS")

    def test_authority_revoke_and_assignment_epoch_after_restart(self):
        task2 = self.f.task(2)
        a2 = self.f.assignment(task2)
        with RunSnapshot(self.f.run_path) as store:
            r = self.f.runtime(store, self.a, a2)
            rid = self.admit(r)
            rid2 = r.admit("B", SCOPE, task2, key="second")
            lease = r.claim("before_restart")
            self.assertEqual(lease.run_id, rid)
        restarted = Fixture(self.root, now=108)
        # Both control-plane facts are current when reconstructing a worker.
        with RunSnapshot(restarted.run_path) as store:
            r = restarted.runtime(store, self.a, a2)
            r.replace_assignment(replace(a2, epoch=2))
            with self.assertRaises(Denied):
                r.read("B", rid2)  # current B01 ACL alone cannot resume old assignment
            restarted.acl.revoke("M", SCOPE, "grant_b")
            with self.assertRaises(Denied):
                r.commit_fixture_effect(lease)
            self.assertIsNone(r.claim("after_restart"))
            for old in (rid, rid2):
                row = self.row(store, old)
                self.assertEqual((row["status"], row["history"][-1]["reason"], row["effect"]),
                                 ("CANCELLED", "authorization_lost", None))
            with self.assertRaises(Denied):
                self.admit(r)

    def test_assignment_epoch_without_acl_revoke(self):
        with RunSnapshot(self.f.run_path) as store:
            r = self.f.runtime(store, self.a)
            rid = self.admit(r)
        restarted = Fixture(self.root, now=108)
        with RunSnapshot(restarted.run_path) as store:
            r = restarted.runtime(store, replace(self.a, epoch=2))
            self.assertIsNone(r.claim("new_worker"))
            self.assertEqual(self.row(store, rid)["status"], "CANCELLED")
            with self.assertRaises(Denied):
                self.admit(r)

    def test_restart_binds_session_principal_to_pinned_assignee(self):
        with RunSnapshot(self.f.run_path) as store:
            r = self.f.runtime(store, self.a)
            rid = self.admit(r)
            lease = r.claim("before_restart")

        assignment = replace(self.a, session="resume")
        restarted = Fixture(self.root, now=101)
        with RunSnapshot(restarted.run_path) as store:
            r = restarted.runtime(store, assignment)
            self.assertEqual(r.read("resume", rid)["status"], "RUNNING")  # new session, same principal

        # Simulate a misbound restart seed. The live same-Matter grant resolves
        # to the very same opaque ref as the pin, but its principal is now D.
        restarted = Fixture(self.root, now=101, resume_subject="D")
        self.assertEqual(restarted.acl.prepare("resume", SCOPE, Op.WRITE).grant_id, assignment.grant)
        with RunSnapshot(restarted.run_path) as store:
            r = restarted.runtime(store, assignment)
            with self.assertRaises(Denied):
                r.commit_fixture_effect(lease)
            self.assertIsNone(r.claim("after_restart"))
            row = self.row(store, rid)
            self.assertEqual((row["status"], row["history"][-1]["reason"]),
                             ("CANCELLED", "authorization_lost"))
            self.assertEqual((row["effect"], row["checkpoint"], row["result"]), (None, None, None))

    def killed(self, stage):
        with RunSnapshot(self.f.run_path) as store:
            rid = self.admit(self.f.runtime(store, self.a))
        proc = subprocess.Popen([sys.executable, "-B", __file__, "worker", str(self.root), self.task, stage])
        try:
            deadline = perf_counter() + 8
            while not (self.root / "ready.flag").exists():
                if proc.poll() is not None or perf_counter() >= deadline:
                    self.fail(f"worker did not reach kill point: {proc.poll()}")
                sleep(0.02)
            with self.assertRaises(OSError):
                RunSnapshot(self.f.run_path)  # OS lease excludes a second writer process
        finally:
            proc.kill()
            proc.wait(timeout=5)
        self.assertNotEqual(proc.returncode, 0)

        f = Fixture(self.root, now=100)
        with RunSnapshot(f.run_path) as store:
            r = f.runtime(store, self.a)
            self.assertEqual(self.admit(r), rid)  # never creates a second work item
            old = self.row(store, rid)
            if stage != "queued":
                self.assertIsNone(r.claim("restart"))  # wait out lease
                f.now = 105
                self.assertIsNone(r.claim("restart"))  # reconcile then back off
                row = self.row(store, rid)
                self.assertEqual((row["status"], row["attempts"][0]["status"]), ("QUEUED", "LOST"))
                f.now = 108
            lease = r.claim("restart")
            self.assertIsNotNone(lease)
            cp = r.commit_fixture_effect(lease)
            r.succeed(lease)
            new = self.row(store, rid)
            self.assertEqual((new["status"], new["result"]), ("SUCCEEDED", cp))
            self.assertEqual(len(store.read(PARTITION)), 1)
            if stage == "checkpoint":
                self.assertEqual(new["effect"], old["effect"])
                self.assertEqual(new["effect"]["origin_attempt"], old["attempts"][0]["id"])
            else:
                self.assertIsNone(old["effect"])
                self.assertEqual(new["effect"]["origin_attempt"], lease.attempt_id)
            self.assertEqual(len(new["attempts"]), 1 if stage == "queued" else 2)

    def test_kill_before_claim(self):
        self.killed("queued")

    def test_kill_after_claim_before_effect(self):
        self.killed("claimed")

    def test_kill_after_effect_before_success(self):
        self.killed("checkpoint")

    def test_failed_publish_keeps_previous_snapshot(self):
        with RunSnapshot(self.f.run_path) as store:
            r = self.f.runtime(store, self.a)
            rid = self.admit(r)
            lease = r.claim("worker")
            with patch("app.legal_b.case_api.workflow.os.replace", side_effect=OSError("fixture")):
                with self.assertRaises(Rejected) as rejected:
                    r.commit_fixture_effect(lease)
            self.assertEqual(rejected.exception.status, 503)
            self.assertIsNone(self.row(store, rid)["effect"])
        with RunSnapshot(self.f.run_path) as store:
            self.assertTrue(self.f.run_path.with_suffix(".pending").exists())
            self.assertIsNone(self.row(store, rid)["checkpoint"])
            r = self.f.runtime(store, self.a)
            self.f.now = 105
            r.reconcile()
            self.f.now = 108
            recovered = r.claim("recovered")
            r.commit_fixture_effect(recovered)
            r.succeed(recovered)
            self.assertEqual(self.row(store, rid)["effect"]["origin_attempt"], recovered.attempt_id)

    def test_profile_small_sequential_load(self):
        tasks = [self.task] + [self.f.task(i) for i in range(2, 13)]
        r, store = self.runtime(*(self.f.assignment(task) for task in tasks))
        timings = []
        for task in tasks:
            start = perf_counter()
            rid = r.admit("B", SCOPE, task, key="profile")
            lease = r.claim("profile_worker")
            r.commit_fixture_effect(lease)
            r.succeed(lease)
            timings.append(1000 * (perf_counter() - start))
            self.assertEqual(r.read("B", rid)["status"], "SUCCEEDED")
        self.assertEqual(len(store.read(PARTITION)), 12)
        print(f"profile n=12 admit+claim+effect+success median_ms={median(timings):.2f} "
              f"max_ms={max(timings):.2f} final_snapshot_bytes={self.f.run_path.stat().st_size}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        child(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
    else:
        unittest.main(verbosity=2)
