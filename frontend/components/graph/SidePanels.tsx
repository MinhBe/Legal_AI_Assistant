/* Nội dung các tab bên phải ngoài bản đồ: Chi tiết, Bộ lọc, Tương tác. */
import {
  arrowEdge, dashedEdge, EDGE_COLOR, edgeLabel, type GEdge, type GNode, type InspectorRole,
  LAW_TYPES, type OntoEdge, sid, tid, TYPE_COLOR, typeLabel,
} from "@/lib/graph/model";

const missing = "chưa có dữ liệu";
const show = (value: string | number | undefined) => value == null || value === "" ? missing : value;

function EdgeKey({ type }: { type: string }) {
  return <span aria-hidden="true" className="kgv-leg-line" style={{
    color: EDGE_COLOR[type], borderTopStyle: dashedEdge(type) ? "dashed" : "solid",
  }}>{arrowEdge(type) ? "›" : null}</span>;
}

export function Overview({ types = LAW_TYPES, counts, hidden, onToggleType }: {
  types?: string[]; counts: Record<string, number> | null;
  hidden: Set<string>; onToggleType: (type: string) => void;
}) {
  const relations = types === LAW_TYPES
    ? ["contains", "references", "reworded", "replaces", "sibling"]
    : ["contains", "sibling", "in_layer", "tagged"];
  return (
    <>
      <h3 className="kgv-ctx-heading">Tổng quan</h3>
      <p className="kgv-side-empty">Chọn một node để xem chi tiết hoặc bật/tắt từng loại bên dưới.</p>
      <h4 className="kgv-side-title">Loại node</h4>
      <div className="kgv-legend-rows">
        {types.map((type) => (
          <button key={type} type="button" className="kgv-legend-row kgv-control"
            aria-pressed={!hidden.has(type)} disabled={!counts?.[type]} onClick={() => onToggleType(type)}>
            <span className="kgv-hit-dot" style={{ background: TYPE_COLOR[type] }} />
            {typeLabel(type)} {counts && <span className="kgv-leg-count">{counts[type] ?? 0}</span>}
          </button>
        ))}
      </div>
      <h4 className="kgv-side-title">Quan hệ</h4>
      <ul className="kgv-legend-rows">
        {relations.map((type) => (
          <li key={type} className="kgv-legend-row"><EdgeKey type={type} />
            {type === "reworded" ? "sửa đổi" : edgeLabel(type)}</li>
        ))}
      </ul>
    </>
  );
}

export function DetailPanel({ selected, role, adjacent, nodeLabels, reviewStatus, focused, onToggleFocus }: {
  selected: GNode; role: InspectorRole; adjacent: GEdge[]; nodeLabels: ReadonlyMap<string, string>;
  reviewStatus?: string; focused: boolean; onToggleFocus: () => void;
}) {
  const source = selected.source || selected.doc_name || selected.doc_id;
  const fields: [string, string | number | undefined][] = role === "Admin" ? [
    ["Trạng thái duyệt", reviewStatus || selected.review_status], ["Nguồn", source],
    ["Phiên bản", selected.version], ["Lỗi metadata", selected.metadata_errors?.join(", ")],
    ["Người chịu trách nhiệm", selected.owner], ["Lịch sử", selected.history],
  ] : [
    ["trace_id", selected.trace_id], ["doc_id", selected.doc_id], ["node_id", selected.id],
    ["score", selected.score || undefined], ["rank", selected.rank], ["timestamp", selected.timestamp],
    ["Phiên bản index", selected.index_version], ["Phiên bản model", selected.model_version],
    ["Phiên bản prompt", selected.prompt_version], ["Điểm raw", selected.raw_score],
    ["Điểm reranked", selected.reranked_score],
  ];
  return (
    <>
      <h3 className="kgv-ctx-heading">{selected.heading || selected.label}</h3>
      <div className="kgv-ctx-badges">
        <span className="kgv-ctx-badge" style={{ borderColor: TYPE_COLOR[selected.type] }}>
          {typeLabel(selected.type)}
        </span>
        {role === "Developer" && <span className="kgv-ctx-badge">Nguồn: {show(source)}</span>}
      </div>
      <dl className="kgv-fields">
        {fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{show(value)}</dd></div>)}
        <div><dt>Hiệu lực</dt><dd>{selected.effective_from || selected.effective_to
          ? `Từ: ${show(selected.effective_from)} · Đến: ${show(selected.effective_to)}` : missing}</dd></div>
      </dl>
      <h4 className="kgv-side-title">Quan hệ kề</h4>
      {adjacent.length ? <ul className="kgv-legend-rows kgv-adjacent">
        {adjacent.map((e, index) => {
          const outgoing = sid(e) === selected.id, id = outgoing ? tid(e) : sid(e);
          return <li className="kgv-legend-row" key={index}>
            <EdgeKey type={e.type} /><span>{outgoing ? "→" : "←"} {edgeLabel(e.type)} · {nodeLabels.get(id) ?? id}</span>
          </li>;
        })}
      </ul> : <p className="kgv-side-empty">{missing}</p>}
      <button className="kgv-ctx-focus-btn" aria-pressed={focused}
        disabled={!adjacent.length && !focused} onClick={onToggleFocus}>
        {focused ? "Bỏ lọc láng giềng" : "Mở láng giềng"}
      </button>
      <div className="kgv-ctx-text">{selected.text || missing}</div>
    </>
  );
}

