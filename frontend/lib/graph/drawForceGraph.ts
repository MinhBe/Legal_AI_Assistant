/* Vẽ đồ thị chính bằng d3 (nạp từ CDN, không có kiểu nên dùng any).

   Bố cục theo demo yFiles: chỉ hub (Văn bản, Chương) tham gia mô phỏng lực,
   mọi node khác xếp nan quạt quanh cha với bán kính đủ cho cả cây con. */
import {
  arrowEdge, dashedEdge, EDGE_COLOR, edgeMatches, type GEdge, type GNode, type GraphData,
  type GroupBy, HUB_TYPES, matchSet, NODE_R, type Ontology, sid, tid, type Triplet,
  TYPE_COLOR, TYPE_LABEL, TYPE_RANK,
} from "@/lib/graph/model";

declare global { interface Window { d3: any } }

export type ForceGraph = {
  updateHighlight: (trace: Triplet | null, selectedId: string | null) => void;
  focus: (id: string) => void;
  zoomBy: (factor: number) => void;
  fit: () => void;
  stop: () => void;
};

const spoke = (e: GEdge) => e.type === "contains" || e.type === "sibling";
const restingEdgeOpacity = (_e: GEdge) => 0.17; // spec KG 23/11: cạnh thường mờ .16–.17

export function drawForceGraph(
  svgEl: SVGSVGElement,
  view: GraphData,
  opts: {
    groupBy: GroupBy; ontology: Ontology; initialFit: boolean; onFitted?: () => void; tooltip: HTMLDivElement | null;
    onNodeClick: (n: GNode) => void; onNeighbors: (n: GNode) => void; onClear: () => void;
  },
): ForceGraph | null {
  const { groupBy, ontology, initialFit, onFitted, tooltip, onNodeClick, onNeighbors, onClear } = opts;
  const d3 = window.d3;
  const svg = d3.select(svgEl);
  svg.interrupt().on(".zoom", null).on("click.kg", null).selectAll("*").remove();
  if (tooltip) tooltip.hidden = true;
  if (initialFit) svg.property("__zoom", window.d3.zoomIdentity);

  const nodes: GNode[] = view.nodes;
  const edges: GEdge[] = view.edges;
  if (!nodes.length) return null;

  const W = svgEl.clientWidth || 900;
  const H = svgEl.clientHeight || 600;
  const CX = W / 2, CY = H / 2;

  const byId = new Map(nodes.map((n) => [n.id, n]));
  const deg: Record<string, number> = {};
  edges.forEach((e) => { deg[sid(e)] = (deg[sid(e)] || 0) + 1; deg[tid(e)] = (deg[tid(e)] || 0) + 1; });
  nodes.forEach((n) => { n.degree = deg[n.id] || 0; });

  const radius = (n: GNode) =>
    HUB_TYPES.has(n.type) ? (NODE_R[n.type] || 8) + Math.log1p(n.degree || 0) * 1.3
                          : (NODE_R[n.type] || 3);
  const color = (n: GNode) => TYPE_COLOR[n.type] || "var(--kg-muted)";
  const neighbors = new Map(nodes.map((n) => [n.id, new Set([n.id])]));
  edges.forEach((e) => { neighbors.get(sid(e))?.add(tid(e)); neighbors.get(tid(e))?.add(sid(e)); });

  /* star substructure: who fans out around whom, by containment */
  const parentOf = new Map<string, string>();
  const kidsOf = new Map<string, GNode[]>();
  edges.forEach((e) => {
    if (e.type !== "contains") return;
    const p = byId.get(sid(e)), c = byId.get(tid(e));
    if (!p || !c) return;
    parentOf.set(c.id, p.id);
    (kidsOf.get(p.id) || kidsOf.set(p.id, []).get(p.id)!).push(c);
  });

  const radialMode = groupBy === "radial" || groupBy === "doc";
  // only nodes that are not fanned out around a parent take part in the simulation
  let simNodes = radialMode
    ? nodes.filter((n) => HUB_TYPES.has(n.type) || !parentOf.has(n.id))
    : nodes;

  /* A node linked only to fanned nodes (the interview graph's topics and layers)
     has no edge inside the simulation, so nothing holds it and it drifts alone.
     Take it out and park it at the centre of the nodes it links instead. */
  const anchors = new Map<string, GNode[]>();
  if (radialMode) {
    const inSim = new Set(simNodes.map((n) => n.id));
    const linked = new Set<string>();
    edges.forEach((e) => {
      if (inSim.has(sid(e)) && inSim.has(tid(e))) { linked.add(sid(e)); linked.add(tid(e)); }
    });
    simNodes.forEach((n) => {
      if (HUB_TYPES.has(n.type) || linked.has(n.id)) return;
      const nb = edges
        .map((e) => (sid(e) === n.id ? byId.get(tid(e)) : tid(e) === n.id ? byId.get(sid(e)) : undefined))
        .filter((x): x is GNode => !!x);
      if (nb.length) anchors.set(n.id, nb);
    });
    simNodes = simNodes.filter((n) => !anchors.has(n.id));
  }
  const placeAnchors = () => {
    let i = 0;
    anchors.forEach((nb, id) => {
      const n = byId.get(id)!;
      // small fixed offset so nodes sharing the same neighbours do not stack
      const a = (i++ * 2.4) % (2 * Math.PI);
      n.x = nb.reduce((s, k) => s + (k.x ?? CX), 0) / nb.length + 14 * Math.cos(a);
      n.y = nb.reduce((s, k) => s + (k.y ?? CY), 0) / nb.length + 14 * Math.sin(a);
    });
  };
  const simIds = new Set(simNodes.map((n) => n.id));
  const simEdges = edges.filter((e) => simIds.has(sid(e)) && simIds.has(tid(e)));

  const g = svg.append("g").attr("transform", d3.zoomTransform(svgEl));
  const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let autoFitPending = initialFit;
  let follow: GNode | undefined;
  const takeCamera = () => { autoFitPending = false; follow = undefined; };
  const zoom = d3.zoom().scaleExtent([0.05, 8]).duration(reducedMotion() ? 0 : 250)
    .on("start", (ev: any) => { if (ev.sourceEvent) takeCamera(); })
    .on("zoom", (ev: any) => g.attr("transform", ev.transform));
  svg.call(zoom).on("click.kg", onClear);

  const defs = svg.append("defs");
  Object.entries(EDGE_COLOR).filter(([t]) => arrowEdge(t)).forEach(([t, c]) => {
    for (const hub of [false, true]) {
      defs.append("marker").attr("id", `ar-${t}-${hub ? "hub" : "leaf"}`)
        .attr("markerUnits", "userSpaceOnUse").attr("markerWidth", 7).attr("markerHeight", 7)
        .attr("refX", hub ? 37 : 13).attr("refY", 3.5).attr("orient", "auto")
        .append("path").attr("d", "M0,0 L0,7 L7,3.5 z").attr("fill", c);
    }
  });

  const link = g.append("g").attr("fill", "none")
    .selectAll("path").data(edges).enter().append("path")
    .attr("pointer-events", "none")
    .attr("stroke", (e: GEdge) => EDGE_COLOR[e.type] || "var(--kg-muted)")
    .attr("stroke-width", (e: GEdge) => (spoke(e) ? 0.7 : 1.25))
    .attr("stroke-dasharray", (e: GEdge) => dashedEdge(e.type) ? "5,4" : null)
    .attr("opacity", restingEdgeOpacity)
    .attr("marker-end", (e: GEdge) => arrowEdge(e.type)
      ? `url(#ar-${e.type}-${HUB_TYPES.has(byId.get(tid(e))!.type) ? "hub" : "leaf"})` : null);

  const ranks = [...new Set(nodes.map((n) => TYPE_RANK[n.type] ?? 9))].sort((a, b) => a - b);
  const tierY = (d: GNode) => H * ((ranks.indexOf(TYPE_RANK[d.type] ?? 9) + 1) / (ranks.length + 1));

  // assigned below; the drag handlers only run once it exists
  let sim: any;
  const node = g.append("g").selectAll("g").data(nodes).enter().append("g")
    .attr("cursor", "pointer")
    .on("click", (ev: MouseEvent, d: GNode) => { ev.stopPropagation(); onNodeClick(d); })
    .on("dblclick", (ev: MouseEvent, d: GNode) => { ev.stopPropagation(); onNeighbors(d); })
    .call(d3.drag()
      .on("start", (ev: any, d: GNode) => { if (!ev.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
      .on("drag", (ev: any, d: GNode) => { d.fx = ev.x; d.fy = ev.y; })
      .on("end", (ev: any, d: GNode) => {
        if (!ev.active) sim.alphaTarget(0);
        d.fx = null;
        d.fy = groupBy === "level" ? tierY(d) : null;   // keep the tier after a drag
      }));

  const halo = node.append("circle").attr("r", (d: GNode) => radius(d) + 2)
    .attr("fill", "none").attr("stroke", "var(--kg-accent-strong)").attr("stroke-width", 2.5)
    .attr("vector-effect", "non-scaling-stroke").attr("pointer-events", "none").attr("opacity", 0);
  node.append("circle").attr("r", radius)
    .attr("fill", (d: GNode) => `color-mix(in srgb, var(--kg-panel) 85%, ${color(d)})`)
    .attr("vector-effect", "non-scaling-stroke")
    .attr("stroke", color).attr("stroke-width", (d: GNode) => HUB_TYPES.has(d.type) ? 1.8 : 1);

  let hovered: string | null = null;
  let selected: string | null = null;
  let trace: Triplet | null = null;
  let tracedNodes = new Set<string>();
  const paint = () => {
    const nearHover = hovered ? neighbors.get(hovered) : undefined;
    const nearSelected = selected ? neighbors.get(selected) : undefined;
    node.attr("opacity", (d: GNode) => {
      if (nearHover?.has(d.id) || nearSelected?.has(d.id) || (trace && tracedNodes.has(d.id))) return 1;
      return nearHover || nearSelected || trace ? 0.2 : 1;
    });
    halo.attr("opacity", (d: GNode) => d.id === selected ? 1 : d.id === hovered ? 0.65 : 0);
    // cạnh đang truy vết/chọn lấy màu accent của theme; còn lại giữ màu xám
    const accent = getComputedStyle(svgEl).getPropertyValue("--kg-accent-strong").trim() || "#367658";
    const traced = (e: GEdge) => { const a = sid(e), b = tid(e);
      return a === selected || b === selected || !!(trace && edgeMatches(ontology, e, trace)); };
    link.attr("stroke", (e: GEdge) => traced(e) ? accent : (EDGE_COLOR[e.type] || "#8A8A91"));
    link.attr("opacity", (e: GEdge) => {
      const a = sid(e), b = tid(e);
      if (traced(e)) return 0.92;
      if (a === hovered || b === hovered) return 0.85;
      return nearHover || nearSelected || trace ? 0.05 : restingEdgeOpacity(e);
    });
  };
  const moveTooltip = (ev: PointerEvent) => {
    if (!tooltip || tooltip.hidden) return;
    const [x, y] = d3.pointer(ev, svgEl);
    tooltip.style.left = `${Math.max(0, Math.min(x + 12, svgEl.clientWidth - tooltip.offsetWidth - 4))}px`;
    tooltip.style.top = `${Math.max(0, Math.min(y + 12, svgEl.clientHeight - tooltip.offsetHeight - 4))}px`;
  };
  node.on("pointerenter", (ev: PointerEvent, d: GNode) => {
    if (ev.pointerType === "touch") return;
    hovered = d.id;
    if (tooltip) {
      tooltip.textContent = `${TYPE_LABEL[d.type] || d.type} · ${d.heading || d.label}`;
      tooltip.hidden = false;
      moveTooltip(ev);
    }
    paint();
  }).on("pointermove", moveTooltip).on("pointerleave", () => {
    if (tooltip) tooltip.hidden = true;
    hovered = null;
    paint();
  });

  /* labels only on hubs — unlabelled satellites are what keeps the demo legible */
  const fewArticles = nodes.filter((n) => n.type === "article").length <= 60;
  node.filter((d: GNode) => HUB_TYPES.has(d.type) || (d.type === "article" && fewArticles))
    .append("text")
    .attr("dy", "0.35em").attr("x", (d: GNode) => radius(d) + 5)
    .attr("font-size", (d: GNode) => (d.type === "document" ? "12px" : d.type === "chapter" ? "10px" : "9px"))
    .attr("font-weight", (d: GNode) => (HUB_TYPES.has(d.type) ? "700" : "500"))
    .attr("fill", "var(--kg-text)").attr("pointer-events", "none")
    .attr("paint-order", "stroke").attr("stroke", "var(--kg-bg)").attr("stroke-width", 3)
    .text((d: GNode) => {
      const s = d.type === "chapter" ? (d.heading || d.label) : d.label;
      return s.length > 26 ? s.slice(0, 26) + "…" : s;
    });

  nodes.forEach((n) => { n.fx = null; n.fy = null; });
  if (groupBy === "level") nodes.forEach((n) => { n.fy = tierY(n); });

  /* children the simulation does not place itself — these form the fan */
  const fanOf = (n: GNode) => (kidsOf.get(n.id) || []).filter((k) => !simIds.has(k.id));

  /* Radius a node needs so its whole subtree fits on an arc without overlap:
     every child claims arc length for its own fan, so nesting stays clean. */
  const SPREAD = Math.PI * 1.6;
  const rMemo = new Map<string, number>();
  const fanRadius = (n: GNode): number => {
    const hit = rMemo.get(n.id);
    if (hit !== undefined) return hit;
    const fan = radialMode ? fanOf(n) : [];
    let r = radius(n);
    if (fan.length) {
      rMemo.set(n.id, r);   // guard against a cycle in malformed data
      const need = fan.reduce((s, k) => s + 2 * (fanRadius(k) + 3), 0);
      r = Math.max(radius(n) + 14, need / SPREAD);
    }
    rMemo.set(n.id, r);
    return r;
  };

  sim = d3.forceSimulation(simNodes)
    .force("link", d3.forceLink(simEdges).id((d: GNode) => d.id)
      .distance((e: GEdge) => (e.type === "contains" ? 110 : 150))
      .strength(groupBy === "level" ? 0.15 : 0.6))
    .force("charge", d3.forceManyBody().strength(-260).distanceMax(900))
    .force("collide", d3.forceCollide((d: GNode) => fanRadius(d) + 10));

  if (groupBy === "doc") {
    const docs = [...new Set(simNodes.map((n) => n.doc_id))].sort();
    const cx = (d: GNode) => W * ((docs.indexOf(d.doc_id) + 1) / (docs.length + 1));
    sim.force("x", d3.forceX(cx).strength(0.5)).force("y", d3.forceY(CY).strength(0.05));
  } else if (groupBy === "level") {
    sim.force("x", d3.forceX(CX).strength(0.02));
  } else {
    // real gravity: forceCenter only recentres, it never stops hubs drifting apart
    sim.force("x", d3.forceX(CX).strength(0.08))
       .force("y", d3.forceY(CY).strength(0.08));
  }

  /* fan each hub's children around it, then their own children, recursively */
  const layoutFans = () => {
    const done = new Set<string>();
    const place = (p: GNode) => {
      const fan = fanOf(p).filter((k) => !done.has(k.id));
      if (!fan.length) return;
      const R = fanRadius(p);
      // spread away from the graph centre so spokes do not cross the hub
      const base = Math.atan2((p.y ?? CY) - CY, (p.x ?? CX) - CX);
      fan.forEach((k, i) => {
        done.add(k.id);
        const a = base + ((i + 0.5) / fan.length - 0.5) * Math.PI * 1.6;
        k.x = (p.x ?? CX) + R * Math.cos(a);
        k.y = (p.y ?? CY) + R * Math.sin(a);
        place(k);
      });
    };
    simNodes.forEach(place);
  };

  const edgePath = (e: GEdge) => {
    // Only simulation links have their endpoints replaced with node objects by d3.
    const s = byId.get(sid(e))!, t = byId.get(tid(e))!;
    const sx = s.x ?? 0, sy = s.y ?? 0, tx = t.x ?? 0, ty = t.y ?? 0;
    if (spoke(e)) return `M${sx},${sy}L${tx},${ty}`;
    // bundle long cross-links by bending them toward the centre
    const mx = (sx + tx) / 2, my = (sy + ty) / 2;
    return `M${sx},${sy}Q${mx + (CX - mx) * 0.4},${my + (CY - my) * 0.4} ${tx},${ty}`;
  };

  const moveCamera = (duration: number) => {
    svg.interrupt();
    return reducedMotion() ? svg : svg.transition().duration(duration);
  };
  const centerNode = (n: GNode) => {
    if (n.x == null || n.y == null) return;
    const k = Math.max(d3.zoomTransform(svgEl).k, 0.8);
    const t = d3.zoomIdentity.translate(svgEl.clientWidth / 2, svgEl.clientHeight / 2)
      .scale(k).translate(-n.x, -n.y);
    svg.call(zoom.transform, t);
  };
  let ticks = 0;
  let running = true;
  sim.on("tick", () => {
    if (radialMode) { layoutFans(); placeAnchors(); }
    link.attr("d", edgePath);
    node.attr("transform", (d: GNode) => `translate(${d.x ?? 0},${d.y ?? 0})`);
    if (follow) centerNode(follow);
    // fit khi bố cục vừa toả ra và một lần nữa khi đã ổn định, trừ khi người dùng đã tự kéo/zoom
    if (++ticks === 30 && autoFitPending) {
      const t = fitTransform(svgEl, g.node());
      if (t) { svg.call(zoom.transform, t); onFitted?.(); }
    }
  }).on("end", () => {
    running = false; follow = undefined;
    if (autoFitPending) {
      autoFitPending = false;
      const t = fitTransform(svgEl, g.node());
      if (t) { moveCamera(350).call(zoom.transform, t); onFitted?.(); }
    }
  });

  return {
    updateHighlight: (highlight, selectedId) => {
      selected = selectedId;
      trace = highlight;
      tracedNodes = trace ? matchSet(ontology, trace, nodes, edges).keepN : new Set();
      paint();
    },
    focus: (id) => {
      const n = byId.get(id);
      if (!n) return;
      takeCamera();
      svg.interrupt();
      if (running) follow = n;
      centerNode(n);
    },
    zoomBy: (factor) => { takeCamera(); moveCamera(220).call(zoom.scaleBy, factor); },
    fit: () => {
      takeCamera();
      const t = fitTransform(svgEl, g.node());
      if (t) moveCamera(350).call(zoom.transform, t);
    },
    stop: () => { sim.stop(); svg.interrupt(); },
  };
}

/* zoom transform that fits everything inside `g` into the svg, or null when empty */
function fitTransform(svgEl: SVGSVGElement, g: SVGGElement | null) {
  if (!g) return null;
  const b = g.getBBox();
  if (!b.width || !b.height) return null;
  const k = Math.max(0.05, Math.min(8, Math.min(svgEl.clientWidth / b.width, svgEl.clientHeight / b.height) * 0.9));
  const tx = svgEl.clientWidth / 2 - k * (b.x + b.width / 2);
  const ty = svgEl.clientHeight / 2 - k * (b.y + b.height / 2);
  return window.d3.zoomIdentity.translate(tx, ty).scale(k);
}
