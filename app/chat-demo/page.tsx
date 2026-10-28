import { ChatDrawer } from "@/web/features/chat/ChatDrawer";

// 임시 확인 페이지. 지현님 화면의 상단 막대(app/(app)/layout.tsx)가 머지되면 거기서 ChatDrawer를 부르고 이 폴더는 지운다.
export default function ChatDemo() {
  return (
    <main style={{ padding: "1rem" }}>
      <h1>챗봇 패널 확인용</h1>
      <p>실제 화면이 아니라 패널만 확인하는 임시 페이지예요.</p>
      <ChatDrawer />
    </main>
  );
}
