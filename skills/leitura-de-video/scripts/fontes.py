"""Identifica a fonte do vídeo e converte tempos. Só biblioteca padrão."""
from __future__ import annotations

import re
from pathlib import Path

_YOUTUBE = re.compile(
    r'^https?://(?:(?:www\.|m\.|music\.)?youtube\.com/(?:watch\?\S*\bv=|shorts/|live/|embed/)|youtu\.be/)'
    r'([A-Za-z0-9_-]{11})', re.I)
_INSTAGRAM = re.compile(r'^https?://(?:www\.)?instagram\.com/(?:reel|reels|p|tv)/', re.I)
_TEMPO = re.compile(r'^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:[.,](\d+))?$')

EXTENSOES_VIDEO = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.mpeg', '.mpg', '.wmv', '.3gp', '.flv', '.m4v'}


def id_youtube(fonte: str) -> str | None:
    m = _YOUTUBE.match((fonte or '').strip())
    return m.group(1) if m else None


def tipo_fonte(fonte: str) -> str:
    """Devolve 'youtube', 'instagram', 'url' ou 'arquivo'. Erro se não reconhecer."""
    fonte = (fonte or '').strip()
    if id_youtube(fonte):
        return 'youtube'
    if _INSTAGRAM.match(fonte):
        return 'instagram'
    if re.match(r'^https?://', fonte, re.I):
        return 'url'
    caminho = Path(fonte).expanduser()
    if caminho.is_file():
        return 'arquivo'
    raise ValueError(f'não encontrei o arquivo nem reconheci um link: {fonte!r}')


def url_youtube_canonica(fonte: str) -> str:
    vid = id_youtube(fonte)
    return f'https://www.youtube.com/watch?v={vid}' if vid else fonte


def para_segundos(valor: str | float | int | None) -> float | None:
    """Aceita '90', '1:30', '01:02:03' ou '1:30.5'."""
    if valor is None or valor == '':
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if re.fullmatch(r'\d+(?:[.,]\d+)?', texto):
        return float(texto.replace(',', '.'))
    m = _TEMPO.match(texto)
    if not m:
        raise ValueError(f'tempo inválido: {valor!r} (use 90, 1:30 ou 1:02:03)')
    h, mi, s, frac = m.groups()
    total = int(h or 0) * 3600 + int(mi) * 60 + int(s)
    return total + (float('0.' + frac) if frac else 0.0)


def relogio(segundos: float) -> str:
    """Formata como MM:SS ou H:MM:SS."""
    seg = int(max(0, segundos))
    h, resto = divmod(seg, 3600)
    m, s = divmod(resto, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'
