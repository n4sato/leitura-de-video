"""Modo local: metadados e legendas com yt-dlp, quadros com ffmpeg.

O próprio Claude lê os quadros (imagens) e a transcrição. Nada sai do computador
além do download do vídeo.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from fontes import relogio


class ErroLocal(Exception):
    pass


# ---------- ferramentas ----------

def comando_ytdlp() -> list[str] | None:
    caminho = shutil.which('yt-dlp')
    if caminho:
        return [caminho]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, '-m', 'yt_dlp']
    except ImportError:
        return None


def versao(cmd: list[str] | None, arg: str = '--version') -> str | None:
    if not cmd:
        return None
    try:
        saida = subprocess.run(cmd + [arg], capture_output=True, text=True, timeout=30,
                               encoding='utf-8', errors='replace')
        return (saida.stdout or saida.stderr).strip().splitlines()[0] if saida.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return None


def _rodar(cmd: list[str], timeout: float = 1800) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace')
    except subprocess.TimeoutExpired as exc:
        raise ErroLocal(f'o comando demorou demais: {cmd[0]}') from exc
    except OSError as exc:
        raise ErroLocal(f'não consegui rodar {cmd[0]}: {exc}') from exc


def _erro_curto(texto: str) -> str:
    linhas = [l for l in (texto or '').splitlines() if 'ERROR' in l or 'error' in l.lower()]
    return (linhas[-1] if linhas else (texto or '').strip()[-300:]).strip()[:400]


def _base_ytdlp(cookies: str | None) -> list[str]:
    cmd = comando_ytdlp()
    if not cmd:
        raise ErroLocal('yt-dlp não está instalado')
    extra = ['--no-playlist', '--no-warnings']
    if cookies:
        extra += ['--cookies-from-browser', cookies]
    return cmd + extra


# ---------- metadados e legendas ----------

def metadados(url: str, *, cookies: str | None = None) -> dict:
    res = _rodar(_base_ytdlp(cookies) + ['-J', '--skip-download', url], timeout=180)
    if res.returncode != 0:
        raise ErroLocal('yt-dlp não conseguiu ler o vídeo: ' + _erro_curto(res.stderr))
    dados = json.loads(res.stdout)
    capitulos = [{'inicio': c.get('start_time', 0), 'titulo': c.get('title', '')} for c in dados.get('chapters') or []]
    return {
        'titulo': dados.get('title'), 'canal': dados.get('uploader') or dados.get('channel'),
        'duracao': dados.get('duration'), 'data': dados.get('upload_date'),
        'descricao': (dados.get('description') or '')[:4000], 'capitulos': capitulos,
        'url': dados.get('webpage_url') or url,
        'legendas': sorted((dados.get('subtitles') or {}).keys()),
        'legendas_auto': sorted((dados.get('automatic_captions') or {}).keys()),
    }


def escolher_idioma(manuais: list[str], automaticas: list[str], preferidos=('pt-BR', 'pt', 'en')) -> tuple[str, bool] | None:
    """Escolhe a legenda: (código, é_automática).

    1. Legenda feita por gente, nos idiomas preferidos; senão a primeira que houver.
    2. Automática na fala original ('-orig'), que não é tradução de máquina.
    3. Automática nos idiomas preferidos.
    """
    def procura(lista):
        for pref in preferidos:
            if pref in lista:
                return pref
            parecidos = [c for c in lista if c.split('-')[0] == pref.split('-')[0]]
            if parecidos:
                return parecidos[0]
        return None

    manuais = [c for c in manuais if c != 'live_chat']
    if manuais:
        return (procura(manuais) or manuais[0]), False
    origs = [c for c in automaticas if c.endswith('-orig')]
    if origs:
        return origs[0], True
    achado = procura(automaticas)
    return (achado, True) if achado else None


def baixar_legenda(url: str, pasta: Path, idioma: str, automatica: bool, *, cookies: str | None = None) -> Path | None:
    pasta.mkdir(parents=True, exist_ok=True)
    cmd = _base_ytdlp(cookies) + ['--skip-download', '--sub-langs', idioma, '--sub-format', 'vtt/best',
                                  '-o', str(pasta / 'legenda.%(ext)s'), url]
    cmd.insert(len(cmd) - 1, '--write-auto-subs' if automatica else '--write-subs')
    res = _rodar(cmd, timeout=180)
    if res.returncode != 0:
        raise ErroLocal('não consegui baixar a legenda: ' + _erro_curto(res.stderr))
    achados = sorted(pasta.glob('legenda*.vtt'))
    return achados[0] if achados else None


_CUE = re.compile(r'(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})')


def _seg(h, m, s, ms) -> float:
    return int((h or '0:').rstrip(':')) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def ler_vtt(texto: str) -> list[dict]:
    """Converte VTT em trechos [{inicio, fim, texto}], tirando tags e repetições das legendas automáticas."""
    cues: list[tuple[float, float, list[str]]] = []
    for linha in texto.replace('\r\n', '\n').split('\n'):
        m = _CUE.search(linha)
        if m:
            g = m.groups()
            cues.append((_seg(*g[:4]), _seg(*g[4:]), []))
        elif cues:
            limpa = html.unescape(re.sub(r'<[^>]+>', '', linha)).strip()
            if limpa:
                cues[-1][2].append(limpa)
    trechos: list[dict] = []
    vistas: list[str] = []  # últimas linhas já usadas (as automáticas repetem a linha anterior)
    for inicio, fim, linhas in cues:
        novas = []
        for l in linhas:
            if l not in vistas[-3:] and l not in novas:
                novas.append(l)
        if not novas:
            continue
        vistas.extend(novas)
        trechos.append({'inicio': inicio, 'fim': fim, 'texto': ' '.join(novas)})
    return trechos


def agrupar(trechos: list[dict], janela: float = 30.0) -> list[dict]:
    """Junta trechos em blocos de ~30 s para leitura mais fácil."""
    grupos: list[dict] = []
    for t in trechos:
        if grupos and t['inicio'] - grupos[-1]['inicio'] < janela:
            grupos[-1]['texto'] += ' ' + t['texto']
            grupos[-1]['fim'] = t['fim']
        else:
            grupos.append(dict(t))
    return grupos


def transcricao_md(grupos: list[dict]) -> str:
    return '\n'.join(f"[{relogio(g['inicio'])}] {g['texto']}" for g in grupos)


def legenda_por_api_publica(video_id: str, preferidos=('pt-BR', 'pt', 'en')) -> tuple[list[dict], str, bool] | None:
    """Plano B para o YouTube: biblioteca youtube-transcript-api (MIT, sem chave).

    Lê a mesma legenda que aparece em "Mostrar transcrição". Funciona bem em PC de casa;
    em servidores na nuvem o YouTube costuma bloquear. Devolve (trechos, idioma, automática).
    """
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return None
    try:
        api = YouTubeTranscriptApi()
        lista = api.list(video_id)
        try:
            escolhida = lista.find_manually_created_transcript(list(preferidos))
        except Exception:  # noqa: BLE001
            try:
                escolhida = lista.find_transcript(list(preferidos))
            except Exception:  # noqa: BLE001
                escolhida = next(iter(lista))
        dados = escolhida.fetch()
        trechos = []
        for item in dados:
            texto = getattr(item, 'text', None) if not isinstance(item, dict) else item.get('text')
            inicio = getattr(item, 'start', None) if not isinstance(item, dict) else item.get('start')
            dur = getattr(item, 'duration', 0) if not isinstance(item, dict) else item.get('duration', 0)
            if texto and inicio is not None:
                trechos.append({'inicio': float(inicio), 'fim': float(inicio) + float(dur or 0),
                                'texto': html.unescape(texto.replace('\n', ' ')).strip()})
        return trechos, escolhida.language_code, bool(escolhida.is_generated)
    except Exception as exc:  # noqa: BLE001
        raise ErroLocal(f'youtube-transcript-api não conseguiu: {type(exc).__name__}') from None


def baixar_audio(url: str, pasta: Path, *, cookies: str | None = None) -> Path:
    """Baixa só o áudio (bem menor que o vídeo), para transcrever."""
    pasta.mkdir(parents=True, exist_ok=True)
    cmd = _base_ytdlp(cookies) + ['-f', 'ba/b', '-o', str(pasta / 'audio.%(ext)s'), url]
    res = _rodar(cmd, timeout=3600)
    if res.returncode != 0:
        raise ErroLocal('não consegui baixar o áudio: ' + _erro_curto(res.stderr))
    achados = [p for p in pasta.glob('audio.*') if p.suffix not in ('.part', '.ytdl')]
    if not achados:
        raise ErroLocal('o yt-dlp terminou mas não achei o áudio baixado')
    return max(achados, key=lambda p: p.stat().st_size)


# ---------- vídeo e quadros ----------

def baixar_video(url: str, pasta: Path, *, altura: int = 720, cookies: str | None = None) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    formato = f'bv*[height<={altura}]+ba/b[height<={altura}]/bv*+ba/b'
    cmd = _base_ytdlp(cookies) + ['-f', formato, '--merge-output-format', 'mp4',
                                  '-o', str(pasta / 'video.%(ext)s'), url]
    res = _rodar(cmd, timeout=3600)
    if res.returncode != 0:
        raise ErroLocal('não consegui baixar o vídeo: ' + _erro_curto(res.stderr))
    achados = [p for p in pasta.glob('video.*') if p.suffix not in ('.part', '.ytdl')]
    if not achados:
        raise ErroLocal('o yt-dlp terminou mas não achei o arquivo baixado')
    return max(achados, key=lambda p: p.stat().st_size)


def duracao(arquivo: Path) -> float | None:
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        return None
    res = _rodar([ffprobe, '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(arquivo)], 60)
    try:
        return float(res.stdout.strip())
    except ValueError:
        return None


def tempos_uniformes(inicio: float, fim: float, quantidade: int) -> list[float]:
    if fim <= inicio or quantidade <= 0:
        return [inicio]
    passo = (fim - inicio) / quantidade
    return [round(inicio + passo * (i + 0.5), 2) for i in range(quantidade)]


def tempos_de_cena(arquivo: Path, inicio: float, fim: float, limiar: float = 0.3) -> list[float]:
    """Pede ao ffmpeg os momentos em que a imagem muda bastante (troca de cena)."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise ErroLocal('ffmpeg não está instalado')
    cmd = [ffmpeg, '-hide_banner', '-nostats', '-ss', str(inicio), '-to', str(fim), '-i', str(arquivo),
           '-vf', f"scale=320:-2,select='gt(scene,{limiar})',showinfo", '-an', '-f', 'null', '-']
    res = _rodar(cmd, timeout=1800)
    # +0,3 s para cair dentro da cena nova, não no último quadro da anterior
    tempos = [inicio + float(m) + 0.3 for m in re.findall(r'pts_time:([0-9.]+)', res.stderr)]
    tempos = [t for t in tempos if t < fim]
    return sorted(set(round(t, 2) for t in tempos))


