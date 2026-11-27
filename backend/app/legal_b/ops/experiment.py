"""Offline Lab only. No query text, vendor sink, online ingest or DB imports."""
from dataclasses import asdict, dataclass
from hashlib import sha256
from threading import Lock
from time import monotonic_ns

from .online import canonical, enum, metric, number, opaque, require, utc


PINS = frozenset('code dirty config policy dataset split labels as_of corpus index scorer model hardware runtime seed condition repetition limits'.split())
METRICS = ('hit_at_k', 'recall_at_k', 'mrr_at_k', 'offline_retrieval_p95_ms')
OUTCOMES = {'SUCCEEDED', 'FAILED', 'TIMED_OUT', 'CANCELLED'}
CANONICAL = 'provision-version-v1'
LEGACY = 'legacy-article-v5'


@dataclass(frozen=True)
class Result:
    query_id: str
    attempt_refs: tuple[str, ...]
    outcome: str
    evidence_refs: tuple[str, ...] | None
    duration_ms: int | None
    execution_id: str
    # Legacy runner only: article rank, never treated as provision-version evidence.
    legacy_rank: int | None = None


def digest(value):
    return sha256(canonical(value)).hexdigest()


def label_snapshot_digest(project, dataset, split, roster, labels):
    """Hash validated opaque refs in roster order, with each label set sorted."""
    return digest(['label-snapshot-v1', project, dataset, split,
                   [(q, None if labels[q] is None else sorted(labels[q])) for q in roster]])


def trial_digest(entry):
    return digest(['trial-v1', entry['execution_id'], entry['closed_at'],
                   [asdict(entry['rows'][q]) for q in entry['spec']['roster'] if q in entry['rows']]])


