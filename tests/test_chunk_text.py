import pytest

from ragdesk.extract import chunk_text


@pytest.mark.parametrize("text", ["", "  \n\t "])
def test_empty_input(text):
    assert chunk_text(text) == []


def test_short_input():
    assert chunk_text("one word") == ["one word"]


def test_single_chunk():
    text = "A small paragraph that fits in one chunk."
    assert chunk_text(text, words=12, overlap=2) == [text]


@pytest.mark.parametrize("separator", [" ", "\n\n"])
@pytest.mark.parametrize("overlap", [0, 2])
def test_bounded_windows_preserve_words(separator, overlap):
    words = [f"example{i:02}" for i in range(14)]
    text = " ".join(words[:6]) + separator + " ".join(words[6:])
    chunks = [s.split() for s in chunk_text(text, words=6, overlap=overlap)]
    assert len(chunks) > 1
    assert all(len(chunk) <= 6 for chunk in chunks)
    rebuilt = chunks[0].copy()
    for previous, current in zip(chunks, chunks[1:]):
        if overlap:
            assert previous[-overlap:] == current[:overlap]
        rebuilt.extend(current[overlap:])
    assert rebuilt == words
