"use client";

import { useEffect, useRef } from "react";
import { Icon } from "../../components/Icon";

// .eml 올리기 팝오버의 닫기 버튼. Esc로도 닫고, 닫으면 포커스를 열기 버튼(summary)으로 돌려준다.
export function UploadClose() {
  const ref = useRef<HTMLButtonElement>(null);
  const close = () => {
    const details = ref.current?.closest("details");
    if (details?.open) {
      details.open = false;
      details.querySelector("summary")?.focus();
    }
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  return (
    <button ref={ref} type="button" className="upload-x" aria-label="닫기" onClick={close}>
      <Icon name="x" />
    </button>
  );
}
