"use client";

/* Trang knowledge graph: giữ state và lắp các phần lại với nhau.
   - lib/graph/model.ts           từ vựng, ontology, khớp triplet, chuỗi lọc (thuần)
   - lib/graph/drawForceGraph.ts  vẽ đồ thị chính bằng d3
   - components/graph/*           bản đồ quan hệ, thanh công cụ, chip lọc, các tab */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Script from "next/script";
import Link from "next/link";

import FilterChips from "@/components/graph/FilterChips";
import GraphToolbar from "@/components/graph/GraphToolbar";
import RelationshipMap from "@/components/graph/RelationshipMap";
import { DetailPanel, HelpPanel, LookupPanel, Overview } from "@/components/graph/SidePanels";
import { drawForceGraph, type ForceGraph } from "@/lib/graph/drawForceGraph";
import {
  buildView, deriveOntology, type GNode, type GraphData, type GroupBy, type InspectorRole, lookupNodes,
  ontoPositions, type Panel, sid, tid, type Triplet,
} from "@/lib/graph/model";
import { apiFetch } from "@/lib/api";
import { RequirePerm } from "@/lib/auth";
import { currentMode, type Mode } from "@/lib/mode";
import { loadNumber, saveNumber, startDrag } from "@/lib/ui/drag";

const STATIC_DEMO = process.env.NEXT_PUBLIC_STATIC_DEMO === "1";
const DOC_STATUS: Record<string, string> = {
  pending_review: "chờ duyệt", approved: "đã duyệt", rejected: "đã loại", failed: "lỗi",
};

const toggled = (set: Set<string>, item: string) => {
  const next = new Set(set);
  if (next.has(item)) next.delete(item); else next.add(item);
  return next;
};

export default function GraphPage() {
  return (
    <RequirePerm perm="graph">
      <GraphPageInner />
    </RequirePerm>
  );
}

