"""Synthetic fixtures only; no startup, storage, models or network."""
from copy import deepcopy
from threading import Lock
import unittest

from app.legal_b.ops.experiment import CANONICAL, LEGACY, Lab, PINS, Result, evaluate_query, legacy_retrieval_rows
from app.legal_b.ops.online import Journal, Rejected


START = '2026-11-27T00:00:00Z'
AT = '2026-11-27T00:01:00Z'
END = '2026-11-28T00:00:00Z'


def event(eid='e1', entity='root1', version=1, **changes):
    return dict(dict(event_id=eid, event_type='RETRIEVAL_FINISHED', schema_version='1.0.0',
        occurred_at=AT, organization_id='org1', matter_id='m1', entity_id=entity,
        entity_version=version, actor_ref='svc', correlation_id='c1', status='SUCCEEDED',
        metadata={'stage': 'RETRIEVAL_TOTAL', 'duration_ms': 10},
        task_id='t1', run_id='r1', attempt_id='a1', trace_id='tr1'), **changes)


def usage(eid, dispatch, *, version=1, attempt='a1', cost=None, source='UNKNOWN', outcome='SUCCEEDED'):
    return event(eid, dispatch, version, event_type='MODEL_USAGE_RECORDED', attempt_id=attempt,
        status=outcome, metadata=dict(provider_id='provider1', provider_revision=None,
        model_id='model1', model_revision=None, input_tokens=100, output_tokens=10,
        usage_source='PROVIDER_REPORTED', cost_amount=cost, currency='USD' if cost is not None else None,
        cost_source=source, rate_or_ledger_ref='ledger1' if cost is not None else None))


class ScopedFixture:
    def __init__(self):
        self.lock = Lock()
        self.grants = {
            ('svc', 'org1', 'm1', 'ops.ingest'), ('svc', 'org2', 'm2', 'ops.ingest'),
            ('eng', 'org1', 'm1', 'ops.engineering.read'), ('admin', 'org1', 'm1', 'ops.admin.read'),
        }

    def fence(self, who, org, matters, op, effect):
        with self.lock:
            if not all((who, org, m, op) in self.grants for m in matters):
                raise Rejected('FORBIDDEN')
            return effect()