export function LookupPanel({ types, query, onQuery, type, onType, hits, status, onPick, onCorpusSearch }: {
  types: string[];
  query: string; onQuery: (q: string) => void;
  type: string; onType: (t: string) => void;
  hits: GNode[]; status: string | null;
  onPick: (n: GNode) => void; onCorpusSearch?: (query: string) => void;
}) {
  return (
    <>
      <h3 className="kgv-side-title">Tra cứu trên đồ thị</h3>
      <input className="kgv-side-input" value={query} aria-label="Tìm node"
        onChange={(e) => onQuery(e.target.value)}
        placeholder="Điều, Khoản, từ khóa, mã tài liệu…" />
      <div className="kgv-side-types">
        <button className={type === "" ? "on" : ""} aria-pressed={type === ""} onClick={() => onType("")}>Tất cả</button>
        {types.map((t) => (
          <button key={t} className={type === t ? "on" : ""}
            aria-pressed={type === t} onClick={() => onType(type === t ? "" : t)}>
            {typeLabel(t)}
          </button>
        ))}
      </div>
      <div className="kgv-side-count" role="status">
        {status ?? (query.trim() || type ? (hits.length ? `${hits.length} kết quả` : "Không tìm thấy node")
          : "Nhập từ khóa hoặc chọn loại node.")}
      </div>
      {onCorpusSearch && <button type="button" className="kgv-control" onClick={() => onCorpusSearch(query.trim())}>
        {query.trim() ? "Nạp đồ thị theo truy vấn" : "Nạp lại đồ thị mặc định"}
      </button>}
      <div className="kgv-side-list">
        {!status && hits.map((n) => (
          <button key={n.id} className="kgv-hit" onClick={() => onPick(n)}>
            <span className="kgv-hit-dot" style={{ background: TYPE_COLOR[n.type] }} />
            <span className="kgv-hit-main">
              <span className="kgv-hit-label">{n.label}</span>
              <span className="kgv-hit-sub">{typeLabel(n.type)} · {n.heading || (n.text || "").slice(0, 70)}</span>
            </span>
          </button>
        ))}
      </div>
    </>
  );
}

export function HelpPanel({ relations }: { relations: OntoEdge[] }) {
  return (
    <>
      <div className="kgv-side-title">Tương tác</div>
      <ul className="kgv-help">
        <li>Bấm một <b>type</b> trong Ontology để làm nổi các node cùng loại.</li>
        <li>Bấm một <b>quan hệ</b> để làm nổi triplet của nó.</li>
        <li><b>Chuột phải</b> vào type hoặc quan hệ để lọc cứng, hoặc ẩn nó khỏi đồ thị.</li>
        <li>Bấm một node trên đồ thị để mở <b>Chi tiết</b>, rồi xem ngữ cảnh lân cận.</li>
        <li>Dùng <b>↺</b> trên thanh công cụ để bỏ mọi bộ lọc.</li>
        <li><b>Nhóm theo</b> đổi cách sắp xếp: theo chương, văn bản hoặc cấp độ.</li>
      </ul>
      <div className="kgv-side-title" style={{ marginTop: 14 }}>Quan hệ</div>
      <div className="kgv-legend-rows">
        {relations.map((oe) => (
          <div key={`${oe.subject}|${oe.predicate}|${oe.object}`} className="kgv-legend-row">
            <EdgeKey type={oe.predicate} />
            <span>{typeLabel(oe.subject)} → {typeLabel(oe.object)}</span>
            <b>{edgeLabel(oe.predicate)}</b>
            <span className="kgv-leg-count">{oe.count}</span>
          </div>
        ))}
      </div>
    </>
  );
}
