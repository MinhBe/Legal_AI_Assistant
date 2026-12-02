"""Tách node truy xuất và trả lời để graph chỉ giữ điều phối."""
from math import isfinite

from .generation import INSUFFICIENT, NOTICE, citations, citations_outside_basis, rag_input, verify
from .lang import language_label, sparse_keywords
from .lc import answer_chain, hit_from_doc
from .llm import local_chat_model
from .temporal import mode_for
from .tracing import token_usage

DENSE_MIN_COSINE = 0.80  # Dự phòng đa ngữ khi không có BM25 hỗ trợ; không phải xác suất đúng.


class ChatNodes:
    def _local_file(self, state):
        return self.local_files and state.get('source', {}).get('type') == 'file'

    def _lookup(self, state):
        if self._local_file(state):
            return {}, {'cache': 'miss', 'bypass': 'local_file'}
        if state.get('model'):
            return {}, {'cache': 'miss', 'bypass': 'model_override'}
        if state['guard_data']['action'] != 'allow' or not state['query'] or state['contextual']:
            return {}, {'cache': 'miss', 'bypass': 'masked_contextual_or_empty'}
        policy, point = mode_for(state['query'], self.law.temporal_mode)
        prepared = self.cache.prepare(state['masked'], f"{state['scope']}:{state['language']}:{policy}:{point}")
        found, candidate = self.cache.lookup(prepared)
        if found:
            source = found.pop('_basis_trace_id', None)
            return {'result': found, 'previous_query': state['compact']}, {
                'cache': 'hit', 'usage': token_usage(), 'basis_trace_id': source}
        return {'prepared_cache': prepared}, {'cache': 'miss', 'semantic_candidate': candidate}

    @staticmethod
    def _explain(hit):
        return {key: hit[key] for key in ('chunk_id', 'provision_ref', 'explain')}

    def _translate(self, state):
        text = state['masked']
        if state['contextual']:
            text = f"{state['previous_query']}\n{text}"
        translator = self.chat_translator_for(state.get('model')) if self.chat_model_for else self.translator
        query, meta = translator.invoke(text, state['language'], state['scope'])
        return {'translated_query': query}, meta

    def _retrieve(self, state):
        code = state['language']
        translated = state.get('translated_query')
        query = translated or state['query']
        sparse = (sparse_keywords(query) or None) if code == 'en' and not translated else None
        # Temporal policy consumes the original query, never an LLM-translated date.
        law = self.law.model_copy(update={'k': 50, 'sparse_query': sparse,
                                          'temporal_query': state['query'] if translated else None})
        ranked = law.invoke(query)
        raw = [hit_from_doc(doc) for doc in ranked[:self.law.k]]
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
                                'accepted': len(hits), 'top_k': self.law.k,
                                'ranked_chunk_ids': [doc.metadata['chunk_id'] for doc in ranked],
                                'llm_translation_used': bool(translated),
                                'sparse_keywords_translated': bool(sparse)}

    def _answer(self, state):
        verified, usage, reply = None, token_usage(), {}
        code = state['language']
        if state['hits'] and self._local_file(state):
            hits = state['hits'][:3]
            extracts = '\n\n'.join(f"[{h['chunk_id']}] {h['text'][:650]}" for h in hits)
            result = {'status': 'ok', 'answer': extracts, 'citations': citations(hits), 'notice': NOTICE}
            return {'result': result}, {'status': 'ok', 'llm_route': 'local_extract', 'usage': usage}
        if state['hits']:
            question = state['compact']
            if state['contextual']:
                question = f"{question}\nNgữ cảnh lượt trước: {state['previous_query']}"
            choice = state.get('model')
            model = self.chat_model_for(choice) if self.chat_model_for else (
                local_chat_model(choice) if choice else self.llm)
            reply, usage = answer_chain(model).invoke({**rag_input(question, state['hits']),
                                                       'language': language_label(code)})
            verified = verify(reply, state['hits'], self.retriever.chunks)
        insufficient = 'I do not have enough legal basis to answer.' if code == 'en' else INSUFFICIENT
        notice = 'For reference only; not legal advice.' if code == 'en' else NOTICE
        result = ({'status': 'ok', 'answer': verified[0], 'citations': verified[1], 'notice': notice}
                  if verified else {'status': 'insufficient_basis', 'answer': insufficient, 'citations': []})
        updates = {'result': result}
        if verified and not state['contextual']:
            updates['previous_query'] = state['compact']
        return updates, {'status': result['status'], 'citations': result['citations'], 'usage': usage,
                         'citations_outside_basis': citations_outside_basis(reply, state['hits'])}

    def _write(self, state):
        if state.get('prepared_cache') and state['result']['status'] == 'ok':
            self.cache.write(state['prepared_cache'], {**state['result'], '_basis_trace_id': state.get('trace_id')})
            return {}, {'cache': 'write'}
        return {}, {'cache': 'miss', 'write_skipped': True}
