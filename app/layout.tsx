import type { Metadata } from "next";
import { Suspense } from "react";
import { Skeleton } from "@/web/components/Skeleton";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "VeriOrder", template: "%s · VeriOrder" },
  description: "이메일로 들어온 주문을 AI가 읽고, 사람이 검증한 뒤 주문으로 등록하는 서비스",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko">
      <body>
        {/* 모든 화면이 로그인 쿠키를 읽으므로 한 곳에서 감싸 불러오는 중 문구를 보인다 */}
        <Suspense fallback={<Skeleton />}>{children}</Suspense>
      </body>
    </html>
  );
}
