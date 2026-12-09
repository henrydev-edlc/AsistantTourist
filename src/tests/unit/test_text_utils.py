import pytest

from src.utils.text import (
    TimedWord,
    align_to_narration,
    build_srt,
    format_srt_time,
    trim_to_last_sentence,
)


def words(*texts: str) -> list[TimedWord]:
    """Una palabra por segundo, cada una de 0.5 s."""
    return [TimedWord(text, index, index + 0.5) for index, text in enumerate(texts)]


def test_text_srt_time_format():
    assert format_srt_time(3725.5) == "01:02:05,500"


def test_text_srt_groups_up_to_five_words():
    # Arrange: 7 palabras seguidas, separadas por pausas cortas
    timed = [TimedWord(f"p{index}", index * 0.5, index * 0.5 + 0.4) for index in range(7)]

    # Act
    srt = build_srt(timed)

    # Assert
    assert srt == (
        "1\n00:00:00,000 --> 00:00:02,400\np0 p1 p2 p3 p4\n\n"
        "2\n00:00:02,500 --> 00:00:03,400\np5 p6\n"
    )


def test_text_srt_sentence_end_starts_new_caption():
    timed = [
        TimedWord(text, index * 0.4, index * 0.4 + 0.3)
        for index, text in enumerate(["Bienvenido", "a", "Comitán.", "Empieza", "aquí."])
    ]
    assert "\nBienvenido a Comitán.\n" in build_srt(timed)
    assert "\nEmpieza aquí.\n" in build_srt(timed)


def test_text_srt_long_pause_starts_new_caption():
    srt = build_srt(words("uno", "dos"))  # pausa de 0.5 s: < 0.6, mismo caption
    assert srt.count("-->") == 1
    timed = [TimedWord("uno", 0, 0.3), TimedWord("dos", 1.5, 1.8)]  # pausa de 1.2 s
    assert build_srt(timed).count("-->") == 2


def test_text_align_restores_punctuation():
    timed = words("Bienvenido", "a", "Comitán", "120 metros")
    aligned = align_to_narration(timed, "Bienvenido a Comitán. ¡120 metros!")
    assert [word.text for word in aligned] == ["Bienvenido", "a", "Comitán.", "¡120 metros!"]
    assert aligned[3].start == 3


def test_text_align_mismatch_keeps_original():
    timed = words("Bienvenido", "a")
    assert align_to_narration(timed, "Bienvenido a Comitán.") == timed


@pytest.mark.parametrize(
    ("narration", "expected"),
    [
        ("Uno dos. Tres cuatro cinco seis", "Uno dos."),
        ("¿Vienes? Sí, claro que sí", "¿Vienes?"),
        ("Uno dos tres. Cuatro.", "Uno dos tres. Cuatro."),
        ("sin punto alguno aquí", None),
    ],
    ids=["punto", "interrogacion", "todo_cabe", "sin_punto"],
)
def test_text_trim_to_last_sentence(narration, expected):
    assert trim_to_last_sentence(narration, 5) == expected
