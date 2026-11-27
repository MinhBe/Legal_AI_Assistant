"""One-run, one-process sandbox gateway. Not a legacy router or runtime binding.

Only the fixed, synchronous, non-I/O fixture adapters below may run under B01's
lock. Host code must mint all bindings and share one Gateway across run attempts;
never deserialize Binding, Policy, Document or B01 Ticket from caller JSON.
"""
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from json import dumps
from re import fullmatch
from threading import Lock
from time import monotonic
from types import MappingProxyType

from app.legal_b.auth.policy import Authority, Denied, Op, Scope, Ticket


@dataclass(frozen=True)
class Entry:
    operation: str
    chain: tuple[str, ...]
    output_key: str


_ENTRIES = MappingProxyType({
    ("draft_fixture", 1): Entry("task.model.invoke", ("fixture_a", "fixture_b"), "draft"),
    ("measure_fixture", 1): Entry("task.tool.invoke", ("fixture_measure",), "characters"),
})
_CLASSES = frozenset({"A", "B", "C"})
_MAX_CHARS = 4096


@dataclass(frozen=True)
class Binding:
    ticket: Ticket  # original parent Matter grant, B01 Op.SEARCH requires OPEN
    task_id: str
    run_id: str
    attempt_id: str
    lease_ref: str
    lease_until: float
    policy_ref: str
    permits: frozenset[str]  # separate server-seeded task delegation
    environment: str = "offline_fixture"
    purpose: str = "synthetic_review"


@dataclass(frozen=True)
class Document:
    scope: Scope
    data_class: str
    lineage_verified: bool
    text: str = field(repr=False)


@dataclass(frozen=True)
class Policy:
    ref: str
    expires: float
    enabled: frozenset[tuple[str, int]]
    # Exact (entry, version, destination, class) cells; no wildcard.
    destinations: frozenset[tuple[str, int, str, str]]
    max_calls: int
    max_input_bytes: int
    max_output_bytes: int
    timeout_s: float
    deadline: float


class Fault(Enum):
    UNAVAILABLE = "UNAVAILABLE"  # fixture declares NOT_SENT; only fallback trigger
    UNKNOWN = "UNKNOWN"          # ambiguous outcome: never retry or fall back
    INVALID_OUTPUT = "INVALID_OUTPUT"
    OVERSIZE = "OVERSIZE"
    ERROR = "ERROR"


@dataclass(frozen=True)
class Outcome:
    invocation_id: int
    status: str
    reason_code: str | None = None
    result_ref: int | None = None


class _Stop(Exception):
    def __init__(self, code):
        self.code = code


def _shape(obj, fields):
    return (type(obj) is dict and len(obj) == len(fields)
            and all(type(k) is str and len(k) <= 32 for k in obj)
            and obj.keys() == fields)


def _ref(value):
    return type(value) is str and len(value) <= 64 and fullmatch(r"[A-Za-z0-9_-]+", value)


def _bounded_text(text, cap):
    if type(text) is not str or len(text) > cap:
        return False
    try:
        return len(text.encode("utf-8")) <= cap
    except UnicodeError:
        return False