function GraphPageInner() {
  const svgRef = useRef<SVGSVGElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<ForceGraph | null>(null);
  const fittedData = useRef<GraphData | null>(null);

  const [raw, setRaw] = useState<GraphData>({ nodes: [], edges: [] });
  const [request, setRequest] = useState({ query: "" });
  const [docId, setDocId] = useState<string | null>(null);
  const [docInfo, setDocInfo] = useState<{ filename: string; status: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [scriptError, setScriptError] = useState(false);
  const [d3Ready, setD3Ready] = useState(false);
  const [selected, setSelected] = useState<GNode | null>(null);
  const [cameraTarget, setCameraTarget] = useState<{ id: string } | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [embed, setEmbed] = useState(false);
  const [role, setRole] = useState<InspectorRole>("Admin");

  /* ontology-driven state, mirroring the yFiles demo */
  const [hiddenNodeTypes, setHiddenNodeTypes] = useState<Set<string>>(new Set());
  const [hiddenEdgeTypes, setHiddenEdgeTypes] = useState<Set<string>>(new Set());
  const [filterTriplet, setFilterTriplet] = useState<Triplet | null>(null);
  const [highlight, setHighlight] = useState<Triplet | null>(null);
  const [focusId, setFocusId] = useState<string | null>(null);
  const [groupBy, setGroupBy] = useState<GroupBy>("radial");

  /* right-hand collapsible panels */
  const [panel, setPanel] = useState<Panel>("detail");
  const [lookup, setLookup] = useState("");
  const [lookupType, setLookupType] = useState<string>("");
  const [sideW, setSideW] = useState<number | undefined>();
  // cổng 3001 = chế độ ôn phỏng vấn; fetchGraph đọc thẳng currentMode() nên không phải chờ state này
  const [mode, setMode] = useState<Mode>("law");

  useEffect(() => {
    const w = loadNumber("kgv_sideW");
    if (w) setSideW(w);
    setMode(currentMode());
    // Nhúng trong LawVN V5.5 (?embed=1&theme=light|dark): theo đúng theme của app, không có toggle riêng
    const q = new URLSearchParams(window.location.search);
    setEmbed(q.get("embed") === "1");
    const t = q.get("theme");
    if (t === "light" || t === "dark") setTheme(t);
    else {
      try { if (localStorage.getItem("kg-theme") === "light") setTheme("light"); }
      catch { /* Storage may be unavailable; use the default. */ }
    }
    const onMsg = (e: MessageEvent) => {
      const d = e.data as { type?: string; theme?: string } | null;
      if (d?.type === "lawvn-theme" && (d.theme === "light" || d.theme === "dark")) setTheme(d.theme);
    };
    window.addEventListener("message", onMsg);
    return () => window.removeEventListener("message", onMsg);
  }, []);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try { localStorage.setItem("kg-theme", next); }
    catch { /* Keep the current session's choice. */ }
  };

  /* /graph?doc_id=… : đồ thị của một tài liệu tải lên thay cho truy vấn */
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("doc_id");
    if (!id) return;
    setDocId(id);
    apiFetch("/api/uploads")
      .then((r) => (r.ok ? r.json() : []))
      .then((rows: { doc_id?: string; filename?: string; status?: string }[]) => {
        const hit = rows.find((u) => u.doc_id === id);
        if (hit) setDocInfo({ filename: hit.filename || id, status: hit.status || "" });
      })
      .catch((e) => console.error(e));
  }, []);

  /* ── fetch ──────────────────────────────────────────────────────────────── */
  const fetchGraph = useCallback(async (q: string, signal: AbortSignal) => {
    setLoading(true);
    setLoadError(false);
    try {
      const url = docId
        ? `/api/graph?doc_id=${encodeURIComponent(docId)}&uploads=1&top_k=150&mode=law`
        : `/api/graph?query=${encodeURIComponent(q)}&top_k=150&mode=${currentMode()}`;
      const res = await apiFetch(url, { signal });
      if (!res.ok) throw new Error(`Graph HTTP ${res.status}`);
      const data = await res.json();
      if (!Array.isArray(data?.nodes) || !Array.isArray(data?.edges)) throw new Error("Invalid graph response");
      if (signal.aborted) return;
      setRaw({ nodes: data.nodes, edges: data.edges });
      setHiddenNodeTypes(new Set()); setHiddenEdgeTypes(new Set());
      setFilterTriplet(null); setHighlight(null); setFocusId(null); setSelected(null);
      setCameraTarget(null);
    } catch (e) {
      if (!signal.aborted) { setLoadError(true); console.error(e); }
    } finally { if (!signal.aborted) setLoading(false); }
  }, [docId]);

  useEffect(() => {
    if (!d3Ready) return;
    const controller = new AbortController();
    void fetchGraph(request.query, controller.signal);
    return () => controller.abort();
  }, [d3Ready, request, fetchGraph]);

  /* ── derived data ───────────────────────────────────────────────────────── */
  const ontology = useMemo(() => deriveOntology(raw), [raw]);
  const ontoPos = useMemo(() => ontoPositions(ontology.types), [ontology.types]);
  const typeCounts = useMemo(() => {
    const c: Record<string, number> = {};
    raw.nodes.forEach((n) => { c[n.type] = (c[n.type] || 0) + 1; });
    return c;
  }, [raw.nodes]);
  const view = useMemo(
    () => buildView(raw, ontology, { hiddenNodeTypes, hiddenEdgeTypes, filterTriplet, focusId }),
    [raw, ontology, hiddenNodeTypes, hiddenEdgeTypes, filterTriplet, focusId],
  );
  const lookupHits = useMemo(() => lookupNodes(raw.nodes, lookup, lookupType), [raw.nodes, lookup, lookupType]);
  const nodeLabels = useMemo(() => new Map(raw.nodes.map((n) => [n.id, n.label])), [raw.nodes]);
  const adjacent = useMemo(() => selected
    ? raw.edges.filter((e) => sid(e) === selected.id || tid(e) === selected.id)
    : [], [raw.edges, selected]);

  /* ── main graph ─────────────────────────────────────────────────────────── */
  useEffect(() => {
    if (!d3Ready || !svgRef.current) return;
    const fg = drawForceGraph(svgRef.current, view, {
      groupBy, ontology, initialFit: fittedData.current !== raw, onFitted: () => { fittedData.current = raw; }, tooltip: tooltipRef.current,
      onNodeClick: (d) => { setSelected(d); setPanel("detail"); },
      onNeighbors: (d) => {
        if (view.edges.some((e) => sid(e) === d.id || tid(e) === d.id)) {
          setFocusId(d.id); setCameraTarget({ id: d.id });
        }
      },
      onClear: () => { setSelected(null); setFocusId(null); },
    });
    graphRef.current = fg;
    return () => fg?.stop();
  }, [view, raw, ontology, groupBy, d3Ready]);

  // Draw first, then reapply presentation state without restarting the simulation.
  useEffect(() => {
    graphRef.current?.updateHighlight(highlight, selected?.id ?? null);
  }, [highlight, selected, view, groupBy, d3Ready]);
  useEffect(() => {
    if (cameraTarget) graphRef.current?.focus(cameraTarget.id);
  }, [cameraTarget]);

  /* ── actions ────────────────────────────────────────────────────────────── */
  const activeFilter = !!(hiddenNodeTypes.size || hiddenEdgeTypes.size || filterTriplet || highlight || focusId);
  const resetAll = () => {
    setHiddenNodeTypes(new Set()); setHiddenEdgeTypes(new Set());
    setFilterTriplet(null); setHighlight(null); setFocusId(null);
  };
  const toggleNodeType = (t: string) => setHiddenNodeTypes((prev) => toggled(prev, t));
  const toggleEdgeType = (t: string) => setHiddenEdgeTypes((prev) => toggled(prev, t));
  const togglePanel = (p: Panel) => setPanel((cur) => (cur === p ? null : p));
  const focusNode = focusId ? raw.nodes.find((n) => n.id === focusId) : null;
  const lawDomain = mode === "law" || STATIC_DEMO;
  const failed = loadError || scriptError;
  const status = failed ? "Không thể truy xuất dữ liệu"
    : loading ? "Đang tải đồ thị" : !view.nodes.length ? "Không tìm thấy node" : null;

  return (
    <>
      <Script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"
        strategy="afterInteractive" onReady={() => setD3Ready(true)} onError={() => setScriptError(true)} />

      <div className="kg kgv-shell" data-theme={theme} data-error={failed} data-embed={embed ? "1" : undefined}>
        <header className="kgv-topbar">
          {!embed && <Link href="/" className="kgv-back">← Chat</Link>}
          {!embed && <h1 className="kgv-title">Đồ thị tri thức</h1>}
          <label className="kgv-domain">Lĩnh vực <select>
            {lawDomain ? <option value="law">Lao động</option> : <option value="pv">Phỏng vấn</option>}
          </select></label>
          {!loading && !failed && <span className="kgv-counts">
            <b>{view.nodes.length}</b>/{raw.nodes.length} nodes · <b>{view.edges.length}</b>/{raw.edges.length} edges
          </span>}
          {STATIC_DEMO && <span className="kgv-demo">Dữ liệu demo (bản chụp)</span>}
          {!embed && <button type="button" className="kgv-control" onClick={toggleTheme}>
            {theme === "dark" ? "Giao diện sáng" : "Giao diện tối"}
          </button>}
        </header>

        {docId && (
          <div className="kgv-statbar kgv-doc-banner">
            Đang xem tài liệu tải lên: <b>{docInfo?.filename || docId}</b>
            {docInfo?.status ? ` — ${DOC_STATUS[docInfo.status] ?? docInfo.status}` : ""}
            {/* thẻ a thường: tải lại trang để bỏ hẳn doc_id (Link giữ nguyên state) */}
            <a href="/graph" className="kgv-back">Bỏ lọc</a>
          </div>
        )}

        {activeFilter && (
          <FilterChips
            filterTriplet={filterTriplet} highlight={highlight}
            hiddenNodeTypes={hiddenNodeTypes} hiddenEdgeTypes={hiddenEdgeTypes}
            focusLabel={focusId ? (focusNode?.label ?? "") : null}
            onClearFilter={() => setFilterTriplet(null)} onClearHighlight={() => setHighlight(null)}
            onToggleNodeType={toggleNodeType} onToggleEdgeType={toggleEdgeType}
            onClearFocus={() => setFocusId(null)} />
        )}

        <div className="kgv-body">
          <div className="kgv-canvas-wrap">
            {status && <div className="kgv-loading" role="status">{status}</div>}
            <svg ref={svgRef} className="kgv-svg" aria-label="Canvas đồ thị tri thức" />
            <div ref={tooltipRef} className="kgv-tooltip" hidden />

            <GraphToolbar
              activeFilter={activeFilter} groupBy={groupBy}
              onZoom={(k) => graphRef.current?.zoomBy(k)}
              onFit={() => graphRef.current?.fit()}
              onReset={resetAll} onGroupBy={setGroupBy}
              onSearch={(value) => { setLookup(value); setLookupType(""); setPanel("filter"); }} />
          </div>

          {panel && (<>
            <div className="kgv-side-resize" title="Kéo để đổi chiều rộng"
              onPointerDown={(e) => {
                const w0 = e.currentTarget.nextElementSibling?.getBoundingClientRect().width ?? 300;
                let w = w0;
                startDrag(e, (dx) => {
                  w = Math.max(225, Math.min(window.innerWidth * 0.42, w0 - dx));
                  setSideW(w);
                }, () => saveNumber("kgv_sideW", w));
              }} />
            <aside id="kg-inspector" className="kgv-side" aria-label="Inspector" style={{ width: sideW }}>
              <div className="kgv-inspector-head">
                <h2 className="kgv-side-title">Inspector</h2>
                <div className="kgv-role" role="group" aria-label="Góc nhìn inspector">
                  {(["Admin", "Developer"] as const).map((r) => (
                    <button type="button" className="kgv-control" aria-pressed={role === r}
                      key={r} onClick={() => setRole(r)}>{r}</button>
                  ))}
                </div>
                <button type="button" className="kgv-control" aria-label="Thu gọn inspector"
                  onClick={() => setPanel(null)}>×</button>
              </div>
              {panel === "onto" && (
                <RelationshipMap
                  ontology={ontology} positions={ontoPos} typeCounts={typeCounts}
                  hiddenNodeTypes={hiddenNodeTypes} hiddenEdgeTypes={hiddenEdgeTypes}
                  filterTriplet={filterTriplet} highlight={highlight} activeFilter={activeFilter}
                  panelWidth={sideW}
                  onHighlight={setHighlight}
                  onFilter={(t) => { setFilterTriplet(t); setHighlight(null); }}
                  onToggleNodeType={toggleNodeType} onToggleEdgeType={toggleEdgeType}
                  onReset={resetAll} />
              )}
              {panel === "detail" && (selected ? (
                <DetailPanel selected={selected} role={role} adjacent={adjacent} nodeLabels={nodeLabels}
                  reviewStatus={selected.doc_id === docId && docInfo?.status
                    ? DOC_STATUS[docInfo.status] ?? docInfo.status : undefined}
                  focused={focusId === selected.id} onToggleFocus={() => {
                    setFocusId(focusId === selected.id ? null : selected.id);
                    if (focusId !== selected.id) setCameraTarget({ id: selected.id });
                  }} />
              ) : <Overview types={lawDomain ? undefined : ontology.types} counts={failed || loading ? null : typeCounts}
                hidden={hiddenNodeTypes} onToggleType={toggleNodeType} />)}
              {panel === "filter" && (
                <LookupPanel types={ontology.types}
                  query={lookup} onQuery={setLookup} type={lookupType} onType={setLookupType}
                  hits={lookupHits} status={failed || loading ? status : null}
                  onCorpusSearch={!docId && !scriptError ? (query) => setRequest({ query }) : undefined}
                  onPick={(n) => {
                    if (!view.nodes.some((visible) => visible.id === n.id)) resetAll();
                    setSelected(n); setPanel("detail"); setCameraTarget({ id: n.id });
                  }} />
              )}
              {panel === "help" && <HelpPanel relations={ontology.edges} />}
            </aside>
          </>)}

          <nav className="kgv-tabs" aria-label="Chế độ inspector">
            {([["detail", "Chi tiết"], ["onto", "Quan hệ"], ["filter", "Tra cứu"], ["help", "Hướng dẫn"]] as const)
              .map(([id, label]) => <button type="button" key={id} aria-pressed={panel === id}
                onClick={() => togglePanel(id)}>{label}</button>)}
          </nav>
        </div>
      </div>
    </>
  );
}