class OnlineTests(unittest.TestCase):
    def setUp(self):
        self.authority = ScopedFixture()
        # An exact synthetic fact registry stands in for an outbox/dispatch ledger.
        self.registry = []
        self.store = Journal(fence=self.authority.fence, now=lambda: END,
            verified_fact=lambda producer, e: producer == 'svc' and e in self.registry)

    def put(self, e):
        self.registry.append(deepcopy(e))
        return self.store.ingest('svc', e)

    def snapshot(self, *, actor='eng', view='engineering', org='org1', matters=('m1',), complete=True, clock=AT):
        return self.store.snapshot(actor, org, matters, view=view, start=START, end=END,
            coverage=lambda *args: complete, dispatch_clock=lambda *args: clock)

    def test_replay_correction_and_physical_retry(self):
        first = usage('e1', 'd1', cost='3', source='BILLED', outcome='FAILED')
        retry = usage('e2', 'd2', attempt='a2')
        self.assertEqual(self.put(first), 'ACCEPTED')
        self.assertEqual(self.put(retry), 'ACCEPTED')
        snap = self.snapshot()
        cost = snap['breakdown']['observed_usage']
        self.assertEqual((cost['known_actual_subtotal'], cost['known_actual_dispatches'], cost['observed_dispatches'], cost['data_status']),
            ({'USD': '3'}, 1, 2, 'UNKNOWN'))
        self.assertEqual(snap['metrics']['tokens_input_total']['value'], 200)
        self.assertEqual(self.put(first), 'DUPLICATE')
        self.assertEqual(self.put(dict(first, event_id='e-alias', occurred_at=AT.replace('Z', '+00:00'))), 'DUPLICATE')
        self.assertEqual(snap, self.snapshot())
        self.assertEqual(self.put(usage('e3', 'd1', version=2, cost='2.25', source='BILLED', outcome='FAILED')), 'ACCEPTED')
        self.assertEqual(self.put(usage('e4', 'd2', version=2, attempt='a2', cost='0', source='VERIFIED_NO_CHARGE')), 'ACCEPTED')
        self.assertEqual(self.put(first), 'DUPLICATE')
        corrected = self.snapshot()
        self.assertEqual(corrected['breakdown']['observed_usage']['known_actual_subtotal'], {'USD': '2.25'})
        self.assertEqual(corrected['metrics']['tokens_input_total']['value'], 200)
        self.assertNotEqual(corrected['watermark'], snap['watermark'])
        replica = Journal(fence=self.authority.fence, now=lambda: END,
            verified_fact=lambda producer, e: producer == 'svc' and e in self.registry)
        for row in reversed(self.registry):
            replica.ingest('svc', row)
        copy = replica.snapshot('eng', 'org1', ('m1',), view='engineering', start=START, end=END,
            coverage=lambda *args: True, dispatch_clock=lambda *args: AT)
        self.assertEqual(corrected['metrics'], copy['metrics'])
        self.assertEqual(corrected['breakdown'], copy['breakdown'])

    def test_gaps_and_conflicts(self):
        self.put(event('e0', 'root0'))
        self.assertEqual(self.put(event('e2', 'root1', 2)), 'GAP')
        self.assertIsNone(self.snapshot()['metrics']['retrieval_p95_ms']['value'])
        self.assertEqual(self.snapshot()['metrics']['retrieval_p95_ms']['data_status'], 'UNKNOWN')
        self.put(event())
        self.assertEqual(self.snapshot()['metrics']['retrieval_p95_ms']['sample_count'], 2)
        before = self.snapshot()
        with self.assertRaisesRegex(Rejected, '^FACT_CONFLICT$'):
            self.put(event('e1', 'different_root'))
        with self.assertRaisesRegex(Rejected, '^FACT_CONFLICT$'):
            self.put(event('e9', status='FAILED'))
        self.assertEqual(before, self.snapshot())

    def test_root_latency_window_and_missing_data(self):
        self.assertEqual(self.snapshot()['metrics']['retrieval_p95_ms']['data_status'], 'NO_DATA')
        self.put(event())
        self.put(event('e2', 'stage1', metadata={'stage': 'SEARCH', 'duration_ms': 9999}))
        self.put(event('e3', 'root2', status='FAILED', metadata={'stage': 'RETRIEVAL_TOTAL', 'duration_ms': 40}))
        self.put(event('e4', 'root3', occurred_at=END, metadata={'stage': 'RETRIEVAL_TOTAL', 'duration_ms': 800}))
        row = self.snapshot()['metrics']['retrieval_p95_ms']
        self.assertEqual((row['value'], row['sample_count'], row['data_status']), (40, 2, 'OK'))
        self.put(event('e5', 'root4', metadata={'stage': 'RETRIEVAL_TOTAL', 'duration_ms': None}))
        row = self.snapshot()['metrics']['retrieval_p95_ms']
        self.assertEqual((row['value'], row['sample_count'], row['population_count'], row['data_status']), (40, 2, 3, 'PARTIAL'))

    def test_scope_revocation_and_sourced_admin_unknown(self):
        initial = self.snapshot()
        self.put(event('other', organization_id='org2', matter_id='m2'))
        self.assertEqual(initial, self.snapshot())
        with self.assertRaisesRegex(Rejected, '^FORBIDDEN$'):
            self.snapshot(org='org2', matters=('m2',))
        with self.assertRaisesRegex(Rejected, '^FORBIDDEN$'):
            self.snapshot(matters=('m1', 'm2'))
        self.authority.grants.remove(('eng', 'org1', 'm1', 'ops.engineering.read'))
        with self.assertRaisesRegex(Rejected, '^FORBIDDEN$'):
            self.snapshot()
        admin = self.snapshot(actor='admin', view='admin')
        self.assertTrue(all(m['value'] is None and m['data_status'] == 'UNKNOWN' for m in admin['metrics'].values()))
        self.assertEqual(admin['breakdown'], {})

    def test_reject_payload_and_unregistered_opaque_ref(self):
        before = self.snapshot()
        for bad in (event(prompt='synthetic confidential text'), event(metadata={'stage': 'SEARCH',
                    'duration_ms': 1, 'args': {'text': 'synthetic'}}), event(event_type='RUN_SUCCEEDED'),
                    event(schema_version='0.1.0'), event(reason_code={'detail': 'synthetic'}),
                    event(metadata={'stage': ['SEARCH'], 'duration_ms': True}), event(occurred_at='2026-11-27T07:00:00+07:00'),
                    usage('e1', 'd1', cost='3', source='VERIFIED_NO_CHARGE')):
            with self.subTest(bad_type=bad['event_type']):
                with self.assertRaisesRegex(Rejected, '^VALIDATION_FAILED$'):
                    self.store.ingest('svc', bad)
        with self.assertRaisesRegex(Rejected, '^UNVERIFIED_FACT$'):
            self.store.ingest('svc', event(trace_id='UnregisteredSensitiveSlug'))
        self.assertEqual(before, self.snapshot())

    def test_estimate_separation_missing_clock_and_mixed_usage(self):
        e = usage('e1', 'd1', cost='7', source='RATE_CARD_ESTIMATE')
        e['metadata']['usage_source'] = 'LOCAL_ESTIMATE'
        self.put(e)
        self.put(usage('e2', 'd2', attempt='a2', cost='2', source='BILLED'))
        snap = self.snapshot()
        self.assertIsNone(snap['metrics']['tokens_input_total']['value'])
        cost = snap['breakdown']['observed_usage']
        self.assertEqual((cost['known_actual_subtotal'], cost['estimate_subtotal']), ({'USD': '2'}, {'USD': '7'}))
        no_clock = self.snapshot(clock=None)
        self.assertEqual(no_clock['metrics']['tokens_input_total']['data_status'], 'UNKNOWN')
        self.assertFalse(no_clock['breakdown']['observed_usage']['coverage_confirmed'])


