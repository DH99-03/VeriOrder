import Link from "next/link";

// 설정 아래 두 탭: 회사 설정(S-07)과 메일 연결(S-11). 지금 화면은 aria-current로 알린다.
export function SettingsTabs({ current }: { current: "company" | "mail" }) {
  return (
    <nav className="seg" aria-label="설정">
      <Link href="/settings" aria-current={current === "company" ? "true" : undefined}>회사 설정</Link>
      <Link href="/settings/mail" aria-current={current === "mail" ? "true" : undefined}>메일 연결</Link>
    </nav>
  );
}
