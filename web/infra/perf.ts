// 화면이 느린 원인을 운영 로그로 단계별로 나눠 보려는 임시 기록이다. 단계 이름과 걸린 시간만 남기고 값은 남기지 않는다.
export async function timed<T>(step: string, work: () => PromiseLike<T>): Promise<T> {
  const started = performance.now();
  try {
    return await work();
  } finally {
    console.log(JSON.stringify({ perf: step, ms: Math.round(performance.now() - started) }));
  }
}
