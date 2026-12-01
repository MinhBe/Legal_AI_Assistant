# Sơ đồ LangGraph — LawVN demo

Sinh bằng `scripts/demo/export_graphs.py`.

## Chat

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	guard(guard)
	cache_lookup(cache_lookup)
	retrieve(retrieve)
	answer(answer)
	cache_write(cache_write)
	__end__([<p>__end__</p>]):::last
	__start__ --> guard;
	answer --> cache_write;
	cache_lookup -. &nbsp;False&nbsp; .-> __end__;
	cache_lookup -. &nbsp;True&nbsp; .-> retrieve;
	guard -. &nbsp;False&nbsp; .-> __end__;
	guard -. &nbsp;True&nbsp; .-> cache_lookup;
	retrieve --> answer;
	cache_write --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

## Soạn thảo và duyệt

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	guard(guard)
	agent(agent)
	tools(tools)
	self_check(self_check)
	review(review)
	__end__([<p>__end__</p>]):::last
	__start__ --> guard;
	agent -. &nbsp;False&nbsp; .-> self_check;
	agent -. &nbsp;True&nbsp; .-> tools;
	guard -. &nbsp;True&nbsp; .-> __end__;
	guard -. &nbsp;False&nbsp; .-> agent;
	self_check -. &nbsp;False&nbsp; .-> __end__;
	self_check -. &nbsp;True&nbsp; .-> review;
	tools --> agent;
	review --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
