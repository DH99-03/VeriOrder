import { ADAPTER_LABEL, MARKET_ADAPTERS } from "../../domain/settings";
import type { SettingsView } from "../../domain/settingsFromDb";
import { saveCompanySettings } from "./actions";

export function SettingsForm({ settings }: { settings: SettingsView }) {
  return (
    <form action={saveCompanySettings} className="panel">
      <h2>단가 기준</h2>
      <p className="muted small">단가가 크게 다르면 한 번 더 확인해요.</p>
      <div className="field">
        <label htmlFor="tolerancePct">단가 허용 오차 (%)</label>
        <input id="tolerancePct" name="tolerancePct" type="number" min={0} max={100} step="any" required defaultValue={settings.tolerancePct ?? ""} aria-describedby="tolerance-help" />
        <small id="tolerance-help" className="muted">
          계약 단가와 이 비율 안에서 다르면 정상으로 봅니다. 정확히 같은 값도 정상입니다. 0 이상 100 이하.
        </small>
      </div>
      <div className="field">
        <label htmlFor="baselineDays">기준가 산정 일수 (일)</label>
        <input id="baselineDays" name="baselineDays" type="number" min={1} max={30} step={1} required defaultValue={settings.baselineDays ?? ""} aria-describedby="baseline-help" />
        <small id="baseline-help" className="muted">시세의 최근 며칠 평균을 기준가로 쓸지 정합니다. 1 이상 30 이하의 정수.</small>
      </div>
      <div className="field">
        <label htmlFor="marketAdapter">시세 어댑터</label>
        <select id="marketAdapter" name="marketAdapter" defaultValue={settings.marketAdapter}>
          {MARKET_ADAPTERS.map((adapter) => (
            <option key={adapter} value={adapter}>
              {ADAPTER_LABEL[adapter]}
            </option>
          ))}
        </select>
      </div>
      <div className="save-row">
        <button type="submit" className="button">설정 저장</button>
        <span className="muted small">이 섹션만 저장돼요</span>
      </div>
    </form>
  );
}
