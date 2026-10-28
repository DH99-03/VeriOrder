import Link from "next/link";
import { Icon } from "./Icon";

// 아직 실제 서버와 연결되지 않은 화면. 실제 DB로 로그인한 사용자에게 가짜 숫자나 목록을 보이지 않고 이 안내만 보인다.
// 시험 자료 모드(개발용 로그인)에서는 기존 가짜 화면을 그대로 보인다.
export function NotReady({ title, text, backHref = "/inbox", backLabel = "접수함으로" }: { title: string; text: string; backHref?: string; backLabel?: string }) {
  return (
    <section>
      <h1>{title}</h1>
      <div className="empty">
        <Icon name="refresh" />
        <strong>준비 중이에요</strong>
        <p>{text}</p>
        <div className="actions">
          <Link href={backHref} className="button-quiet">{backLabel}</Link>
        </div>
      </div>
    </section>
  );
}
