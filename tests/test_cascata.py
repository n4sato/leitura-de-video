import json
import shutil
import subprocess

import pytest

import gemini
import ler_video


@pytest.fixture(autouse=True)
def sem_whisper_real(monkeypatch):
    # nos testes, nunca baixa modelo de verdade
    monkeypatch.setattr(ler_video.audio, 'whisper_disponivel', lambda: False)


@pytest.fixture
def video(tmp_path):
    if not shutil.which('ffmpeg'):
        pytest.skip('precisa de ffmpeg')
    v = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=320x240:d=6',
                    '-f', 'lavfi', '-i', 'sine=f=440:d=6', '-pix_fmt', 'yuv420p', '-shortest', str(v)], check=True)
    return v


def test_sem_chave_usa_local(monkeypatch, tmp_path, video, capsys):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    codigo = ler_video.main(['ler', str(video), '--quadros', '4', '--saida', str(tmp_path / 's')])
    assert codigo == 0
    assert (tmp_path / 's' / 'relatorio.md').exists()
    resultado = json.loads((tmp_path / 's' / 'resultado.json').read_text(encoding='utf-8'))
    assert resultado['modo'] == 'local' and resultado['dados']['quadros']


def test_gemini_sem_cota_cai_para_local(monkeypatch, tmp_path, video):
    monkeypatch.setenv('GEMINI_API_KEY', 'chave-falsa')

    def falha(*a, **k):
        raise gemini.ErroGemini('cota', 'HTTP 429')

    monkeypatch.setattr(ler_video, 'ler_com_gemini', falha)
    codigo = ler_video.main(['ler', str(video), '--quadros', '3', '--saida', str(tmp_path / 's')])
    resultado = json.loads((tmp_path / 's' / 'resultado.json').read_text(encoding='utf-8'))
    assert codigo == 0 and resultado['modo'] == 'local'
    assert any('cota' in a for a in resultado['avisos'])
    assert 'chave-falsa' not in json.dumps(resultado)


def test_modo_gemini_forcado_sem_chave_falha(monkeypatch, tmp_path, video, capsys):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    assert ler_video.main(['ler', str(video), '--modo', 'gemini', '--saida', str(tmp_path / 's')]) == 5


def test_link_que_nao_baixa_pede_navegador(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    monkeypatch.setattr(ler_video.local, 'comando_ytdlp', lambda: None)
    monkeypatch.setattr(ler_video.local, 'legenda_por_api_publica', lambda vid: None)
    codigo = ler_video.main(['ler', 'https://youtu.be/jNQXAC9IVRw', '--saida', str(tmp_path / 's')])
    assert codigo == 4
    assert 'modo-navegador' in capsys.readouterr().out


def test_tempos_invalidos(capsys, tmp_path, video):
    assert ler_video.main(['ler', str(video), '--inicio', '2:00', '--fim', '1:00']) == 2


def test_sem_legenda_usa_whisper(monkeypatch, tmp_path, video):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    monkeypatch.setattr(ler_video.audio, 'whisper_disponivel', lambda: True)
    visto = {}

    def transcrever(arquivo, modelo=None, deslocamento=0.0):
        visto['desloc'] = deslocamento
        return {'idioma': 'pt', 'modelo': 'small',
                'trechos': [{'inicio': deslocamento + 0.5, 'fim': deslocamento + 2, 'texto': 'troque a mangueira'}]}

    monkeypatch.setattr(ler_video.audio, 'transcrever', transcrever)
    codigo = ler_video.main(['ler', str(video), '--quadros', '3', '--inicio', '0:02', '--saida', str(tmp_path / 's')])
    assert codigo == 0
    resultado = json.loads((tmp_path / 's' / 'resultado.json').read_text(encoding='utf-8'))
    assert 'Whisper' in resultado['dados']['transcricao']['origem']
    assert resultado['oferecer_gemini'] is True
    assert visto['desloc'] == 2.0
    assert '[00:02] troque a mangueira' in (tmp_path / 's' / 'transcricao.md').read_text(encoding='utf-8')


def test_testar_chave_sem_chave(monkeypatch, capsys):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    assert ler_video.main(['testar-chave']) == 3
    assert 'configurar-gemini' in capsys.readouterr().out
