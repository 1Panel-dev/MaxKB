# coding=utf-8
"""
@project: MaxKB
@Author：虎
@file： mark_chunk_handle.py
@date：2024/7/23 16:52
@desc:
"""

from typing import List

from common.chunk.i_chunk_handle import IChunkHandle

# Sentence-ending marks a chunk may end at; the mark counts towards chunk_size.
SPLIT_MARKS = "。 .！;；!\n|\\"


class MarkChunkHandle(IChunkHandle):
    def handle(self, chunk_list: List[str], chunk_size: int = 256):
        result = []
        for chunk in chunk_list:
            result.extend(self._split_chunk(chunk, chunk_size))
        return result

    @staticmethod
    def _split_chunk(chunk: str, chunk_size: int) -> List[str]:
        if chunk_size is None or chunk_size <= 0:
            stripped = chunk.strip()
            return [stripped] if stripped else []

        pieces = []
        remaining = chunk
        while len(remaining) > chunk_size:
            window = remaining[:chunk_size]
            # Split after the last sentence mark inside the window, scanning
            # left to right. Collecting regex matches first and the gaps
            # between them afterwards (the previous implementation) moved
            # gap text behind later matches, scrambling chunk order, and
            # allowed chunks of chunk_size + 1 characters.
            split_at = max(window.rfind(mark) for mark in SPLIT_MARKS)
            if split_at <= 0:
                piece, remaining = window, remaining[chunk_size:]
            else:
                piece, remaining = remaining[: split_at + 1], remaining[split_at + 1 :]
            if piece.strip():
                pieces.append(piece.strip())
        if remaining.strip():
            pieces.append(remaining.strip())
        return pieces
