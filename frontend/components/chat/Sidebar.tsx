import Link from "next/link";
import { useEffect, useState } from "react";

import { IconDash, IconGraph, IconPlus, IconSearch } from "@/components/chat/icons";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Conversation } from "@/lib/chat/types";
import type { MODE_TEXT } from "@/lib/mode";

/** Shared sidebar content (brand, auth, new chat, quick links, thread list, footer) */
function SidebarContent({
  text,
  convos,
  activeId,
  onNew,
  onOpen,
  onDelete,
  can,
  user,
  unseen,
  logout,
}: {
  text: (typeof MODE_TEXT)["law"];
  convos: Conversation[];
  activeId: string | null;
  onNew: () => void;
  onOpen: (c: Conversation) => void;
  onDelete: (id: string) => void;
  can: (perm: string) => boolean;
  user: { username: string | null; role: string; remaining: number | null };
  unseen: number;
  logout: () => void;
}) {
  const tag = user.role === "dev" ? "DEV" : user.username === "guest1" ? "VIP" : null;
  const canReview = can("review");

  return (
    <>
      <div className="sidebar-brand">
        <div className="sidebar-logo">L</div>
        <div>
          <div className="sidebar-name">{text.brand}</div>
          <div className="sidebar-sub">{text.brandSub}</div>
        </div>
      </div>

      {/* AUTH1: ai đang dùng, và còn bao nhiêu câu trong ngày */}
      <div className="sidebar-auth">
        {user.username ? (
          <>
            <span className="sidebar-auth-who">
              {user.username}
              <span className="sidebar-auth-role">{user.role}</span>
              {tag && <b className={`sidebar-auth-tag ${tag === "VIP" ? "vip" : ""}`}>{tag}</b>}
            </span>
            <button className="sidebar-auth-logout" onClick={logout}>Đăng xuất</button>
          </>
        ) : (
          <Link href="/login" className="sidebar-auth-login">Đăng nhập</Link>
        )}
        {user.remaining !== null && <div className="sidebar-auth-quota">Còn {user.remaining} câu hôm nay</div>}
        {!user.username && <div className="sidebar-auth-banner">Khách vãng lai: lịch sử không được lưu</div>}
      </div>

      <button className="sidebar-new-chat" onClick={onNew}>
        <IconPlus /> <span className="sidebar-new-chat-label">Cuộc trò chuyện mới</span>
      </button>

      <div className="sidebar-quick-links">
        {can("graph") && (
          <Link href="/graph" className="sidebar-quick-btn">
            <IconGraph /> <span>Knowledge Graph</span>
          </Link>
        )}
        {can("review") && (
          <Link href="/dashboard" className="sidebar-quick-btn" data-tour="nav-dashboard">
            <IconDash /> <span>Dashboard</span>
          </Link>
        )}
        {can("review") && (
          <Link href="/tin-moi" className="sidebar-quick-btn">
            <IconSearch /> <span>Tin pháp luật mới</span>
            {unseen > 0 && (
              <span className="sidebar-intel-badge" title={`${unseen} tin ảnh hưởng cao chưa xem`}>
                {unseen}
              </span>
            )}
          </Link>
        )}
        {can("review") && (
          <Link href="/bai-toan" className="sidebar-quick-btn">
            <IconSearch /> <span>Bài toán</span>
          </Link>
        )}
        {(can("upload") || canReview) && (
          <Link href="/bieu-mau" className="sidebar-quick-btn">
            <IconSearch /> <span>Biểu mẫu</span>
          </Link>
        )}
        <Link href="/tinh" className="sidebar-quick-btn">
          <span>Máy tính</span>
        </Link>
        <Link href="/ra-soat-hop-dong" className="sidebar-quick-btn" data-tour="nav-contract">
          <span>Rà soát hợp đồng</span>
        </Link>
        <Link href="/theo-doi" className="sidebar-quick-btn" data-tour="nav-follow">
          <span>Theo dõi luật mới</span>
        </Link>
        <Link href="/soan-thao" className="sidebar-quick-btn">
          <span>Soạn văn bản</span>
        </Link>
        <Link href="/hieu-he-thong" className="sidebar-quick-btn">
          <span>Hiểu hệ thống</span>
        </Link>
      </div>

      <div className="sidebar-label">Gần đây</div>
      <div className="sidebar-thread-list">
        {convos.length === 0 && <div className="sidebar-thread-empty">Chưa có cuộc trò chuyện nào.</div>}
        {convos.map((c) => (
          <div key={c.id} className={`sidebar-thread-item ${c.id === activeId ? "active" : ""}`} title={c.title}>
            <span className="sidebar-thread-title" onClick={() => onOpen(c)}>{c.title}</span>
            <button
              className="sidebar-thread-del"
              title="Xóa cuộc trò chuyện"
              onClick={(e) => { e.stopPropagation(); onDelete(c.id); }}
            >···</button>
          </div>
        ))}
      </div>

      <div className="sidebar-foot">
        {text.source}
      </div>
    </>
  );
}

/** Sidebar đầy đủ — một instance dùng chung cho cả desktop và drawer.
 *  Không unmount khi chuyển rail/drawer nên effect đếm cảnh báo chỉ chạy một lần. */
export function Sidebar({
  text,
  convos,
  activeId,
  onNew,
  onOpen,
  onDelete,
}: {
  text: (typeof MODE_TEXT)["law"];
  convos: Conversation[];
  activeId: string | null;
  onNew: () => void;
  onOpen: (c: Conversation) => void;
  onDelete: (id: string) => void;
}) {
  const { user, can, logout } = useAuth();
  const [unseen, setUnseen] = useState(0);

  useEffect(() => {
    if (!can("review")) return;
    let alive = true;
    apiFetch("/api/intel/alerts")
      .then((res) => (res.ok ? res.json() : null))
      .then((body) => {
        if (!alive) return;
        const seen = localStorage.getItem("intel_seen_at") ?? "";
        const rows: { created_at: string | null }[] = Array.isArray(body?.items) ? body.items : [];
        setUnseen(rows.filter((row) => !seen || (row.created_at ?? "") > seen).length);
      })
      .catch(() => undefined);
    return () => { alive = false; };
  }, [can]);

  return (
    <SidebarContent
      text={text}
      convos={convos}
      activeId={activeId}
      onNew={onNew}
      onOpen={onOpen}
      onDelete={onDelete}
      can={can}
      user={user}
      unseen={unseen}
      logout={logout}
    />
  );
}

/** Nội dung rail thu gọn 72px (desktop): nút mở lại nằm trong AppShell. */
export function SidebarRail({ onNew }: { onNew: () => void }) {
  return (
    <button
      className="sidebar-rail-new-chat"
      onClick={onNew}
      title="Cuộc trò chuyện mới"
      aria-label="Cuộc trò chuyện mới"
      type="button"
    >
      <IconPlus />
    </button>
  );
}
