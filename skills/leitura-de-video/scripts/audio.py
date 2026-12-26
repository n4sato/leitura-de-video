"""Transcrição do áudio no próprio computador, grátis e sem chave.

Usa o faster-whisper (licença MIT), se estiver instalado:  pip install faster-whisper
Na primeira vez ele baixa o modelo escolhido do Hugging Face (small ≈ 0,5 GB) e depois
funciona sem internet. Nada do áudio sai do computador.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

MODELO_PADRAO = 'small'  # bom em português; 'base' é mais rápido, 'medium' é melhor e mais pesado


class ErroAudio(Exception):
    pass


def whisper_disponivel() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def modelo_do_ambiente() -> str:
    return (os.environ.get('LEITURA_VIDEO_WHISPER') or '').strip() or MODELO_PADRAO


def recortar_audio(arquivo: Path, destino: Path, inicio: float | None, fim: float | None) -> Path:
    """Extrai só o áudio (16 kHz, mono) do trecho pedido. Sem ffmpeg, devolve o arquivo original."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return arquivo
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y']
    if inicio:
        cmd += ['-ss', str(inicio)]
    if fim:
        cmd += ['-to', str(fim)]
    cmd += ['-i', str(arquivo), '-vn', '-ac', '1', '-ar', '16000', str(destino)]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if 'does not contain any stream' in (res.stderr or ''):
        raise ErroAudio('o vídeo não tem faixa de áudio')
    if res.returncode != 0 or not destino.exists():
        raise ErroAudio('não consegui extrair o áudio: ' + (res.stderr or '').strip()[-200:])
    return destino


def transcrever(arquivo: Path, *, modelo: str | None = None, idioma: str | None = None,
                deslocamento: float = 0.0, fabrica=None) -> dict:
    """Devolve {'idioma', 'trechos': [{inicio, fim, texto}]}.

    `deslocamento` soma o começo do recorte, para os tempos baterem com o vídeo original.
    `fabrica` existe só para os testes trocarem o modelo.
    """
    if fabrica is None:
        if not whisper_disponivel():
            raise ErroAudio('faster-whisper não está instalado (pip install faster-whisper)')
        from faster_whisper import WhisperModel

        def fabrica(nome):
            return WhisperModel(nome, device='cpu', compute_type='int8')
    nome = modelo or modelo_do_ambiente()
    try:
        motor = fabrica(nome)
    except Exception as exc:  # noqa: BLE001 - download bloqueado, modelo inexistente etc.
        raise ErroAudio(f'não consegui carregar o modelo Whisper "{nome}": {exc}'.strip()[:300]) from None
    try:
        segmentos, info = motor.transcribe(str(arquivo), language=idioma, vad_filter=True, beam_size=5)
        trechos = [{'inicio': s.start + deslocamento, 'fim': s.end + deslocamento, 'texto': s.text.strip()}
                   for s in segmentos if s.text.strip()]
    except Exception as exc:  # noqa: BLE001
        raise ErroAudio(f'a transcrição falhou: {exc}'[:300]) from None
    return {'idioma': getattr(info, 'language', idioma), 'trechos': trechos, 'modelo': nome}
