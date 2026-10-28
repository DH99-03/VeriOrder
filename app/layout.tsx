import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "주문 메일 처리", template: "%s · 주문 메일 처리" },
  description: "주문 메일을 원문 근거와 함께 확인하고 승인하는 영업지원 도구(가칭)",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>
        {/* 모든 화면이 로그인 쿠키를 읽으므로 한 곳에서 감싸 불러오는 중 문구를 보인다 */}
        <Suspense fallback={<p className="muted loading">불러오는 중입니다…</p>}>{children}</Suspense>
      </body>
    </html>
  );
}
