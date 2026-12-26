import shutil
import subprocess
from types import SimpleNamespace

import pytest

import audio


class MotorFalso:
    def __init__(self, nome):
        self.nome = nome

    def transcribe(self, caminho, **opcoes):
        assert opcoes['vad_filter'] is True
        segs = [SimpleNamespace(start=0.5, end=2.0, text=' olá pessoal '),
                SimpleNamespace(start=2.0, end=3.0, text='   '),
                SimpleNamespace(start=3.0, end=5.0, text='hoje vou trocar a válvula')]
        return iter(segs), SimpleNamespace(language='pt')


def test_transcrever_com_deslocamento(tmp_path):
    res = audio.transcrever(tmp_path / 'a.wav', modelo='base', deslocamento=60, fabrica=MotorFalso)
    assert res['idioma'] == 'pt' and res['modelo'] == 'base'
    assert res['trechos'] == [{'inicio': 60.5, 'fim': 62.0, 'texto': 'olá pessoal'},
                              {'inicio': 63.0, 'fim': 65.0, 'texto': 'hoje vou trocar a válvula'}]


def test_modelo_que_nao_carrega_vira_erro_claro(tmp_path):
    def quebra(nome):
        raise OSError('sem internet')
    with pytest.raises(audio.ErroAudio, match='não consegui carregar o modelo'):
        audio.transcrever(tmp_path / 'a.wav', fabrica=quebra)


def test_modelo_pelo_ambiente(monkeypatch):
    monkeypatch.setenv('LEITURA_VIDEO_WHISPER', 'medium')
    assert audio.modelo_do_ambiente() == 'medium'
    monkeypatch.delenv('LEITURA_VIDEO_WHISPER')
    assert audio.modelo_do_ambiente() == audio.MODELO_PADRAO


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='precisa de ffmpeg')
def test_recortar_audio(tmp_path):
    origem = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'sine=f=440:d=6', str(origem)], check=True)
    wav = audio.recortar_audio(origem, tmp_path / 'r.wav', 1, 3)
    assert wav.exists() and wav.stat().st_size > 1000


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='precisa de ffmpeg')
def test_video_sem_audio(tmp_path):
    origem = tmp_path / 'mudo.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=160x120:d=2',
                    '-pix_fmt', 'yuv420p', str(origem)], check=True)
    with pytest.raises(audio.ErroAudio, match='não tem faixa de áudio'):
        audio.recortar_audio(origem, tmp_path / 'r.wav', None, None)
