import shutil
from pathlib import Path
import subprocess

import pytest

import local

VTT_AUTO = """WEBVTT
Kind: captions
Language: pt

00:00:00.160 --> 00:00:02.990 align:start position:0%
 
olá<00:00:00.480><c> pessoal</c><00:00:00.800><c> hoje</c>

00:00:02.990 --> 00:00:03.000 align:start position:0%
olá pessoal hoje
 

00:00:03.000 --> 00:00:05.120 align:start position:0%
olá pessoal hoje
vou<00:00:03.400><c> mostrar</c><00:00:03.700><c> o</c><00:00:04.000><c> fogão</c>

00:00:35.000 --> 00:00:37.000
tchau &amp; até logo
"""


def test_ler_vtt_tira_tags_e_repeticoes():
    trechos = local.ler_vtt(VTT_AUTO)
    textos = [t['texto'] for t in trechos]
    assert textos == ['olá pessoal hoje', 'vou mostrar o fogão', 'tchau & até logo']
    assert trechos[0]['inicio'] == pytest.approx(0.16)


def test_agrupar_e_transcricao():
    grupos = local.agrupar(local.ler_vtt(VTT_AUTO), janela=30)
    assert len(grupos) == 2
    texto = local.transcricao_md(grupos)
    assert texto.splitlines()[0] == '[00:00] olá pessoal hoje vou mostrar o fogão'
    assert texto.splitlines()[1].startswith('[00:35]')


def test_escolher_idioma():
    assert local.escolher_idioma(['en', 'pt-BR'], []) == ('pt-BR', False)
    assert local.escolher_idioma(['es'], ['pt']) == ('es', False)
    # automática: prefere a fala original a uma tradução de máquina
    assert local.escolher_idioma([], ['pt', 'en-orig', 'en']) == ('en-orig', True)
    assert local.escolher_idioma([], ['fr', 'pt']) == ('pt', True)
    assert local.escolher_idioma([], []) is None
    assert local.escolher_idioma(['live_chat'], []) is None


def test_escolher_tempos_respeita_maximo_e_distancia():
    cenas = [1.0, 1.2, 1.4, 10.0, 10.5, 50.0]
    tempos = local.escolher_tempos(cenas, 0, 60, 10)
    assert len(tempos) <= 10
    assert all(b - a >= 1.5 for a, b in zip(tempos, tempos[1:]))
    assert tempos == sorted(tempos)


@pytest.mark.skipif(not shutil.which('ffmpeg') or not shutil.which('ffprobe'), reason='precisa de ffmpeg')
def test_quadros_de_video_sintetico(tmp_path):
    video = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=320x240:d=4',
                    '-f', 'lavfi', '-i', 'color=c=blue:s=320x240:d=4', '-filter_complex', '[0][1]concat=n=2:v=1:a=0',
                    '-pix_fmt', 'yuv420p', str(video)], check=True)
    assert local.duracao(video) == pytest.approx(8, abs=0.2)
    cenas = local.tempos_de_cena(video, 0, 8)
    assert any(3.9 < t < 4.8 for t in cenas)
    quadros = local.extrair_quadros(video, tmp_path / 'q', local.escolher_tempos(cenas, 0, 8, 6), largura=160)
    assert quadros and all(Path(q['arquivo']).exists() for q in quadros)


def test_diferenca_miniaturas():
    a = bytes([10] * 12)
    assert local.diferenca(a, a) == 0
    assert local.diferenca(a, bytes([20] * 12)) == 10
    assert local.diferenca(a, b'') == float('inf')


@pytest.mark.skipif(not shutil.which('ffmpeg') or not shutil.which('ffprobe'), reason='precisa de ffmpeg')
def test_tirar_repetidos(tmp_path):
    video = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=320x240:d=4',
                    '-f', 'lavfi', '-i', 'testsrc2=s=320x240:d=4', '-filter_complex', '[0][1]concat=n=2:v=1:a=0',
                    '-pix_fmt', 'yuv420p', str(video)], check=True)
    quadros = local.extrair_quadros(video, tmp_path / 'q', [0.5, 1.5, 2.5, 5.0], largura=160)
    mantidos, removidos = local.tirar_repetidos(quadros)
    assert removidos == 2  # três quadros vermelhos iguais viram um
    assert [q['tempo'] for q in mantidos] == ['00:00', '00:05']
    assert not Path(quadros[1]['arquivo']).exists()


def test_legenda_por_api_publica(monkeypatch):
    import sys
    import types

    class Transcricao:
        language_code = 'pt'
        is_generated = True

        def fetch(self):
            return [types.SimpleNamespace(text='olá\nmundo', start=1.0, duration=2.0)]

    class Lista:
        def find_manually_created_transcript(self, langs):
            raise LookupError

        def find_transcript(self, langs):
            return Transcricao()

    class Api:
        def list(self, vid):
            assert vid == 'jNQXAC9IVRw'
            return Lista()

    falso = types.ModuleType('youtube_transcript_api')
    falso.YouTubeTranscriptApi = Api
    monkeypatch.setitem(sys.modules, 'youtube_transcript_api', falso)
    trechos, idioma, auto = local.legenda_por_api_publica('jNQXAC9IVRw')
    assert trechos == [{'inicio': 1.0, 'fim': 3.0, 'texto': 'olá mundo'}]
    assert (idioma, auto) == ('pt', True)
