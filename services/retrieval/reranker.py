import math
import re
import unicodedata
from .query_expansion import expand_query

from collections import Counter


STOP_WORDS = {
    "a", "an", "the", "is", "are",
    "was", "were", "what", "which",
    "how", "of", "to", "for", "in",
    "on", "at", "with", "under",
    "be", "by", "and", "or",
    "does", "do", "did", "can",
    "will", "would"
}


def normalize(text):

    text = unicodedata.normalize(
        "NFKC", text
    ).lower()

    text = re.sub(
        r"(?<=\d),(?=\d)",
        "",
        text
    )

    text = re.sub(
        r"(\d+)\s*[-–—]\s*(\d+)",
        r"\1 to \2",
        text
    )

    return " ".join(text.split())


def tokenize(text):

    return re.findall(
        r"[a-z]+|\d+(?:\.\d+)?",
        normalize(text)
    )


def content_tokens(text):

    return [
        token
        for token in tokenize(text)
        if token not in STOP_WORDS
    ]


def extract_numbers(text):

    return set(
        re.findall(
            r"\b\d+(?:\.\d+)?\b",
            normalize(text)
        )
    )


def extract_phrase_ngrams(text):

    words = tokenize(text)

    phrases = set()

    for size in (2, 3, 4):

        for i in range(
            len(words) - size + 1
        ):

            phrase = words[i:i + size]

            if all(
                word in STOP_WORDS
                for word in phrase
            ):
                continue

            phrases.add(" ".join(phrase))

    return phrases


def numeric_score(question, text):

    question_numbers = extract_numbers(
        question
    )

    if not question_numbers:
        return 0.0

    text_numbers = extract_numbers(text)

    return (
        len(question_numbers & text_numbers)
        / len(question_numbers)
    )


def phrase_score(question, text):

    query_phrases = extract_phrase_ngrams(
        question
    )

    if not query_phrases:
        return 0.0

    text_phrases = extract_phrase_ngrams(
        text
    )

    return (
        len(query_phrases & text_phrases)
        / len(query_phrases)
    )


def bm25_scores(question, candidates):

    query = list(set(
        content_tokens(question)
    ))

    documents = [
        content_tokens(candidate["text"])
        for candidate in candidates
    ]

    if not documents:
        return []

    document_count = len(documents)

    average_length = (
        sum(map(len, documents))
        / document_count
    )

    frequencies = [
        Counter(document)
        for document in documents
    ]

    document_frequency = {
        token: sum(
            token in frequency
            for frequency in frequencies
        )
        for token in query
    }

    k1 = 1.5
    b = 0.75

    scores = []

    for document, frequency in zip(
        documents,
        frequencies
    ):

        score = 0.0

        for token in query:

            tf = frequency[token]

            if tf == 0:
                continue

            df = document_frequency[token]

            idf = math.log(
                1 + (
                    document_count - df + 0.5
                ) / (df + 0.5)
            )

            denominator = tf + k1 * (
                1 - b
                + b * len(document)
                / max(average_length, 1)
            )

            score += (
                idf * tf * (k1 + 1)
                / denominator
            )

        scores.append(score)

    maximum = max(scores, default=0)

    if maximum == 0:
        return scores

    return [
        score / maximum
        for score in scores
    ]


def rerank(question, candidates, top_k=5):

    if not candidates:
        return []

    lexical_scores = bm25_scores(
    expand_query(question),
    candidates
    )

    ranked = []

    for candidate, lexical in zip(
        candidates,
        lexical_scores
    ):

        text = candidate["text"]

        dense = float(candidate["score"])

        dense_normalized = max(
            0.0,
            min(1.0, dense)
        )

        numeric = numeric_score(
            question,
            text
        )

        phrase = phrase_score(
            question,
            text
        )

        if extract_numbers(question):

            final_score = (
                0.45 * dense_normalized
                + 0.25 * lexical
                + 0.20 * numeric
                + 0.10 * phrase
            )

        else:

            final_score = (
                0.55 * dense_normalized
                + 0.30 * lexical
                + 0.15 * phrase
            )

        ranked.append({
            **candidate,

            "dense_score": dense,

            "lexical_score": lexical,

            "numeric_score": numeric,

            "phrase_score": phrase,

            "rerank_score": final_score
        })

    ranked.sort(
        key=lambda item: item["rerank_score"],
        reverse=True
    )

    return ranked[:top_k]