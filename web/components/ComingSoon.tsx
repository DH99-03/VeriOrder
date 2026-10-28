// 다른 조각에서 채울 화면의 자리. 어느 화면인지와 맡은 조각을 보여 준다.
export function ComingSoon({ title, screen, piece }: { title: string; screen: string; piece: string }) {
  return (
    <section>
      <h1>{title}</h1>
      <p className="muted">
        {screen} 화면입니다. 아직 만들지 않았습니다(조각 {piece}).
      </p>
    </section>
  );
}
