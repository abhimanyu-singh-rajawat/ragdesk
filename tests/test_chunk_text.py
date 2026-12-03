from ragdesk.extract import chunk_text


def test_empty_and_whitespace_input_return_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("  \n\t ") == []


def test_short_text_returns_a_single_chunk():
    assert chunk_text("hello world") == ["hello world"]


def test_long_text_stays_within_the_word_limit():
    text = " ".join(f"w{i}" for i in range(100))

    chunks = chunk_text(text, words=10, overlap=3)

    assert len(chunks) > 1
    assert all(len(chunk.split()) <= 10 for chunk in chunks)


def test_consecutive_chunks_share_the_configured_overlap():
    text = " ".join(f"w{i}" for i in range(100))

    first, second, *_ = chunk_text(text, words=10, overlap=3)

    assert len(first.split()) == 10
    assert len(second.split()) == 10
    assert first.split()[-3:] == second.split()[:3]


def test_no_input_word_is_lost():
    text = " ".join(f"w{i}" for i in range(100))

    chunks = chunk_text(text, words=10, overlap=3)

    assert set(" ".join(chunks).split()) == set(text.split())
    assert chunks[0].split()[0] == "w0"
    assert chunks[-1].split()[-1] == "w99"
