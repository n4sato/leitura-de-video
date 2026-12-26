import json
import shutil
import subprocess

import pytest

import gemini
import ler_video


@pytest.fixture
def video(tmp_path):
    if not shutil.which('ffmpeg'):
        pytest.skip('precisa de ffmpeg')
    v = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=320x240:d=6',
                    '-pix_fmt', 'yuv420p', str(v)], check=True)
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
    codigo = ler_video.main(['ler', 'https://youtu.be/jNQXAC9IVRw', '--saida', str(tmp_path / 's')])
    assert codigo == 4
    assert 'modo-navegador' in capsys.readouterr().out


def test_tempos_invalidos(capsys, tmp_path, video):
    assert ler_video.main(['ler', str(video), '--inicio', '2:00', '--fim', '1:00']) == 2