class Lab:
    """Local fixture store. Manifest refs resolve to immutable revisions.
    Trusted execution verifier checks the complete terminal fact and its attempts
    against actual runner provenance, not merely a caller-echoed execution ID.
    Trusted policy and review ports resolve immutable pins and gate attestations.
    Only server wiring supplies the scoped label snapshot reader; requests never do.
    """

    def __init__(self, *, fence, registered_pin, registered_ref, verified_execution,
                 pinned_limits, verified_review, read_label_snapshot):
        self._fence, self._pin, self._ref = fence, registered_pin, registered_ref
        self._execution, self._limits, self._review = verified_execution, pinned_limits, verified_review
        self._labels = read_label_snapshot
        self._trials = {}
        self._decisions = {}
        self._lock = Lock()

    def open(self, actor, project, trial, *, pins, roster, k, started_at, variant):
        utc(started_at)
        require(all(map(opaque, (project, trial, variant))) and number(k) and 0 < k <= 100
                and type(pins) is dict and pins.keys() == PINS and all(map(opaque, pins.values()))
                and enum(pins['scorer'], {CANONICAL, LEGACY})
                and type(roster) is tuple and roster and all(map(opaque, roster)) and len(set(roster)) == len(roster))
        if pins['scorer'] == CANONICAL:
            require(len(pins['labels']) == 64 and all(c in '0123456789abcdef' for c in pins['labels']))
        spec = dict(pins=pins.copy(), roster=roster, k=k, started_at=started_at, variant=variant)

        def effect():
            require(all(self._pin(project, key, value) is True for key, value in spec['pins'].items()))
            require(self._ref(project, 'trial', trial) is True
                    and self._ref(project, 'variant', variant) is True
                    and all(self._ref(project, 'query', q) is True for q in roster))
            with self._lock:
                previous = self._trials.get((project, trial))
                if previous is not None:
                    require(spec == previous['spec'])
                    return 'DUPLICATE'
                self._trials[project, trial] = dict(spec=spec, rows={}, closed_at=None,
                    execution_id=digest(['execution-v1', project, trial, spec]))
                return 'ACCEPTED'

        return self._fence(actor, project, 'lab.write', effect)

    def record(self, actor, project, trial, result):
        require(type(result) is Result and opaque(result.query_id) and opaque(result.execution_id)
                and enum(result.outcome, OUTCOMES) and type(result.attempt_refs) is tuple
                and 0 < len(result.attempt_refs) <= 64 and all(map(opaque, result.attempt_refs))
                and len(set(result.attempt_refs)) == len(result.attempt_refs)
                and (result.duration_ms is None or number(result.duration_ms))
                and (result.evidence_refs is None or (type(result.evidence_refs) is tuple
                     and len(result.evidence_refs) <= 100 and all(map(opaque, result.evidence_refs))))
                and (result.legacy_rank is None or (number(result.legacy_rank) and result.legacy_rank > 0)))

        def effect():
            require(all(self._ref(project, 'attempt', a) is True for a in result.attempt_refs)
                    and all(self._ref(project, 'evidence', e) is True for e in result.evidence_refs or ()))
            with self._lock:
                entry = self._trials.get((project, trial))
                require(entry is not None)
                spec = entry['spec']
                legacy = spec['pins']['scorer'] == LEGACY
                require(result.query_id in spec['roster'])
                if legacy:
                    require(result.evidence_refs is None and (result.legacy_rank is None or result.legacy_rank <= spec['k']))
                else:
                    require(result.legacy_rank is None and (result.evidence_refs is None or len(result.evidence_refs) <= spec['k']))
                require(result.outcome == 'SUCCEEDED' or (not result.evidence_refs and result.legacy_rank is None))
                require(result.execution_id == entry['execution_id']
                        and self._execution(project, entry['execution_id'], result) is True)
                old = entry['rows'].get(result.query_id)
                if old is not None:
                    require(old == result)
                    return 'DUPLICATE'
                require(entry['closed_at'] is None)
                entry['rows'][result.query_id] = result
                return 'ACCEPTED'

        return self._fence(actor, project, 'lab.write', effect)

    def close(self, actor, project, trial, *, closed_at):
        closed = utc(closed_at)

        def effect():
            with self._lock:
                entry = self._trials.get((project, trial))
                require(entry is not None and closed >= utc(entry['spec']['started_at']))
                require(entry['closed_at'] is None or entry['closed_at'] == closed_at)
                entry['closed_at'] = closed_at

        return self._fence(actor, project, 'lab.write', effect)

    def _verified_labels(self, project, spec):
        pins, roster = spec['pins'], spec['roster']
        snapshot = self._labels(project, pins['dataset'], pins['split'], pins['labels'])
        if type(snapshot) is not dict:
            return None
        rows = snapshot.copy()  # Use the same rows for verification and scoring.
        if (not all(map(opaque, rows)) or rows.keys() != set(roster)
                or any(refs is not None and (type(refs) is not tuple
                       or not all(map(opaque, refs)) or len(set(refs)) != len(refs))
                       for refs in rows.values())):
            return None
        if label_snapshot_digest(project, pins['dataset'], pins['split'], roster, rows) != pins['labels']:
            return None
        return {q: None if refs is None else frozenset(refs) for q, refs in rows.items()}

    def snapshot(self, actor, project, trial):
        """Return aggregates only; never serialize row-level holdout."""
        def effect():
            with self._lock:
                return self._score(project, trial)
        return self._fence(actor, project, 'lab.read', effect)

    def _score(self, project, trial):
        entry = self._trials.get((project, trial))
        require(entry is not None)
        spec, rows = entry['spec'], entry['rows']
        total = len(spec['roster'])
        complete = entry['closed_at'] is not None and len(rows) == total
        legacy = spec['pins']['scorer'] == LEGACY
        durations = sorted(r.duration_ms for r in rows.values() if r.duration_ms is not None)
        hits, recalls, mrrs = [], [], []
        missing = unlabelled = 0
        if complete:
            snapshot = None if legacy else self._verified_labels(project, spec)
            for q in spec['roster']:
                r = rows[q]
                if legacy:
                    # Runner already excluded refuse rows; roster pins its scored IDs.
                    rank = r.legacy_rank
                else:
                    labels = None if snapshot is None else snapshot[q]
                    if labels is None or (r.outcome == 'SUCCEEDED' and r.evidence_refs is None):
                        missing += 1
                        continue
                    if not labels:
                        unlabelled += 1
                        continue
                    ranks = r.evidence_refs or ()
                    rank = next((i for i, ref in enumerate(ranks, 1) if ref in labels), None)
                    recalls.append(len(set(ranks) & labels) / len(labels))
                hits.append(int(rank is not None))
                mrrs.append(1 / rank if rank else 0)
        scores = {}
        for name, vals in zip(METRICS, (hits, recalls, mrrs)):
            n = len(vals)
            available = complete and not missing and not (legacy and name == 'recall_at_k')
            scores[name] = metric(sum(vals)/n if available and n else None,
                ('OK' if n else 'NO_DATA') if available else 'UNKNOWN', n=n,
                population=total, units='fraction', numerator=sum(vals) if available else None,
                denominator=n if available else None, source='L.legacy_article' if legacy else 'L.provision_version')
        n = len(durations)
        scores[METRICS[-1]] = metric(durations[(95*n+99)//100-1] if complete and n else None,
            ('OK' if n == total else 'PARTIAL' if n else 'UNKNOWN') if complete else 'UNKNOWN',
            n=n, population=total, units='ms', source='L.query_terminal')
        return dict(plane='offline', trial_ref=trial, manifest_digest=digest(spec),
                    execution_id=entry['execution_id'], trial_digest=trial_digest(entry) if complete else None,
                    k=spec['k'], scorer=spec['pins']['scorer'], started_at=spec['started_at'],
                    closed_at=entry['closed_at'], complete=complete, missing_labels_or_results=missing,
                    unlabelled=unlabelled, terminal_count=len(rows),
                    timeout_count=sum(r.outcome == 'TIMED_OUT' for r in rows.values()), metrics=scores)

    def compare(self, actor, project, baseline, candidate, *, review_ref):
        """Thresholds resolve from the immutable manifest policy/limits tuple.
        `review_ref` must attest the binding digest and additional release gates.
        This is a recommendation only, never a routing or release action.
        """
        def effect():
            with self._lock:
                left, right = (self._trials.get((project, trial)) for trial in (baseline, candidate))
                require(left is not None and right is not None)
                a, b = left['spec'], right['spec']
                def decision(status, reason, evidence=None):
                    row = dict(decision=status, reason_code=reason, trial_refs=[baseline, candidate],
                               manifest_digests=[digest(spec) for spec in (a, b)], evidence=evidence)
                    key = digest(row)
                    self._decisions.setdefault((project, key), canonical(row))
                    return dict(row, decision_ref=key)
                if baseline == candidate or a['pins'] != b['pins'] or a['roster'] != b['roster'] or a['k'] != b['k']:
                    return decision('INCONCLUSIVE', 'UNMATCHED')
                l, r = (self._score(project, trial) for trial in (baseline, candidate))
                if any(s['metrics'][m]['data_status'] != 'OK' for s in (l, r) for m in METRICS):
                    return decision('INCONCLUSIVE', 'MISSING_METRICS')
                policy_ref, limits_ref = (a['pins'][k] for k in ('policy', 'limits'))
                limits = self._limits(project, policy_ref, limits_ref)
                if type(limits) is not dict:
                    return decision('INCONCLUSIVE', 'MISSING_POLICY')
                limits = limits.copy()
                if limits.keys() != set(METRICS) or any(
                        type(v) not in (int, float) or not 0 <= v <= (2**63-1 if m == METRICS[-1] else 1)
                        for m, v in limits.items()):
                    return decision('INCONCLUSIVE', 'MISSING_POLICY')
                binding = dict(project=project, trial_refs=[baseline, candidate],
                               trial_digests=[l['trial_digest'], r['trial_digest']],
                               label_snapshot_digest=a['pins']['labels'],
                               policy_ref=policy_ref, limits_ref=limits_ref, limits=limits)
                review_digest = digest(['review-v2', binding])
                evidence = dict(baseline=l['metrics'], candidate=r['metrics'],
                                **binding, review_digest=review_digest)
                if not opaque(review_ref) or self._review(project, review_ref, review_digest) is not True:
                    return decision('INCONCLUSIVE', 'MISSING_REVIEW', evidence)
                evidence['review_ref'] = review_ref
                if any(r['metrics'][m]['value'] < limits[m] for m in METRICS[:-1]) or r['metrics'][METRICS[-1]]['value'] > limits[METRICS[-1]]:
                    return decision('REJECT', 'LIMIT_FAILED', evidence)
                return decision('PROMOTE', 'REVIEWED_LIMITS_MET', evidence)
        return self._fence(actor, project, 'lab.decide', effect)


def evaluate_query(query_id, *, execution_id, evaluate, clock=monotonic_ns):
    """Authorized adapter must resolve the execution's pins and attest the result.
    `evaluate` owns query resolution, retries/deadline and typed outcome mapping.
    Elapsed time includes real retries, not child spans; no query text is returned.
    """
    require(opaque(query_id) and opaque(execution_id))
    start = clock()
    outcome, evidence_refs, attempt_refs = evaluate(execution_id, query_id)
    elapsed = clock() - start
    require(number(elapsed))
    return Result(query_id, attempt_refs, outcome, evidence_refs, elapsed // 1_000_000, execution_id)


def legacy_retrieval_rows(rows, *, execution_id, k, mode, rerank, attempt_ref, runner=None):
    """Opt-in adapter to pinned eval_gold.run_retrieval and its scorer. Only invoke
    in a separately approved evaluator environment; no CLI/log/persistence reuse.
    Caller resolves effective pins, maps legacy IDs and attests terminal facts.
    """
    if runner is None:
        from scripts.eval_gold import run_retrieval as runner
    report = runner(rows, k=k, mode=mode, rerank=rerank)
    for row in report['rows']:
        query, attempt = attempt_ref(row['id'])
        # Legacy nearest integral ms, no versioned ranked evidence or general Recall.
        yield Result(query, (attempt,), 'SUCCEEDED', None, round(row['latency_ms']), execution_id, row['rank'])
