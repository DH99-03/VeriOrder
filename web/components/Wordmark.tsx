import Link from "next/link";

// 로고가 확정되기 전까지 텍스트 워드마크를 쓴다: Veri는 인디고 굵게, Order는 본문색(로고 A/B 선택은 미정).
export function Wordmark({ href }: { href: string }) {
  return (
    <Link href={href} className="wordmark" aria-label="VeriOrder 첫 화면">
      <span className="veri">V<span className="wm-rest">eri</span></span>
      <span className="wm-rest">Order</span>
    </Link>
  );
}
