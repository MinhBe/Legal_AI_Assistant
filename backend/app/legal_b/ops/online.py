"""Local, synthetic only. No public route, exporter, or legacy log reader."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from hmac import new as hmac_new
from json import dumps
import re
from secrets import token_bytes
from threading import Lock


OUTCOMES = {'SUCCEEDED', 'FAILED', 'CANCELLED', 'TIMED_OUT'}
CATALOG = {
    'MATTER_INTAKE': ('matter', {'INTAKE'}),
    'ASSIGNMENT_CHANGED': ('grant', {'ACTIVE'}),
    'ACCESS_REVOKED': ('grant', {'REVOKED'}),
    'TOOL_CALLED': ('tool', OUTCOMES | {'DENIED'}),
    'RETRIEVAL_FINISHED': ('retrieval', OUTCOMES),
    'MODEL_USAGE_RECORDED': ('usage', OUTCOMES | {'UNKNOWN'}),
}
REQUIRED = set('event_id event_type schema_version occurred_at organization_id matter_id entity_id entity_version actor_ref correlation_id status metadata'.split())
EXEC = set('task_id run_id attempt_id trace_id'.split())
IDS = EXEC | set('event_id organization_id matter_id entity_id actor_ref correlation_id'.split())
REASONS = set('POLICY_DENIED ACCESS_REVOKED DEADLINE TIMEOUT UPSTREAM_ERROR VALIDATION_FAILED CANCEL_REQUESTED REVIEW_CHANGES INTERNAL_ERROR'.split())
USAGE = set('provider_id provider_revision model_id model_revision input_tokens output_tokens usage_source cost_amount currency cost_source rate_or_ledger_ref'.split())
ADMIN = ('case_cycle_time_avg', 'case_wip', 'deadline_sla_met', 'task_rework_rate', 'cost_per_approved_case')
ENGINEERING = ('retrieval_p95_ms', 'tokens_input_total', 'tokens_output_total', 'run_success_rate')


class Rejected(ValueError):
    """Only bounded reasons; never attach rejected input."""


def require(ok):
    if not ok:
        raise Rejected('VALIDATION_FAILED')


def opaque(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value) is not None


def number(value):
    return type(value) is int and 0 <= value <= 2**63 - 1


def utc(value):
    require(type(value) is str and re.fullmatch(
        r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)', value))
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise Rejected('VALIDATION_FAILED') from None


def canonical(value):
    return dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def enum(value, options):
    return type(value) is str and value in options


def validate(e):
    require(type(e) is dict and REQUIRED <= e.keys() <= REQUIRED | EXEC | {'reason_code'})
    name = e['event_type']
    require(enum(name, CATALOG) and e['schema_version'] == '1.0.0')
    kind, statuses = CATALOG[name]
    require(enum(e['status'], statuses) and number(e['entity_version']) and e['entity_version'] > 0)
    when = utc(e['occurred_at'])
    require(all(opaque(e[key]) for key in IDS & e.keys()))
    require(e.get('reason_code') is None or enum(e['reason_code'], REASONS))
    if kind in ('tool', 'usage', 'retrieval'):
        require(EXEC <= e.keys())
    if kind == 'matter':
        require(e['entity_id'] == e['matter_id'])
    m = e['metadata']
    require(type(m) is dict)
    if kind == 'retrieval':
        require(m.keys() == {'stage', 'duration_ms'} and enum(m['stage'], {'RETRIEVAL_TOTAL', 'SEARCH', 'RERANK'}))
        require(m['duration_ms'] is None or number(m['duration_ms']))
    elif kind == 'usage':
        require(m.keys() == USAGE)
        require(opaque(m['provider_id']) and opaque(m['model_id']))
        require(all(m[key] is None or opaque(m[key]) for key in ('provider_revision', 'model_revision')))
        tin, tout = m['input_tokens'], m['output_tokens']
        require(all(value is None or number(value) for value in (tin, tout)))
        require(enum(m['usage_source'], {'PROVIDER_REPORTED', 'LOCAL_ESTIMATE', 'UNKNOWN'}))
        require((tin is None and tout is None) == (m['usage_source'] == 'UNKNOWN'))
        source, amount, currency, ref = (m[key] for key in ('cost_source', 'cost_amount', 'currency', 'rate_or_ledger_ref'))
        require(enum(source, {'BILLED', 'RATE_CARD_ESTIMATE', 'VERIFIED_NO_CHARGE', 'UNKNOWN'}))
        if source == 'UNKNOWN':
            require(amount is currency is ref is None)
        else:
            require(type(amount) is str and re.fullmatch(r'[0-9]{1,18}(?:\.[0-9]{1,9})?', amount))
            require(type(currency) is str and re.fullmatch(r'[A-Z]{3}', currency) and opaque(ref))
            require(source != 'VERIFIED_NO_CHARGE' or Decimal(amount) == 0)
            require(source != 'RATE_CARD_ESTIMATE' or m['usage_source'] != 'UNKNOWN')
    else:
        require(not m)
    return kind, when


def metric(value=None, status='UNKNOWN', *, n=0, population=None, units=None,
           numerator=None, denominator=None, source=None):
    return dict(value=value, data_status=status, sample_count=n, population_count=population,
                units=units, numerator=numerator, denominator=denominator, source=source)


class Journal:
    """`fence(actor, org, matters, action, effect)` must authorize the whole scope
    and run/serve the effect under current authority; absence of a grant denies.
    `verified_fact` checks authoritative producer, all IDs/refs and ledger provenance
    against the server registry, not only their syntax. Both ports are trusted.
    """

    def __init__(self, *, fence, verified_fact, now):
        self._fence, self._verify, self._now = fence, verified_fact, now
        self._lock = Lock()
        self._salt = token_bytes(32)
        self._streams = {}
        self._by_id = {}
        self._position = 0  # private journal order; never a public cursor

    def ingest(self, producer, event):
        kind, when = validate(event)
        clean = deepcopy(event)
        org, matter, entity, eid, version = (clean[k] for k in (
            'organization_id', 'matter_id', 'entity_id', 'event_id', 'entity_version'))
        scope = (org, matter, kind, entity)
        fact_data = {k: v for k, v in clean.items() if k != 'event_id'}
        fact_data['occurred_at'] = when.isoformat()
        fact_data.setdefault('reason_code', None)
        fact = canonical(fact_data)
        digest = sha256(fact).digest()

        def apply():
            if self._verify(producer, deepcopy(clean)) is not True:
                raise Rejected('UNVERIFIED_FACT')
            with self._lock:
                identity = (scope, version, digest)
                old = self._by_id.get(eid)
                stream = self._streams.get(scope, {})
                prior = stream.get(version)
                if (old is not None and old != identity) or (prior is not None and prior[0] != digest):
                    raise Rejected('FACT_CONFLICT')
                if prior is not None:
                    self._by_id[eid] = identity
                    return 'DUPLICATE'
                self._position += 1
                stream[version] = (digest, clean, when, self._position)
                self._streams[scope] = stream
                self._by_id[eid] = identity
                return 'ACCEPTED' if len(stream) == max(stream) else 'GAP'

        return self._fence(producer, org, (matter,), 'ops.ingest', apply)

    def snapshot(self, actor, org, matters, *, view, start, end, coverage, dispatch_clock):
        """Coverage and dispatch clock are granted *server* ports read under fence.
        No historic watermark endpoint; same facts can be replayed to recompute.
        """
        lo, hi = utc(start), utc(end)
        require(lo < hi and opaque(org) and type(matters) is tuple and matters
                and all(opaque(m) for m in matters) and enum(view, {'admin', 'engineering'}))
        matters = tuple(sorted(set(matters)))

        def read():
            with self._lock:
                checkpoint, gaps, roots, usage = [], set(), [], []
                for key, stream in sorted(self._streams.items()):
                    kind = key[2]
                    if (key[0] != org or key[1] not in matters or view != 'engineering'
                            or kind not in ('retrieval', 'usage')):
                        continue
                    version = max(stream)
                    checkpoint.append((key, [(v, stream[v][0].hex()) for v in sorted(stream)]))
                    if len(stream) != version:
                        gaps.add(kind)
                        continue
                    _, e, when, _ = stream[version]
                    if kind == 'retrieval' and e['metadata']['stage'] == 'RETRIEVAL_TOTAL' and lo <= when < hi:
                        roots.append(e['metadata']['duration_ms'])
                    if kind == 'usage' and view == 'engineering':
                        clock = dispatch_clock(key[0], key[1], key[3])
                        if clock is None:
                            gaps.add('usage')
                        elif lo <= utc(clock) < hi:
                            usage.append(e['metadata'])
                complete = {kind: kind not in gaps and coverage(org, matters, kind, lo, hi) is True
                            for kind in ('retrieval', 'usage')} if view == 'engineering' else {}
                rows = {name: metric() for name in (ADMIN if view == 'admin' else ENGINEERING)}
                breakdown = {}
                if view == 'engineering':
                    values = sorted(x for x in roots if x is not None)
                    n = len(values)
                    status = ('OK' if complete['retrieval'] and n == len(roots) else 'PARTIAL') if n else (
                        'NO_DATA' if complete['retrieval'] and not roots else 'UNKNOWN')
                    rows['retrieval_p95_ms'] = metric(values[(95*n+99)//100-1] if n and 'retrieval' not in gaps else None,
                        'UNKNOWN' if 'retrieval' in gaps else status, n=n,
                        population=len(roots) if complete['retrieval'] else None,
                        units='ms', source='T.retrieval_root')
                    tokens = {}
                    for field in ('input_tokens', 'output_tokens'):
                        buckets = {'PROVIDER_REPORTED': [], 'LOCAL_ESTIMATE': []}
                        for m in usage:
                            if m[field] is not None:
                                buckets[m['usage_source']].append(m[field])
                        count = sum(map(len, buckets.values()))
                        tokens[field] = dict(
                            data_status=('UNKNOWN' if not complete['usage'] else 'NO_DATA' if not usage
                                         else 'OK' if count == len(usage) else 'PARTIAL' if count else 'UNKNOWN'),
                            observed_dispatches=len(usage), known_dispatches=count,
                            by_source={k: {'subtotal': sum(v) if v else None, 'count': len(v)} for k, v in buckets.items()})
                        metric_id = 'tokens_' + field.removesuffix('_tokens') + '_total'
                        # Source-specific values only: do not make a mixed usage headline.
                        sources = [k for k, v in buckets.items() if v]
                        value = sum(buckets[sources[0]]) if complete['usage'] and len(sources) == 1 else None
                        rows[metric_id] = metric(value, 'UNKNOWN' if len(sources) > 1 else tokens[field]['data_status'],
                            n=count, population=len(usage) if complete['usage'] else None,
                            units='tokens', numerator=value, source='T.latest_usage+F.dispatch_clock')
                        rows[metric_id]['usage_source'] = sources[0] if value is not None else None
                    breakdown['tokens'] = tokens
                    breakdown['observed_usage'] = cost_breakdown(usage)
                    breakdown['observed_usage']['coverage_confirmed'] = complete['usage']
                payload = dict(plane='online', definition_version='1.0.0', view=view,
                               window=[start, end], as_of=end, metrics=rows, breakdown=breakdown,
                               freshness='PROVISIONAL')
                mark = hmac_new(self._salt, canonical([actor, org, matters, checkpoint, payload]), 'sha256').hexdigest()
                return dict(payload, watermark=mark, computed_at=self._now())

        return self._fence(actor, org, matters, 'ops.' + view + '.read', read)


def cost_breakdown(latest_usage):
    actual, estimate = defaultdict(Decimal), defaultdict(Decimal)
    counts = Counter()
    for m in latest_usage:
        source = m['cost_source']
        counts[source] += 1
        if source != 'UNKNOWN':
            target = estimate if source == 'RATE_CARD_ESTIMATE' else actual
            target[m['currency']] += Decimal(m['cost_amount'])
    return dict(data_status='UNKNOWN', observed_dispatches=len(latest_usage),
                known_actual_dispatches=counts['BILLED'] + counts['VERIFIED_NO_CHARGE'],
                by_cost_source=dict(counts),
                known_actual_subtotal={k: format(v, 'f') for k, v in actual.items()},
                estimate_subtotal={k: format(v, 'f') for k, v in estimate.items()})
