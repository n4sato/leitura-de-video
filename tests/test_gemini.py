import io
import json
from urllib.error import HTTPError

import pytest

import gemini

CHAVE = 'chave-falsa-de-teste-123'


class RespostaFalsa:
    def __init__(self, corpo, status=200, headers=None):
        self._corpo = json.dumps(corpo).encode() if not isinstance(corpo, bytes) else corpo
        self.status = status
        self.headers = headers or {}

    def read(self):
        return self._corpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_chave_so_do_ambiente(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GOOGLE_API_KEY', raising=False)
    assert gemini.chave_do_ambiente() is None
    monkeypatch.setenv('GOOGLE_API_KEY', ' abc ')
    assert gemini.chave_do_ambiente() == 'abc'


def test_montar_pedido_youtube_com_recorte():
    corpo = gemini.montar_pedido({'fileUri': 'https://www.youtube.com/watch?v=x'}, 'resuma',
                                 inicio=90, fim=120.2, fps=0.5, resolucao_baixa=True)
    parte = corpo['contents'][0]['parts'][0]
    assert parte['fileData']['fileUri'].startswith('https://www.youtube.com')
    assert parte['videoMetadata'] == {'startOffset': '90s', 'endOffset': '121s', 'fps': 0.5}
    assert corpo['generationConfig']['mediaResolution'] == 'MEDIA_RESOLUTION_LOW'
    assert corpo['contents'][0]['parts'][1] == {'text': 'resuma'}


def test_perguntar_le_texto_e_manda_chave_no_cabecalho(monkeypatch):
    visto = {}

    def falso(pedido, timeout):
        visto['url'] = pedido.full_url
        visto['chave'] = pedido.get_header('X-goog-api-key')
        return RespostaFalsa({'candidates': [{'content': {'parts': [{'text': '## Resumo\nok'}]}}],
                              'usageMetadata': {'totalTokenCount': 1234}})

    monkeypatch.setattr(gemini, 'urlopen', falso)
    r = gemini.perguntar({'fileUri': 'u'}, 'p', chave=CHAVE, modelo='gemini-teste')
    assert r == {'texto': '## Resumo\nok', 'modelo': 'gemini-teste', 'tokens': 1234}
    assert visto['url'].endswith('/v1beta/models/gemini-teste:generateContent')
    assert CHAVE not in visto['url']  # a chave nunca vai na URL
    assert visto['chave'] == CHAVE


@pytest.mark.parametrize('codigo,categoria', [(429, 'cota'), (403, 'chave'), (400, 'recusado'), (503, 'servidor')])
def test_erros_viram_categorias_sem_vazar_chave(monkeypatch, codigo, categoria):
    def falso(pedido, timeout):
        corpo = json.dumps({'error': {'message': f'problema com {CHAVE}'}}).encode()
        raise HTTPError(pedido.full_url, codigo, 'x', {}, io.BytesIO(corpo))

    monkeypatch.setattr(gemini, 'urlopen', falso)
    with pytest.raises(gemini.ErroGemini) as erro:
        gemini.perguntar({'fileUri': 'u'}, 'p', chave=CHAVE, modelo='m')
    assert erro.value.categoria == categoria
    assert CHAVE not in str(erro.value)


def test_resposta_bloqueada(monkeypatch):
    monkeypatch.setattr(gemini, 'urlopen', lambda p, timeout: RespostaFalsa({'promptFeedback': {'blockReason': 'SAFETY'}}))
    with pytest.raises(gemini.ErroGemini, match='SAFETY'):
        gemini.perguntar({'fileUri': 'u'}, 'p', chave=CHAVE, modelo='m')


def test_enviar_arquivo_espera_active(monkeypatch, tmp_path):
    video = tmp_path / 'v.mp4'
    video.write_bytes(b'0' * 100)
    respostas = iter([
        RespostaFalsa(b'{}', headers={'X-Goog-Upload-URL': 'https://upload.exemplo/sessao'}),
        RespostaFalsa({'file': {'name': 'files/abc', 'uri': 'https://g/files/abc', 'state': 'PROCESSING'}}),
        RespostaFalsa({'name': 'files/abc', 'uri': 'https://g/files/abc', 'state': 'ACTIVE', 'mimeType': 'video/mp4'}),
    ])
    monkeypatch.setattr(gemini, 'urlopen', lambda p, timeout: next(respostas))
    info = gemini.enviar_arquivo(video, CHAVE, dormir=lambda s: None)
    assert info == {'name': 'files/abc', 'fileUri': 'https://g/files/abc', 'mimeType': 'video/mp4'}


def test_testar_chave(monkeypatch):
    visto = {}

    def falso(pedido, timeout):
        visto['url'] = pedido.full_url
        visto['metodo'] = pedido.get_method()
        return RespostaFalsa({'displayName': 'Gemini Teste', 'inputTokenLimit': 1048576})

    monkeypatch.setattr(gemini, 'urlopen', falso)
    info = gemini.testar_chave(CHAVE, 'gemini-teste')
    assert info == {'nome_exibido': 'Gemini Teste', 'limite_entrada_tokens': 1048576}
    assert visto['metodo'] == 'GET' and visto['url'].endswith('/v1beta/models/gemini-teste')
