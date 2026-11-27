"""Offline Lab only. No query text, vendor sink, online ingest or DB imports."""
from dataclasses import dataclass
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
    # Legacy runner only: article rank, never treated as provision-version evidence.
    legacy_rank: int | None = None


class Lab:
    """Local fixture store. A separate project fence/registry admits all identifiers.
    Manifest pins are registry refs, resolving to immutable hashes/provenance.
    """

    def __init__(self, *, fence, registered_pin, registered_ref):
        self._fence, self._pin, self._ref = fence, registered_pin, registered_ref
        self._trials = {}
        self._decisions = {}
        self._lock = Lock()

    def open(self, actor, project, trial, *, pins, roster, k, started_at, variant):
        utc(started_at)
        require(all(map(opaque, (project, trial, variant))) and number(k) and 0 < k <= 100
                and type(pins) is dict and pins.keys() == PINS and all(map(opaque, pins.values()))
                and enum(pins['scorer'], {CANONICAL, LEGACY})
                and type(roster) is tuple and roster and all(map(opaque, roster)) and len(set(roster)) == len(roster))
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
                self._trials[project, trial] = dict(spec=spec, rows={}, closed_at=None)
                return 'ACCEPTED'

        return self._fence(actor, project, 'lab.write', effect)

    def record(self, actor, project, trial, result):
        require(type(result) is Result and opaque(result.query_id)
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

    def snapshot(self, actor, project, trial, *, gold):
        """Gold is a trusted, pinned resolver. None=unknown, empty=not applicable.
        Only aggregate output is returned; never serialize row-level holdout.
        """
        def effect():
            with self._lock:
                return self._score(project, trial, gold)
        return self._fence(actor, project, 'lab.read', effect)

    def _score(self, project, trial, gold):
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
            for q in spec['roster']:
                r = rows[q]
                if legacy:
                    # Runner already excluded refuse rows; roster pins its scored IDs.
                    rank = r.legacy_rank
                else:
                    labels = gold(project, spec['pins'].copy(), q)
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
        return dict(plane='offline', trial_ref=trial, manifest_digest=sha256(canonical(spec)).hexdigest(),
                    k=spec['k'], scorer=spec['pins']['scorer'], started_at=spec['started_at'],
                    closed_at=entry['closed_at'], complete=complete, missing_labels_or_results=missing,
                    unlabelled=unlabelled, terminal_count=len(rows),
                    timeout_count=sum(r.outcome == 'TIMED_OUT' for r in rows.values()), metrics=scores)

    def compare(self, actor, project, baseline, candidate, *, gold, thresholds, review_ref):
        """Thresholds are absolute candidate limits from a pre-approved policy port.
        `review_ref` must attest the pair, metric policy and additional release gates.
        This is a recommendation only, never a routing or release action.
        """
        def effect():
            with self._lock:
                left, right = (self._trials.get((project, trial)) for trial in (baseline, candidate))
                require(left is not None and right is not None)
                a, b = left['spec'], right['spec']
                def decision(status, reason, evidence=None):
                    row = dict(decision=status, reason_code=reason, trial_refs=[baseline, candidate],
                               manifest_digests=[sha256(canonical(spec)).hexdigest() for spec in (a, b)],
                               evidence=evidence)
                    key = sha256(canonical(row)).hexdigest()
                    self._decisions.setdefault((project, key), canonical(row))
                    return dict(row, decision_ref=key)
                if baseline == candidate or a['pins'] != b['pins'] or a['roster'] != b['roster'] or a['k'] != b['k']:
                    return decision('INCONCLUSIVE', 'UNMATCHED')
                l, r = (self._score(project, trial, gold) for trial in (baseline, candidate))
                if any(s['metrics'][m]['data_status'] != 'OK' for s in (l, r) for m in METRICS):
                    return decision('INCONCLUSIVE', 'MISSING_METRICS')
                policy = thresholds(project, baseline, candidate)
                if (type(policy) is not dict or policy.keys() != set(METRICS) or any(
                        type(v) not in (int, float) or not 0 <= v <= (2**63-1 if m == METRICS[-1] else 1)
                        for m, v in policy.items())):
                    return decision('INCONCLUSIVE', 'MISSING_POLICY')
                evidence = dict(baseline=l['metrics'], candidate=r['metrics'], limits=policy.copy())
                if any(r['metrics'][m]['value'] < policy[m] for m in METRICS[:-1]) or r['metrics'][METRICS[-1]]['value'] > policy[METRICS[-1]]:
                    return decision('REJECT', 'LIMIT_FAILED', evidence)
                if not opaque(review_ref) or self._ref(project, ('review', baseline, candidate), review_ref) is not True:
                    return decision('INCONCLUSIVE', 'MISSING_REVIEW', evidence)
                evidence['review_ref'] = review_ref
                return decision('PROMOTE', 'REVIEWED_LIMITS_MET', evidence)
        return self._fence(actor, project, 'lab.decide', effect)


def evaluate_query(query_id, *, evaluate, clock=monotonic_ns):
    """For an already authorized local execution. `evaluate` owns query resolution,
    retry/deadline enforcement and outcome mapping; returns no text. Elapsed time
    includes real retries, not child spans. Caller records once via Lab.record.
    """
    require(opaque(query_id))
    start = clock()
    outcome, evidence_refs, attempt_refs = evaluate(query_id)
    elapsed = clock() - start
    require(number(elapsed))
    return Result(query_id, attempt_refs, outcome, evidence_refs, elapsed // 1_000_000)


def legacy_retrieval_rows(rows, *, k, mode, rerank, attempt_ref, runner=None):
    """Opt-in adapter to pinned eval_gold.run_retrieval and its scorer. Only invoke
    in a separately approved evaluator environment; no CLI/log/persistence reuse.
    Caller pins roster and maps legacy IDs to server IDs in that environment.
    """
    if runner is None:
        from scripts.eval_gold import run_retrieval as runner
    report = runner(rows, k=k, mode=mode, rerank=rerank)
    for row in report['rows']:
        query, attempt = attempt_ref(row['id'])
        # Legacy nearest integral ms, no versioned ranked evidence or general Recall.
        yield Result(query, (attempt,), 'SUCCEEDED', None, round(row['latency_ms']), row['rank'])
