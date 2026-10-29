import type { Metadata } from "next";
import { Inter, Noto_Sans_KR } from "next/font/google";
import { Suspense } from "react";
import { Skeleton } from "@/web/components/Skeleton";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/lists.css";
import "./styles/tabs.css";
import "./styles/app.css";
import "./styles/motion.css";

// 영문·숫자는 Inter, 한글은 Noto Sans KR. 글꼴 파일은 저장소에 넣지 않고 빌드할 때 내려받아 우리 서버에서 낸다(외부 요청 없음).
const inter = Inter({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-inter", display: "swap" });
const notoKr = Noto_Sans_KR({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-noto-kr", display: "swap", preload: false });

export const metadata: Metadata = {
  title: { default: "VeriOrder", template: "%s · VeriOrder" },
  description: "이메일로 들어온 주문을 AI가 읽고, 사람이 검증한 뒤 주문으로 등록하는 서비스",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={`${inter.variable} ${notoKr.variable}`}>
      <body>
        {/* 모든 화면이 로그인 쿠키를 읽으므로 한 곳에서 감싸 불러오는 중 문구를 보인다 */}
        <Suspense fallback={<Skeleton />}>{children}</Suspense>
      </body>
    </html>
  );
}
