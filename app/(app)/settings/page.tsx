import { Notice } from "@/web/components/Notice";
import { loadSettings } from "@/web/data/settingsSource";
import { requireAccess } from "@/web/features/auth/guard";
import { SETTINGS_ERRORS, type SettingsErrorCode } from "@/web/domain/settings";
import { SettingsForm } from "@/web/features/settings/SettingsForm";
import { SettingsTabs } from "@/web/features/settings/SettingsTabs";

export const metadata = { title: "회사 설정" };

export default async function Page({ searchParams }: PageProps<"/settings">) {
  await requireAccess("/settings");
  const { result, e } = await searchParams;
  const codes = typeof e === "string" ? [e] : (e ?? []);
  const errors = codes.filter((code): code is SettingsErrorCode => code in SETTINGS_ERRORS);
  const { settings, testData, error: loadError } = await loadSettings();
  return (
    <section>
      <h1>설정</h1>
      <SettingsTabs current="company" />
      <p className="muted">
        상품·단위·허용 오차 같은 회사 기준은 코드가 아니라 여기서 정합니다. 저장한 값은 단가 확인과 분석 화면에 바로 쓰여요.{testData && " (시험 자료)"}
      </p>
      {result === "saved" && <Notice text="설정을 저장했습니다." />}
      {result === "failed" && <Notice urgent text="설정을 저장하지 못했어요. 잠시 뒤 다시 시도해 주세요. 계속되면 관리자에게 알려 주세요." />}
      {loadError && <Notice urgent text={loadError} />}
      {result === "invalid" && (
        <div role="alert" className="notice notice-error">
          <p>저장하지 못했습니다. 아래 내용을 고쳐 주세요.</p>
          <ul>
            {errors.map((code) => (
              <li key={code}>{SETTINGS_ERRORS[code]}</li>
            ))}
          </ul>
        </div>
      )}
      {settings && <SettingsForm settings={settings} />}
      <p className="muted">상품·단위 환산·거래처·별칭을 직접 입력하는 화면은 아직 만들지 않았습니다.</p>
    </section>
  );
}
