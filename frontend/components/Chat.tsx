"use client";

/* Khung chat: lắp thanh bên, danh sách tin nhắn và ô nhập. Logic hội thoại nằm
   ở lib/chat/useChat.ts. Giờ dùng AppShell cho khung chung. */
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import AppShell, { type ShellContextValue } from "@/components/AppShell";
import Composer from "@/components/chat/Composer";
import { IconGraph, IconMenu, IconMoon, IconSun } from "@/components/chat/icons";
import MessageList from "@/components/chat/MessageList";
import { emit } from "@/components/help/Coach";
import HelpMenu from "@/components/help/HelpMenu";
import { Sidebar, SidebarRail } from "@/components/chat/Sidebar";
import { useChat, useTheme } from "@/lib/chat/useChat";
import { currentMode, type Mode, MODE_TEXT } from "@/lib/mode";

import cases from "@/lib/demo/cases.json";

export default function Chat({ demo = false }: { demo?: boolean }) {
  const [mode, setMode] = useState<Mode>("law");
  const chat = useChat(mode, { demo });
  const { theme, toggleTheme } = useTheme();
  const [input, setInput] = useState("");
  const text = MODE_TEXT[mode];

  useEffect(() => { setMode(currentMode()); }, []);

  const router = useRouter();

  // every accepted question clears the composer, whichever button sent it;
  // "/pv" is not a question: it opens the hidden interview-practice page
  const ask = (q: string) => {
    if (q.trim().toLowerCase() === "/pv") { setInput(""); router.push("/pv"); return; }
    if (chat.send(q)) { setInput(""); emit("asked"); }
  };

  const header = (ctx: ShellContextValue) => (
    <>
      <button
        ref={ctx.menuButtonRef}
        className="app-shell-menu-btn"
        onClick={ctx.toggleSidebar}
        aria-label={ctx.isDesktop ? "Ẩn/hiện thanh bên" : "Mở thanh bên"}
        aria-expanded={ctx.isDesktop ? ctx.isSidebarExpanded : ctx.isDrawerOpen}
        aria-controls="app-shell-sidebar"
        type="button"
      >
        <IconMenu />
      </button>
      <span className="app-shell-title">{text.title}</span>
      {demo && <span className="app-shell-demo-badge" title="Câu hỏi mẫu; máy chủ AI chậm quá 8 giây thì hiện câu trả lời ghi sẵn">Chế độ Demo</span>}
      <div className="app-shell-nav-group">
        <Link href="/graph" className="app-shell-nav-btn" title="Knowledge Graph" data-tour="nav-graph">
          <IconGraph />
        </Link>
        <Link href="/upload" className="app-shell-nav-btn" title="Tải tài liệu lên" data-tour="nav-upload">Tải lên</Link>
        {/* admin: nguồn thu thập dữ liệu (web scraping) */}
        <Link href="/thu-thap" className="app-shell-nav-btn" title="Thu thập dữ liệu (admin)" data-tour="nav-collect">Thu thập</Link>
        <Link href="/soan-thao" className="app-shell-nav-btn" title="Soạn văn bản từ mẫu" data-tour="nav-docgen">Soạn thảo</Link>
        <HelpMenu />
      </div>
      <button className="app-shell-theme-btn" onClick={toggleTheme} aria-label="Đổi chế độ sáng/tối">
        {theme === "dark" ? <><IconSun /> Sáng</> : <><IconMoon /> Tối</>}
      </button>
    </>
  );

  return (
    <AppShell
      header={header}
      sidebar={{
        expanded: <Sidebar
          text={text}
          convos={chat.convos}
          activeId={chat.activeId}
          onNew={chat.newChat}
          onOpen={chat.openConvo}
          onDelete={chat.deleteConvo}
        />,
        rail: <SidebarRail
          onNew={chat.newChat}
        />,
      }}
      defaultSidebarOpen={true}
      contentClassName="chat-column"
    >
      <MessageList
        messages={chat.messages} threadId={chat.threadId.current} listRef={chat.listRef} text={text}
        onAsk={ask}
        onUseSuggestion={(i, q) => { if (chat.applySuggestion(i, q)) setInput(""); }}
        onIgnoreSuggestion={chat.ignoreSuggestion}
        onEscalate={chat.escalate}
        onDeny={chat.denyEscalate} />
      {demo && (
        <div className="demo-bar">
          <span>Thử ngay:</span>
          {cases.map((c) => (
            <button key={c.id} className="demo-chip" disabled={chat.busy} onClick={() => ask(c.question)}>{c.title}</button>
          ))}
          <a className="demo-chip" href="/demo/ghi-am-mau.wav" download title="Tải về rồi kéo thả vào ô chat để thử phần ghi âm">⬇ Ghi âm mẫu</a>
        </div>
      )}
      <Composer value={input} placeholder={text.placeholder} onChange={setInput} onSend={(t) => ask(t)} busy={chat.busy} />
    </AppShell>
  );
}