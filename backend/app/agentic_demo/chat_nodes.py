"""Tách node truy xuất và trả lời để graph chỉ giữ điều phối."""
import json
from math import isfinite

from .generation import INSUFFICIENT, NOTICE, citations, verify
from .lang import language_label, sparse_keywords
from .lc import answer_chain, hit_from_doc
from .tracing import token_usage

DENSE_MIN_COSINE = 0.80  # Dự phòng đa ngữ khi không có BM25 hỗ trợ; không phải xác suất đúng.


class ChatNodes:
    def _lookup(self, state):
        if state['guard_data']['action'] != 'allow' or not state['query'] or state['contextual']:
            return {}, {'cache': 'miss', 'bypass': 'masked_contextual_or_empty'}
        prepared = self.cache.prepare(state['masked'], f"{state['scope']}:{state['language']}")
        found, candidate = self.cache.lookup(prepared)
        if found:
            return {'result': found, 'previous_query': state['compact']}, {'cache': 'hit', 'usage': token_usage()}
        return {'prepared_cache': prepared}, {'cache': 'miss', 'semantic_candidate': candidate}

    @staticmethod
    def _explain(hit):
        return {key: hit[key] for key in ('chunk_id', 'explain')}

    def _translate(self, state):
        text = state['masked']
        if state['contextual']:
            text = f"{state['previous_query']}\n{text}"
        query, meta = self.translator.invoke(text, state['language'], state['scope'])
        return {'translated_query': query}, meta

    def _retrieve(self, state):
        code = state['language']
        translated = state.get('translated_query')
        query = translated or state['query']
        sparse = (sparse_keywords(query) or None) if code == 'en' and not translated else None
        law = self.law.model_copy(update={'sparse_query': sparse}) if sparse else self.law
        raw = [hit_from_doc(doc) for doc in law.invoke(query)]
        hits = []
        for hit in raw:
            explain = hit['explain']
            score, cosine, rank = (explain.get(key) for key in ('rrf_score', 'dense_score', 'dense_rank'))
            hybrid = isinstance(score, (int, float)) and isfinite(score) and score >= self.min_rrf
            crosslingual = (code != 'vi' and not translated and rank in range(1, 6) and isinstance(cosine, (int, float))
                            and isfinite(cosine) and cosine >= DENSE_MIN_COSINE)
            if hybrid or crosslingual:
                hits.append(hit)
        return {'hits': hits}, {'min_rrf_score': self.min_rrf, 'hits': [self._explain(h) for h in raw],
                                'accepted': len(hits), 'llm_translation_used': bool(translated),
                                'sparse_keywords_translated': bool(sparse)}

    def _answer(self, state):
        verified, usage = None, token_usage()
        code = state['language']
        if state['hits']:
            question = state['compact']
            if state['contextual']:
                question = f"{question}\nNgữ cảnh lượt trước: {state['previous_query']}"
            basis = [{**ref, 'text': hit['text']} for ref, hit in zip(citations(state['hits']), state['hits'])]
            reply, usage = answer_chain(self.llm).invoke({'question': question, 'language': language_label(code),
                                                         'basis': json.dumps(basis, ensure_ascii=False)})
            verified = verify(reply, state['hits'], self.retriever.chunks)
        insufficient = 'I do not have enough legal basis to answer.' if code == 'en' else INSUFFICIENT
        notice = 'For reference only; not legal advice.' if code == 'en' else NOTICE
        result = ({'status': 'ok', 'answer': verified[0], 'citations': verified[1], 'notice': notice}
                  if verified else {'status': 'insufficient_basis', 'answer': insufficient, 'citations': []})
        updates = {'result': result}
        if verified and not state['contextual']:
            updates['previous_query'] = state['compact']
        return updates, {'status': result['status'], 'citations': result['citations'], 'usage': usage}

    def _write(self, state):
        if state.get('prepared_cache') and state['result']['status'] == 'ok':
            self.cache.write(state['prepared_cache'], state['result'])
            return {}, {'cache': 'write'}
        return {}, {'cache': 'miss', 'write_skipped': True}
