import { Notice } from "@/web/components/Notice";
import { getSettings } from "@/web/data/mockPanels";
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
  return (
    <section>
      <h1>설정</h1>
      <SettingsTabs current="company" />
      <p className="muted">
        상품·단위·허용 오차 같은 회사 기준은 코드가 아니라 여기서 정합니다. 지금 값은 시험용 가정이며 팀 합의 전입니다. (시험 자료)
      </p>
      {result === "saved" && <Notice text="설정을 저장했습니다." />}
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
      <SettingsForm settings={getSettings()} />
      <p className="muted">상품·단위 환산·거래처·별칭을 직접 입력하는 화면은 아직 만들지 않았습니다.</p>
    </section>
  );
}
