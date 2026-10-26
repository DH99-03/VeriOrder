"""pain-points.csv의 영어 원문에 TF-IDF와 LDA를 돌려 반복되는 말과 주제를 본다.

실행: uv run --extra analysis docs/data/analysis/tfidf_lda.py
      (uv가 없으면 pip install -r requirements.txt 뒤에 py docs/data/analysis/tfidf_lda.py)
결과 표는 이 파일과 같은 폴더에 CSV로 저장한다.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.decomposition import LatentDirichletAllocation
from sklearn.feature_extraction.text import (
    ENGLISH_STOP_WORDS,
    CountVectorizer,
    TfidfVectorizer,
)

BASE = Path(__file__).resolve().parent
CSV_PATH = BASE.parent / "pain-points.csv"
SEEDS = (0, 1, 2)  # 주제가 시드에 따라 흔들리는지 보려고 여러 개를 돌린다
TOPIC_COUNTS = (3, 4, 5)
MIN_TOKENS = 8  # 너무 짧은 글은 단어 통계가 불안정하다

# 대화체라서 어느 글에나 나오는 말. 주문 관련 단어(order, pdf, email 등)는 일부러 남긴다.
EXTRA_STOPWORDS = {
    "just", "like", "use", "using", "used", "know", "really", "think", "also", "get", "got",
    "can", "would", "could", "one", "even", "way", "need", "want", "going", "make", "im", "ive",
    "dont", "thats", "youre", "yes", "thanks", "thank", "people", "lot", "much", "still",
    "good", "great", "many", "something", "anything", "everything", "work", "works", "working",
    "https", "http", "www", "com", "amp", "let", "say", "said", "etc", "doesnt", "didnt",
}
# 제품·서비스 이름은 불편의 종류가 아니라 어느 글타래인지를 알려 줘서 주제를 흐린다.
PRODUCT_NAMES = {
    "odoo", "xero", "netsuite", "sap", "whatsapp", "shopify", "quickbooks", "esker", "chatgpt",
    "gemini", "zapier", "make", "n8n", "gmail", "google", "openai",  # excel은 임시 방법의 핵심이라 남긴다
    "woocommerce", "etsy", "amazon", "walmart", "coupa", "fiori", "abbyy", "opentext", "sps",
}
# 대화체 군더더기. 처음 결과 상위에 올라온 것들이다.
FILLER = {"doing", "yeah", "actually", "getting", "trying", "look", "sure", "usually", "does"}
STOPWORDS = sorted(set(ENGLISH_STOP_WORDS) | EXTRA_STOPWORDS | PRODUCT_NAMES | FILLER)


def clean(text: str) -> str:
    """주소, 기호, 숫자를 지우고 소문자로 만든다."""
    text = re.sub(r"https?://\S+", " ", text.lower())
    text = text.replace("'", "")  # don't -> dont 로 붙여 한 단어로 센다
    return re.sub(r"[^a-z\s]", " ", text)


def load_docs() -> list[dict[str, str]]:
    """분석 대상(Y)이고 원문이 있는 글만 읽는다. 요약문은 쓰지 않는다."""
    docs: list[dict[str, str]] = []
    seen: set[str] = set()
    with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["use_for_analysis"] != "Y" or not row["text_original"].strip():
                continue
            text = row["text_original"].strip()
            if row["item_type"] == "post" and row["title"]:
                text = row["title"] + ". " + text
            cleaned = clean(text)
            if len(cleaned.split()) < MIN_TOKENS or cleaned in seen:
                continue
            seen.add(cleaned)
            docs.append({"doc_id": row["doc_id"], "thread_id": row["thread_id"],
                         "platform": row["platform"], "text": cleaned, "raw": text})
    return docs


def run_tfidf(docs: list[dict[str, str]]) -> list[tuple[str, float, int]]:
    """단어와 두 단어 묶음의 평균 TF-IDF와 등장한 글 수를 돌려준다."""
    vec = TfidfVectorizer(stop_words=STOPWORDS, ngram_range=(1, 2), min_df=3, max_df=0.6,
                          sublinear_tf=True, token_pattern=r"[a-z]{3,}")
    matrix = vec.fit_transform([d["text"] for d in docs])
    mean_score = np.asarray(matrix.mean(axis=0)).ravel()
    doc_freq = np.asarray((matrix > 0).sum(axis=0)).ravel()
    terms = vec.get_feature_names_out()
    order = np.argsort(mean_score)[::-1]
    return [(str(terms[i]), float(mean_score[i]), int(doc_freq[i])) for i in order]


def fit_lda(texts: list[str], k: int, seed: int):
    """LDA는 단어 개수(CountVectorizer)를 입력으로 받는다. TF-IDF를 넣지 않는다."""
    vec = CountVectorizer(stop_words=STOPWORDS, min_df=4, max_df=0.5, token_pattern=r"[a-z]{3,}")
    counts = vec.fit_transform(texts)
    lda = LatentDirichletAllocation(n_components=k, random_state=seed, learning_method="batch",
                                    max_iter=60, doc_topic_prior=0.5, topic_word_prior=0.1)
    doc_topic = lda.fit_transform(counts)
    return vec, lda, doc_topic, counts


def topic_top_words(vec, lda, n: int = 10) -> list[list[str]]:
    terms = vec.get_feature_names_out()
    return [[str(terms[i]) for i in comp.argsort()[::-1][:n]] for comp in lda.components_]


def stability(all_words: list[list[list[str]]]) -> float:
    """시드끼리 비슷한 주제가 얼마나 겹치는지(최대 자카드 평균). 낮으면 주제가 불안정하다."""
    base, scores = all_words[0], []
    for other in all_words[1:]:
        for words in base:
            best = max(len(set(words) & set(o)) / len(set(words) | set(o)) for o in other)
            scores.append(best)
    return float(np.mean(scores))


def save_table(name: str, header: list[str], rows: list[list[object]]) -> None:
    with (BASE / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def report_lda(docs: list[dict[str, str]]) -> None:
    texts = [d["text"] for d in docs]
    for k in TOPIC_COUNTS:
        runs = [fit_lda(texts, k, s) for s in SEEDS]
        words = [topic_top_words(v, m) for v, m, _, _ in runs]
        vec, lda, doc_topic, counts = runs[0]
        print(f"\n=== LDA 주제 {k}개 (시드 {SEEDS[0]}) | 시드 간 안정도 {stability(words):.2f} "
              f"| perplexity {lda.perplexity(counts):.0f} ===")
        rows: list[list[object]] = []
        for t, tw in enumerate(words[0]):
            members = np.argsort(doc_topic[:, t])[::-1][:3]
            share = float((doc_topic.argmax(axis=1) == t).mean())
            print(f"주제 {t + 1} (글 {share:.0%}): {', '.join(tw)}")
            for r in members:
                rows.append([k, t + 1, " ".join(tw), docs[r]["doc_id"], f"{doc_topic[r, t]:.2f}",
                             docs[r]["raw"][:200]])
        save_table(f"lda_k{k}_topics.csv",
                   ["k", "topic", "top_words", "doc_id", "topic_prob", "text_head"], rows)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 깨지지 않게
    docs = load_docs()
    threads = {d["thread_id"] for d in docs}
    print(f"분석 글 {len(docs)}개, 글타래 {len(threads)}개")
    top = run_tfidf(docs)
    print("\n=== TF-IDF 상위 30 (평균 점수, 등장한 글 수) ===")
    for term, score, df in top[:30]:
        print(f"{term:28s} {score:.4f}  {df}")
    save_table("tfidf_top_terms.csv", ["term", "mean_tfidf", "doc_count"],
               [[t, f"{s:.5f}", df] for t, s, df in top[:200]])
    report_lda(docs)


if __name__ == "__main__":
    main()
