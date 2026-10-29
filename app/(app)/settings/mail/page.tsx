import { connection } from "next/server";
import { Notice } from "@/web/components/Notice";
import { loadMailConnections } from "@/web/data/mailConnections";
import { formatReceivedAt } from "@/web/domain/inbox";
import { isMailNoticeCode, MAIL_NOTICES } from "@/web/domain/mailConnect";
import { requireAccess } from "@/web/features/auth/guard";
import { disconnectGmail, startGmailConnect } from "@/web/features/mail/actions";
import { SettingsTabs } from "@/web/features/settings/SettingsTabs";
import "@/web/features/mail/mail.css";

export const metadata = { title: "메일 연결" };

export default async function Page({ searchParams }: PageProps<"/settings/mail">) {
  await requireAccess("/settings");
  await connection(); // 연결 상태는 요청 때마다 읽는다
  const { gmail } = await searchParams;
  const notice = isMailNoticeCode(gmail) ? MAIL_NOTICES[gmail] : null;
  const { mode, connections, error } = await loadMailConnections();
  const canConnect = mode === "db";

  return (
    <section>
      <h1>설정</h1>
      <SettingsTabs current="mail" />
      <p className="muted">Gmail을 연결하면 새 주문 메일을 5분마다 확인해서 <strong>내 접수함</strong>에 넣어요. 다른 담당자의 접수함에는 들어가지 않아요.</p>
      {notice && <Notice {...notice} />}
      {error && <Notice text={error} urgent />}
      {!canConnect && <Notice text={MAIL_NOTICES.mock.text} urgent />}

      <div className="panel mail-note">
        <h2>읽는 메일 범위</h2>
        <ul>
          <li>Gmail에서 <strong>&ldquo;VeriOrder&rdquo; 라벨이 붙은 최근 2일 메일만</strong> 읽어요. 라벨이 없는 메일은 읽지 않아요.</li>
          <li>받은 메일을 읽는 권한과, 보낼 메일함에서 담당자가 &ldquo;보내기&rdquo;를 눌렀을 때 메일을 보내는 권한을 받아요. 메일을 지우거나 고치지 않아요. 예전에 연결했다면 보내기 권한을 더하려고 한 번 다시 연결해야 해요.</li>
          <li>연결하는 계정은 <strong>시험용 Gmail</strong>이어야 하고, 가상 주문 메일에만 라벨을 붙여 주세요. 실제 거래처 메일이나 개인 메일은 쓰지 않아요.</li>
        </ul>
      </div>

      {connections.length === 0 ? (
        <div className="empty">
          <strong>연결된 Gmail이 없어요</strong>
          <p>아래 버튼을 누르면 구글 동의 화면으로 가요. 허락하면 이 화면으로 돌아와요.</p>
          <form action={startGmailConnect}>
            <button type="submit" className="button" disabled={!canConnect}>Gmail 연결하기</button>
          </form>
        </div>
      ) : (
        <>
          <ul className="mail-list" aria-label="연결된 Gmail">
            {connections.map((c) => (
              <li key={c.id} className="panel">
                <div className="mail-row">
                  <div>
                    <strong>{c.email}</strong>
                    <p className={c.tone === "ok" ? "muted" : "muted mail-warn"}>
                      <span className={c.tone === "ok" ? "chip" : "chip chip-warn"}>{c.label}</span>
                    </p>
                    <p className="muted small">
                      마지막 확인 {c.checkedAt ? formatReceivedAt(c.checkedAt) : "아직 확인 전"} · 연결한 시각 {formatReceivedAt(c.connectedAt)}
                    </p>
                  </div>
                  <div className="actions">
                    {c.needsReconnect && (
                      <form action={startGmailConnect}>
                        <button type="submit" className="button" disabled={!canConnect}>다시 연결하기</button>
                      </form>
                    )}
                    <details className="more-menu">
                      <summary className="button-quiet">연결 해제</summary>
                      <form action={disconnectGmail} className="more-panel">
                        <input type="hidden" name="id" value={c.id} />
                        <p className="small">해제하면 이 계정의 새 메일은 더 이상 가져오지 않아요. 이미 접수한 메일은 그대로 남아요.</p>
                        <p className="small muted">구글 쪽 권한까지 거두려면 구글 계정의 보안 설정(타사 앱 액세스)에서 VeriOrder를 삭제해 주세요.</p>
                        <button type="submit" className="button-quiet">연결 해제하기</button>
                      </form>
                    </details>
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <form action={startGmailConnect}>
            <button type="submit" className="button-quiet" disabled={!canConnect}>다른 Gmail 계정 연결하기</button>
          </form>
        </>
      )}
    </section>
  );
}
