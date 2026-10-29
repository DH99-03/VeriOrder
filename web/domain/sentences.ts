// 본문을 문장으로 나눈다. 서버의 split_sentences(src/vibecoding_project/domain/sentences.py)와 같은 규칙이어야
// 추출 결과의 근거 위치("3번째 문장")가 화면의 원문 문장과 맞는다. 소수점(1.5)은 자르지 않고, 마침표 뒤에 공백이 올 때만 자른다.
export type Sentence = { index: number; text: string };

export function splitSentences(text: string): Sentence[] {
  const pieces: string[] = [];
  for (const line of text.split(/\r\n|\r|\n/)) pieces.push(...line.trim().split(/(?<=[.!?。])\s+/));
  return pieces.filter((piece) => piece !== "").map((piece, i) => ({ index: i + 1, text: piece }));
}
