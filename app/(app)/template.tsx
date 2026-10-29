// 화면(메뉴)을 옮길 때마다 새로 만들어져서 본문이 페이드인 + 살짝 올라오게 한다(app/styles/motion.css의 .page-enter).
// 사이드바와 상단 막대는 레이아웃에 있어 그대로 두고 본문만 바뀐다.
export default function Template({ children }: { children: React.ReactNode }) {
  return <div className="page-enter">{children}</div>;
}
