"""Utilidades de texto para la narración: recorte por oraciones y subtítulos SRT."""

import re
from dataclasses import dataclass

SENTENCE_END_PATTERN = re.compile(r"[.!?…](?=\s|$)")
MAX_WORDS_PER_CAPTION = 5
MAX_CAPTION_GAP_SECONDS = 0.6  # una pausa más larga empieza un caption nuevo


@dataclass
class TimedWord:
    text: str
    start: float  # segundos
    end: float


def trim_to_last_sentence(text: str, max_words: int) -> str | None:
    """Recorta a la última oración completa dentro de max_words. None si no hay ninguna."""
    truncated = " ".join(text.split()[:max_words])
    sentence_ends = list(SENTENCE_END_PATTERN.finditer(truncated))
    if not sentence_ends:
        return None
    return truncated[: sentence_ends[-1].end()]


def format_srt_time(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    secs, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{milliseconds:03}"


def build_srt(words: list[TimedWord], max_words: int = MAX_WORDS_PER_CAPTION) -> str:
    """SRT con hasta max_words por caption; una pausa larga o un fin de oración lo cierran."""
    groups: list[list[TimedWord]] = []
    for word in words:
        current = groups[-1] if groups else None
        is_new_group = (
            current is None
            or len(current) >= max_words
            or word.start - current[-1].end > MAX_CAPTION_GAP_SECONDS
            or SENTENCE_END_PATTERN.search(current[-1].text) is not None
        )
        if is_new_group:
            groups.append([word])
        else:
            current.append(word)
    cues = [
        f"{index}\n{format_srt_time(group[0].start)} --> {format_srt_time(group[-1].end)}\n"
        f"{' '.join(word.text for word in group)}\n"
        for index, group in enumerate(groups, start=1)
    ]
    return "\n".join(cues)


def align_to_narration(words: list[TimedWord], narration: str) -> list[TimedWord]:
    """Reemplaza el texto de cada palabra de Edge TTS por el de la narración (con puntuación).

    Edge TTS devuelve las palabras sin signos ("Comitán" en vez de "Comitán."). Si el conteo
    de palabras no coincide, se dejan como vinieron.
    """
    tokens = narration.split()
    if sum(len(word.text.split()) for word in words) != len(tokens):
        return words
    aligned, position = [], 0
    for word in words:
        size = len(word.text.split())
        aligned.append(
            TimedWord(" ".join(tokens[position : position + size]), word.start, word.end)
        )
        position += size
    return aligned