class Gateway:
    """No provider callbacks, inline URLs, SDKs, retries, streaming or external sinks."""

    def __init__(self, authority: Authority, binding: Binding, documents, policy=None, *,
                 faults=None, clock=monotonic):
        self._authority = authority
        self._binding = binding
        self._docs = dict(documents)
        self._policy = policy
        self._faults = dict(faults or {})  # server fixture only, fixed per destination
        self._clock = clock
        self._gate = Lock()
        self._invocations = 0
        self._ledger = []  # one charged reservation per attempt; no early refund
        self._open = set()  # NOT_SENT latch; no automatic half-open probe
        self._uncertain = False  # no new sends after ambiguous outcome in this run
        self._results = {}
        self._audit = deque(maxlen=32)

    def snapshot(self):
        """Trusted fixture diagnostics only. Never pass to app telemetry or clients."""
        with self._gate:
            return tuple(self._ledger), tuple(self._audit)

    def _fence(self, effect):
        ticket = self._binding.ticket
        return self._authority.continue_job(ticket.session_ref, ticket.scope, Op.SEARCH,
                                            effect, ticket=ticket)

    def _check(self, key, entry, destination=None):
        p, b, now = self._policy, self._binding, self._clock()
        if (type(p) is not Policy or not p.ref or b.policy_ref != p.ref
                or not now < p.expires or key not in p.enabled
                or not (type(p.max_calls) is int and 1 <= p.max_calls <= 8)
                or not (type(p.max_input_bytes) is int and 1 <= p.max_input_bytes <= _MAX_CHARS)
                or not (type(p.max_output_bytes) is int and 1 <= p.max_output_bytes <= _MAX_CHARS)
                or not 0 < p.timeout_s <= 1):
            raise _Stop("POLICY_DENIED")
        if (b.environment != "offline_fixture" or b.purpose != "synthetic_review"
                or not all(map(_ref, (b.task_id, b.run_id, b.attempt_id, b.lease_ref)))
                or not now < b.lease_until or entry.operation not in b.permits
                or "task.input.read" not in b.permits):
            raise _Stop("SCOPE_DENIED")
        if not now < p.deadline:
            raise _Stop("TIMED_OUT")
        if destination is not None:
            target, data_class = destination
            if target not in entry.chain or (*key, target, data_class) not in p.destinations:
                raise _Stop("DESTINATION_DENIED")
        return now

    def _document(self, ref):
        doc = self._docs.get(ref)
        if type(doc) is not Document or doc.scope != self._binding.ticket.scope:
            raise _Stop("SCOPE_DENIED")
        if doc.lineage_verified is not True or doc.data_class not in _CLASSES:
            raise _Stop("CLASS_DENIED")
        if not _bounded_text(doc.text, self._policy.max_input_bytes):
            raise _Stop("INPUT_LIMIT")
        return doc

    def _dispatch(self, key, entry, target, doc):
        # B01 fence held across final policy check, reservation and fixed fast stub.
        now = self._check(key, entry, (target, doc.data_class))
        if len(self._ledger) >= self._policy.max_calls:
            raise _Stop("BUDGET_DENIED")
        stop_at = min(now + self._policy.timeout_s, self._policy.deadline)
        dispatch_id = len(self._ledger) + 1
        self._ledger.append((dispatch_id, target))
        fault = self._faults.get(target)
        if fault is Fault.ERROR:
            raise RuntimeError("simulated provider failure")
        if fault is Fault.INVALID_OUTPUT:
            output = {"another_key": 0}
        elif fault is Fault.OVERSIZE:
            output = {entry.output_key: "x" * (_MAX_CHARS + 1)}
        elif target == "fixture_measure":
            output = {"characters": len(doc.text)}
        else:
            # The document is data: no commands/callbacks can be derived from it.
            output = {"draft": "fixture draft"}
        return stop_at, fault, output

    def _validate(self, entry, output):
        if not _shape(output, {entry.output_key}):
            raise _Stop("OUTPUT_SCHEMA")
        value = output[entry.output_key]
        if entry.output_key == "characters":
            if type(value) is not int or not 0 <= value <= _MAX_CHARS:
                raise _Stop("OUTPUT_SCHEMA")
        elif not _bounded_text(value, self._policy.max_output_bytes):
            raise _Stop("OUTPUT_LIMIT")
        wire = dumps(output, ensure_ascii=False, separators=(",", ":"))
        if not _bounded_text(wire, self._policy.max_output_bytes):
            raise _Stop("OUTPUT_LIMIT")

    def _run(self, proposal, invocation):
        if not _shape(proposal, {"entry_id", "entry_version", "args"}):
            raise _Stop("INPUT_SCHEMA")
        entry_id, version, args = proposal["entry_id"], proposal["entry_version"], proposal["args"]
        if (not _ref(entry_id) or type(version) is not int or version != 1
                or not _shape(args, {"input_ref"}) or not _ref(args["input_ref"])):
            raise _Stop("INPUT_SCHEMA")
        key = (entry_id, version)
        entry = _ENTRIES.get(key)
        if entry is None:
            raise _Stop("ENTRY_DENIED")

        def resolve():
            self._check(key, entry)
            return self._document(args["input_ref"])

        doc = self._fence(resolve)
        if self._uncertain:
            raise _Stop("PROVIDER_UNKNOWN")
        unavailable = False
        for target in entry.chain:
            if (*key, target, doc.data_class) not in self._policy.destinations:
                if not unavailable:
                    raise _Stop("DESTINATION_DENIED")
                continue
            if target in self._open:
                unavailable = True
                continue
            try:
                stop_at, fault, output = self._fence(lambda: self._dispatch(key, entry, target, doc))
            except (_Stop, Denied):
                raise
            except Exception:
                self._uncertain = True
                raise _Stop("PROVIDER_UNKNOWN") from None
            if not self._clock() < stop_at:
                self._uncertain = True
                raise _Stop("TIMED_OUT")
            if fault is Fault.UNAVAILABLE:
                self._open.add(target)
                unavailable = True
                continue
            if fault is Fault.UNKNOWN:
                self._uncertain = True
                raise _Stop("PROVIDER_UNKNOWN")
            self._validate(entry, output)

            def commit():
                self._check(key, entry, (target, doc.data_class))
                if not self._clock() < stop_at:
                    raise _Stop("TIMED_OUT")
                self._results[invocation] = (key, target, doc.data_class, output)

            try:
                self._fence(commit)
            except _Stop as exc:
                if exc.code == "TIMED_OUT":
                    self._uncertain = True
                raise
            return Outcome(invocation, "SUCCEEDED", result_ref=invocation)
        raise _Stop("PROVIDER_UNAVAILABLE" if unavailable else "DESTINATION_DENIED")

    def invoke(self, proposal):
        if not self._gate.acquire(blocking=False):
            return Outcome(0, "DENIED", "BUSY")
        try:
            self._invocations += 1
            invocation = self._invocations
            try:
                outcome = self._run(proposal, invocation)
            except _Stop as exc:
                code = exc.code
                status = ("TIMED_OUT" if code == "TIMED_OUT" else "FAILED"
                          if code.startswith(("OUTPUT_", "PROVIDER_")) else "DENIED")
                outcome = Outcome(invocation, status, code)
            except Exception:
                # No provider/authority error strings, args, outputs or tracebacks in sink.
                outcome = Outcome(invocation, "DENIED", "GUARD_DENIED")
            self._audit.append((outcome.status, outcome.reason_code))
            return outcome
        finally:
            self._gate.release()

    def read_fixture_result(self, ref):
        """Internal run-scoped pull; refs are not grants. No runtime read route."""
        with self._gate:
            def read():
                if type(ref) is not int or ref not in self._results:
                    return None
                key, target, data_class, output = self._results[ref]
                self._check(key, _ENTRIES[key], (target, data_class))
                return dict(output)

            try:
                return self._fence(read)
            except Exception:
                return None
