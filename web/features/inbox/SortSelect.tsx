"use client";

import { useRouter } from "next/navigation";
import { Icon } from "../../components/Icon";
import { SORT_OPTIONS, type SortOption } from "../../domain/inbox";

// 정렬 선택. 바꾸면 같은 필터·검색에서 정렬만 바뀌고 첫 쪽으로 돌아간다.
export function SortSelect({ value, base }: { value: SortOption; base: string }) {
  const router = useRouter();
  return (
    <label className="sort-select">
      <span>정렬</span>
      <span className="sort-select-box">
      <select
        value={value}
        onChange={(e) => {
          const params = new URLSearchParams(base);
          if (e.target.value !== "attention") params.set("o", e.target.value);
          router.push(`/inbox${params.size ? `?${params}` : ""}`);
        }}
      >
        {Object.entries(SORT_OPTIONS).map(([key, label]) => (
          <option key={key} value={key}>{label}</option>
        ))}
      </select>
      <Icon name="chevron" />
      </span>
    </label>
  );
}
