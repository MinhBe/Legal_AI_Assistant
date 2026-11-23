"use client";

/* Thanh công cụ nổi trên đồ thị: zoom, đặt lại bộ lọc, nhóm và tra cứu. */
import { useState } from "react";

import type { GroupBy } from "@/lib/graph/model";

type Props = {
  activeFilter: boolean;
  groupBy: GroupBy;
  onZoom: (factor: number) => void;
  onFit: () => void;
  onReset: () => void;
  onGroupBy: (g: GroupBy) => void;
  onSearch: (q: string) => void;
};

export default function GraphToolbar(p: Props) {
  const [input, setInput] = useState("");
  return (
    <div className="kgv-toolbar">
      <button title="Thu nhỏ" onClick={() => p.onZoom(1 / 1.4)}>−</button>
      <button title="Phóng to" onClick={() => p.onZoom(1.4)}>+</button>
      <button title="Vừa khung" onClick={p.onFit}>⤢</button>
      <button title="Đặt lại bộ lọc" onClick={p.onReset} disabled={!p.activeFilter}>↺</button>
      <span className="kgv-tb-sep" />
      <label htmlFor="kg-group">Nhóm theo</label>
      <select id="kg-group" value={p.groupBy} onChange={(e) => p.onGroupBy(e.target.value as GroupBy)}>
        <option value="radial">Chương</option>
        <option value="doc">Văn bản</option>
        <option value="level">Cấp độ</option>
        <option value="organic">Tự nhiên</option>
      </select>
      <form role="search" onSubmit={(e) => { e.preventDefault(); p.onSearch(input.trim()); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)}
          aria-label="Tìm node trên đồ thị" placeholder="Điều, Khoản, mã tài liệu…" />
        <button type="submit" aria-label="Tra cứu" title="Tra cứu">⌕</button>
      </form>
    </div>
  );
}