def escolher_tempos(cenas: list[float], inicio: float, fim: float, maximo: int) -> list[float]:
    """Mistura trocas de cena com uma grade fixa, sem passar do máximo."""
    base = tempos_uniformes(inicio, fim, max(4, maximo // 2))
    todos = sorted(set(base) | set(cenas))
    # tira tempos muito próximos (menos de 1,5 s)
    filtrados: list[float] = []
    for t in todos:
        if not filtrados or t - filtrados[-1] >= 1.5:
            filtrados.append(t)
    if len(filtrados) <= maximo:
        return filtrados
    passo = len(filtrados) / maximo
    return [filtrados[int(i * passo)] for i in range(maximo)]


LADO_MINIATURA = 16
LIMIAR_REPETIDO = 2.0  # diferença média por pixel (0-255) abaixo da qual dois quadros são "iguais"


def diferenca(a: bytes, b: bytes) -> float:
    if not a or len(a) != len(b):
        return float('inf')
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def miniaturas(arquivos: list[Path]) -> list[bytes]:
    """Reduz cada quadro a 16x16 RGB com o ffmpeg (sem bibliotecas extras). Falhou? lista vazia."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return []
    tamanho = LADO_MINIATURA * LADO_MINIATURA * 3
    saida = []
    for arq in arquivos:
        try:
            res = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(arq), '-vf',
                                  f'scale={LADO_MINIATURA}:{LADO_MINIATURA},format=rgb24', '-f', 'rawvideo', '-'],
                                 capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return []
        if res.returncode != 0 or len(res.stdout) != tamanho:
            return []
        saida.append(res.stdout)
    return saida


def tirar_repetidos(quadros: list[dict], limiar: float = LIMIAR_REPETIDO) -> tuple[list[dict], int]:
    """Apaga quadros quase iguais ao último mantido (slide parado, pessoa falando sem mudar a cena).

    Ideia da skill watch (MIT). Pode deixar passar mudanças pequenas de texto; use --manter-repetidos.
    """
    if len(quadros) < 2:
        return quadros, 0
    minis = miniaturas([Path(q['arquivo']) for q in quadros])
    if len(minis) != len(quadros):
        return quadros, 0
    mantidos, ultimo, removidos = [quadros[0]], minis[0], 0
    for q, m in zip(quadros[1:], minis[1:]):
        if diferenca(m, ultimo) <= limiar:
            removidos += 1
            try:
                Path(q['arquivo']).unlink()
            except OSError:
                pass
        else:
            mantidos.append(q)
            ultimo = m
    return mantidos, removidos


def extrair_quadros(arquivo: Path, pasta: Path, tempos: list[float], largura: int = 960) -> list[dict]:
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise ErroLocal('ffmpeg não está instalado')
    pasta.mkdir(parents=True, exist_ok=True)
    quadros = []
    for t in tempos:
        nome = f"quadro_{relogio(t).replace(':', '-')}.jpg"
        destino = pasta / nome
        res = _rodar([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(t), '-i', str(arquivo),
                      '-frames:v', '1', '-vf', f'scale={largura}:-2', '-q:v', '3', str(destino)], 120)
        if res.returncode == 0 and destino.exists() and destino.stat().st_size > 0:
            quadros.append({'tempo': relogio(t), 'segundos': t, 'arquivo': str(destino)})
    return quadros
