// 처리 결과 안내. 오류는 alert로 읽어 주고, 그 밖의 안내는 status로 읽어 준다.
export function Notice({ text, urgent = false }: { text: string; urgent?: boolean }) {
  return (
    <p role={urgent ? "alert" : "status"} className={urgent ? "notice notice-error" : "notice"}>
      {text}
    </p>
  );
}
