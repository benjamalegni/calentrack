from sklearn.feature_extraction.text import CountVectorizer
from nltk.stem import PorterStemmer

_stemmer = PorterStemmer()


def stem_tokenizer(text: str) -> list[str]:
    tokens = text.lower().split()
    return [_stemmer.stem(token) for token in tokens]


def build_vectorizer(corpus: list[str]) -> CountVectorizer:
    vectorizer = CountVectorizer(
        tokenizer=stem_tokenizer,
        stop_words="spanish",
    )
    vectorizer.fit(corpus)
    return vectorizer


def preprocess_events(corpus: list[str]) -> tuple[CountVectorizer, list[list[str]]]:
    vectorizer = build_vectorizer(corpus)
    stemmed = [stem_tokenizer(title) for title in corpus]
    return vectorizer, stemmed
