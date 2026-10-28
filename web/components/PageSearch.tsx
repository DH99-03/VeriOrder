"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";

const MAX_MATCHES = 500;

// 본문(#main) 안의 글자를 찾아 형광펜으로 표시한다. 화면의 글자를 바꾸지 않고 CSS Highlight API만 쓴다.
// shortcut: 접혀 있어 보이지 않는 글자(닫힌 펼침 영역)는 찾지 않는다. 지원하지 않는 브라우저에서는 표시 없이 개수만 센다.
function findRanges(query: string): Range[] {
  const root = document.getElementById("main");
  const q = query.trim().toLowerCase();
  if (!root || !q) return [];
  const ranges: Range[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node && ranges.length < MAX_MATCHES; node = walker.nextNode()) {
    const el = node.parentElement;
    if (!el || el.closest("script,style,[hidden]") || !el.checkVisibility()) continue;
    const text = (node.textContent ?? "").toLowerCase();
    for (let at = text.indexOf(q); at !== -1 && ranges.length < MAX_MATCHES; at = text.indexOf(q, at + q.length)) {
      const range = document.createRange();
      range.setStart(node, at);
      range.setEnd(node, at + q.length);
      ranges.push(range);
    }
  }
  return ranges;
}

const paint = (ranges: Range[], current: number) => {
  if (typeof CSS === "undefined" || !("highlights" in CSS) || typeof Highlight === "undefined") return;
  if (ranges.length === 0) {
    CSS.highlights.delete("page-find");
    CSS.highlights.delete("page-find-current");
    return;
  }
  CSS.highlights.set("page-find", new Highlight(...ranges));
  CSS.highlights.set("page-find-current", new Highlight(ranges[current]));
};

// 위쪽 검색창: 접수함에서는 목록을 걸러 내고(서버 검색), 모든 화면에서 지금 화면의 글자를 찾아 표시한다.
// 입력하면 바로 찾고, Enter는 다음, Shift+Enter는 이전, Esc는 지운다.
export function PageSearch() {
  const pathname = usePathname();
  const inInbox = pathname === "/inbox";
  const urlQuery = useSearchParams().get("q") ?? "";
  const fromUrl = inInbox ? urlQuery : "";
  // 화면이나 접수함 검색어가 바뀌면 상자를 새로 만들어 검색을 비운다(접수함은 주소의 ?q=를 이어받는다).
  return <SearchBox key={`${pathname}?${fromUrl}`} initial={fromUrl} inInbox={inInbox} />;
}

function SearchBox({ initial, inInbox }: { initial: string; inInbox: boolean }) {
  const [query, setQuery] = useState(initial);
  const [count, setCount] = useState(0);
  const [index, setIndex] = useState(0);
  const ranges = useRef<Range[]>([]);

  const run = useCallback((value: string, to = 0) => {
    ranges.current = findRanges(value);
    const next = ranges.current.length ? ((to % ranges.current.length) + ranges.current.length) % ranges.current.length : 0;
    setCount(ranges.current.length);
    setIndex(next);
    paint(ranges.current, next);
    ranges.current[next]?.startContainer.parentElement?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => run(initial), 300);
    return () => {
      clearTimeout(timer);
      paint([], 0);
    };
  }, [initial, run]);

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      setQuery("");
      run("");
    } else if (e.key === "Enter" && (!inInbox || ranges.current.length > 0) && query.trim()) {
      // 접수함에서 이 화면에 글자가 있으면 다음 위치로 이동하고, 없으면 기본 동작(목록 검색)으로 넘긴다.
      e.preventDefault();
      run(query, index + (e.shiftKey ? -1 : 1));
    }
  };

  return (
    <form action="/inbox" method="get" role="search" className="topbar-search" onSubmit={(e) => !inInbox && e.preventDefault()}>
      <label className="sr" htmlFor="global-search">이 화면에서 글자 찾기</label>
      <Icon name="search" />
      <input
        id="global-search"
        name="q"
        value={query}
        autoComplete="off"
        placeholder="/ 이 화면에서 찾기"
        onChange={(e) => {
          setQuery(e.target.value);
          run(e.target.value);
        }}
        onKeyDown={onKeyDown}
      />
      {query.trim() && (
        <span className="find-count" role="status">
          {count === 0 ? "없음" : `${index + 1}/${count}${count >= MAX_MATCHES ? "+" : ""}`}
        </span>
      )}
    </form>
  );
}