class LabTests(unittest.TestCase):
    def setUp(self):
        self.pins = {k: k + '1' for k in PINS} | {'scorer': CANONICAL}
        self.refs = {'trial': {'base', 'new', 'partial'}, 'variant': {'a', 'b'},
                     'query': {'q1', 'q2'}, 'attempt': {'a1', 'a2', 'a3'},
                     'evidence': {'x', 'e1', 'e2'}, ('review', 'base', 'new'): {'review1'}}
        def fence(who, project, action, effect):
            if who != 'engineer' or project != 'lab1':
                raise Rejected('FORBIDDEN')
            return effect()
        self.lab = Lab(fence=fence, registered_pin=lambda project, key, value: value in
            {self.pins[key], 'config2' if key == 'config' else LEGACY if key == 'scorer' else self.pins[key]},
            registered_ref=lambda project, kind, ref: ref in self.refs.get(kind, set()))

    @staticmethod
    def gold(project, pins, query):
        return {'q1': {'e1', 'e2'}, 'q2': {'e2'}}[query]

    def open(self, trial, *, overrides=None):
        return self.lab.open('engineer', 'lab1', trial, pins=self.pins | (overrides or {}),
            roster=('q1', 'q2'), k=3, started_at=AT, variant='a' if trial == 'base' else 'b')

    def record(self, trial, row):
        return self.lab.record('engineer', 'lab1', trial, row)

    def fill(self, trial, *, missing=False):
        clock = iter([0, 8_000_000])
        row = evaluate_query('q1', evaluate=lambda q: ('SUCCEEDED', ('x', 'e1', 'e1'), ('a1', 'a2')),
                             clock=lambda: next(clock))
        self.assertEqual(self.record(trial, row), 'ACCEPTED')
        self.assertEqual(self.record(trial, row), 'DUPLICATE')
        self.record(trial, Result('q2', ('a3',), 'TIMED_OUT', (), None if missing else 50))
        self.lab.close('engineer', 'lab1', trial, closed_at=END)

    def scores(self, trial):
        return self.lab.snapshot('engineer', 'lab1', trial, gold=self.gold)

    def compare(self, **kwargs):
        defaults = dict(gold=self.gold, review_ref='review1', thresholds=lambda *args:
            dict(hit_at_k=.5, recall_at_k=.25, mrr_at_k=.25, offline_retrieval_p95_ms=50))
        return self.lab.compare('engineer', 'lab1', 'base', 'new', **(defaults | kwargs))

    def test_kpis_paired_decision_and_retry(self):
        self.open('base')
        self.open('new')
        self.assertEqual(self.open('new'), 'DUPLICATE')
        self.assertEqual(self.compare()['reason_code'], 'MISSING_METRICS')
        self.fill('base')
        self.fill('new')
        scores = self.scores('new')
        self.assertEqual([row['value'] for row in scores['metrics'].values()], [.5, .25, .25, 50])
        self.assertEqual(scores['timeout_count'], 1)
        self.assertEqual(scores['metrics']['hit_at_k']['denominator'], 2)
        decision = self.compare()
        self.assertEqual(decision['decision'], 'PROMOTE')
        self.assertEqual(decision['evidence']['review_ref'], 'review1')
        self.assertEqual(decision['decision_ref'], self.compare()['decision_ref'])
        self.assertNotIn('q1', repr(scores))
        self.assertEqual(self.compare(review_ref=None)['reason_code'], 'MISSING_REVIEW')
        self.assertEqual(self.compare(thresholds=lambda *args: {})['reason_code'], 'MISSING_POLICY')
        self.assertEqual(self.compare(thresholds=lambda *args: dict(hit_at_k=.51, recall_at_k=.25,
            mrr_at_k=.25, offline_retrieval_p95_ms=50))['decision'], 'REJECT')

    def test_config_mismatch_and_missing_metric(self):
        self.open('base')
        self.fill('base')
        self.open('new', overrides={'config': 'config2'})
        self.fill('new')
        self.assertEqual(self.compare()['reason_code'], 'UNMATCHED')
        self.open('partial')
        self.fill('partial', missing=True)
        self.assertEqual(self.scores('partial')['metrics']['offline_retrieval_p95_ms']['data_status'], 'PARTIAL')
        d = self.lab.compare('engineer', 'lab1', 'base', 'partial', gold=self.gold,
                             review_ref=None, thresholds=lambda *args: {})
        self.assertEqual(d['reason_code'], 'MISSING_METRICS')

    def test_legacy_projection_and_unknown_recall(self):
        self.open('base', overrides={'scorer': LEGACY})
        def runner(rows, *, k, mode, rerank):
            self.assertEqual((len(rows), k, mode, rerank), (2, 3, 'hybrid', False))
            return {'rows': [{'id': 'q1', 'rank': 2, 'latency_ms': 5.9, 'question': 'synthetic omit'},
                             {'id': 'q2', 'rank': None, 'latency_ms': 32.0}]}
        for row in legacy_retrieval_rows([{}, {}], k=3, mode='hybrid', rerank=False,
                                         attempt_ref=lambda q: (q, 'a' + q[-1]), runner=runner):
            self.record('base', row)
        self.lab.close('engineer', 'lab1', 'base', closed_at=END)
        view = self.scores('base')['metrics']
        self.assertEqual(view['hit_at_k']['value'], .5)
        self.assertEqual(view['recall_at_k']['data_status'], 'UNKNOWN')
        self.assertIsNone(view['recall_at_k']['value'])

    def test_lab_ref_validation_and_scope(self):
        self.open('base')
        for row in (Result('q1', ('a1',), 'SUCCEEDED', ('UnsupportedEvidenceSlug',), 1),
                    Result('q1', ('a1',), 'SUCCEEDED', ('synthetic raw text',), 1)):
            with self.assertRaisesRegex(Rejected, '^VALIDATION_FAILED$'):
                self.record('base', row)
        self.assertEqual(self.scores('base')['terminal_count'], 0)
        with self.assertRaisesRegex(Rejected, '^FORBIDDEN$'):
            self.lab.snapshot('engineer', 'lab2', 'base', gold=self.gold)


if __name__ == '__main__':
    unittest.main(verbosity=2)
