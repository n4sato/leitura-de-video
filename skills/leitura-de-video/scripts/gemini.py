"""Modo Gemini: o Gemini assiste o vídeo (imagem + áudio) e responde.

Usa a API generateContent do Google, só com biblioteca padrão.
A chave vem SOMENTE da variável de ambiente GEMINI_API_KEY (ou GOOGLE_API_KEY),
vai no cabeçalho x-goog-api-key e é apagada de qualquer mensagem de erro.
"""
from __future__ import annotations

import json
import mimetypes
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API = 'https://generativelanguage.googleapis.com'
MODELO_PADRAO = 'gemini-3.8-flash'
VARIAVEIS_CHAVE = ('GEMINI_API_KEY', 'GOOGLE_API_KEY')

DICAS = {
    'chave': 'confira a variável GEMINI_API_KEY (crie uma chave grátis em https://aistudio.google.com/apikey)',
    'cota': 'a chave atingiu o limite do plano (por minuto ou por dia); espere ou troque de modelo com GEMINI_MODEL',
    'recusado': 'o Gemini recusou o pedido; o vídeo pode ser privado, não listado, longo demais ou o modelo não existe',
    'servidor': 'erro no servidor do Google; tente de novo em instantes',
    'rede': 'não consegui falar com generativelanguage.googleapis.com; confira internet, proxy ou firewall',
    'resposta': 'o Gemini respondeu algo que esta versão não sabe ler',
    'envio': 'não consegui enviar o vídeo para a Files API do Gemini',
}


class ErroGemini(Exception):
    def __init__(self, categoria: str, detalhe: str):
        self.categoria = categoria
        super().__init__(f'Gemini ({categoria}): {DICAS[categoria]}. Detalhe: {detalhe or "nenhum"}')


def chave_do_ambiente() -> str | None:
    for nome in VARIAVEIS_CHAVE:
        valor = (os.environ.get(nome) or '').strip()
        if valor:
            return valor
    return None


def modelo_do_ambiente() -> str:
    return (os.environ.get('GEMINI_MODEL') or '').strip() or MODELO_PADRAO


def _limpa(texto: str, chave: str | None) -> str:
    texto = (texto or '').replace('\n', ' ').strip()[:600]
    return texto.replace(chave, '[chave oculta]') if chave else texto


def _mensagem_erro(corpo: bytes) -> str:
    texto = corpo.decode('utf-8', errors='replace')
    try:
        dados = json.loads(texto)
        if isinstance(dados, list) and dados:
            dados = dados[0]
        return str(dados['error']['message'])
    except (ValueError, KeyError, TypeError):
        return texto


def _chamar(metodo: str, url: str, chave: str, *, dados=None, cabecalhos=None, timeout: float = 120.0):
    pedido = Request(url, data=dados, method=metodo, headers={'x-goog-api-key': chave, **(cabecalhos or {})})
    try:
        with urlopen(pedido, timeout=timeout) as resposta:
            return resposta.status, {k.lower(): v for k, v in resposta.headers.items()}, resposta.read()
    except HTTPError as exc:
        msg = _mensagem_erro(exc.read())
        if exc.code in (401, 403) or 'api key' in msg.lower():
            cat = 'chave'
        elif exc.code == 429:
            cat = 'cota'
        elif exc.code >= 500:
            cat = 'servidor'
        else:
            cat = 'recusado'
        raise ErroGemini(cat, _limpa(f'HTTP {exc.code}: {msg}', chave)) from None
    except (URLError, TimeoutError, OSError) as exc:
        raise ErroGemini('rede', _limpa(f'{type(exc).__name__}: {getattr(exc, "reason", exc)}', chave)) from None


def montar_pedido(parte_video: dict, prompt: str, *, inicio=None, fim=None, fps=None, resolucao_baixa=False) -> dict:
    """Monta o corpo do generateContent. Recorte e fps vão em videoMetadata."""
    meta = {}
    if inicio is not None:
        meta['startOffset'] = f'{int(inicio)}s'
    if fim is not None:
        meta['endOffset'] = f'{int(fim + 0.999)}s'
    if fps:
        meta['fps'] = fps
    parte = {'fileData': parte_video}
    if meta:
        parte['videoMetadata'] = meta
    corpo = {'contents': [{'role': 'user', 'parts': [parte, {'text': prompt}]}]}
    if resolucao_baixa:
        corpo['generationConfig'] = {'mediaResolution': 'MEDIA_RESOLUTION_LOW'}
    return corpo


def perguntar(parte_video: dict, prompt: str, *, chave: str, modelo: str, timeout: float = 900.0, **opcoes) -> dict:
    corpo = montar_pedido(parte_video, prompt, **opcoes)
    url = f'{API}/v1beta/models/{modelo}:generateContent'
    _, _, bruto = _chamar('POST', url, chave, dados=json.dumps(corpo).encode('utf-8'),
                          cabecalhos={'Content-Type': 'application/json'}, timeout=timeout)
    try:
        dados = json.loads(bruto)
        candidatos = dados.get('candidates') or []
        textos = [p['text'] for c in candidatos for p in (c.get('content') or {}).get('parts', []) if p.get('text')]
        uso = dados.get('usageMetadata') or {}
    except (ValueError, AttributeError, TypeError):
        raise ErroGemini('resposta', _limpa(bruto[:300].decode('utf-8', 'replace'), chave)) from None
    if not textos:
        motivo = (dados.get('promptFeedback') or {}).get('blockReason') or (
            candidatos[0].get('finishReason') if candidatos else 'sem candidatos')
        raise ErroGemini('resposta', f'resposta sem texto (motivo: {motivo})')
    return {'texto': '\n'.join(textos).strip(), 'modelo': modelo, 'tokens': uso.get('totalTokenCount')}


def enviar_arquivo(caminho: Path, chave: str, *, espera_max: float = 900.0, intervalo: float = 3.0,
                   dormir=time.sleep) -> dict:
    """Envia um vídeo local pela Files API e espera ficar ACTIVE."""
    caminho = Path(caminho)
    tamanho = caminho.stat().st_size
    if tamanho == 0:
        raise ErroGemini('envio', f'{caminho.name} está vazio')
    tipo = mimetypes.guess_type(caminho.name)[0] or ''
    tipo = tipo if tipo.startswith('video/') else 'video/mp4'
    _, cab, _ = _chamar('POST', f'{API}/upload/v1beta/files', chave,
                        dados=json.dumps({'file': {'display_name': 'leitura-de-video'}}).encode('utf-8'),
                        cabecalhos={'X-Goog-Upload-Protocol': 'resumable', 'X-Goog-Upload-Command': 'start',
                                    'X-Goog-Upload-Header-Content-Length': str(tamanho),
                                    'X-Goog-Upload-Header-Content-Type': tipo,
                                    'Content-Type': 'application/json'})
    sessao = cab.get('x-goog-upload-url')
    if not sessao:
        raise ErroGemini('envio', 'a Files API não devolveu o endereço de envio')
    with caminho.open('rb') as fluxo:
        _, _, bruto = _chamar('POST', sessao, chave, dados=fluxo, timeout=3600.0,
                              cabecalhos={'Content-Length': str(tamanho), 'X-Goog-Upload-Offset': '0',
                                          'X-Goog-Upload-Command': 'upload, finalize'})
    try:
        info = json.loads(bruto)['file']
        esperado = 0.0
        while info.get('state') == 'PROCESSING':
            if esperado >= espera_max:
                apagar_arquivo(info['name'], chave)
                raise ErroGemini('envio', f'ainda processando depois de {int(espera_max)} s')
            dormir(intervalo)
            esperado += intervalo
            info = json.loads(_chamar('GET', f"{API}/v1beta/{info['name']}", chave)[2])
        if info.get('state') != 'ACTIVE':
            apagar_arquivo(info['name'], chave)
            raise ErroGemini('envio', f"estado do arquivo: {info.get('state')}")
        return {'name': info['name'], 'fileUri': info['uri'], 'mimeType': info.get('mimeType') or tipo}
    except (ValueError, KeyError, TypeError):
        raise ErroGemini('envio', 'resposta ilegível da Files API') from None


def apagar_arquivo(nome: str, chave: str) -> str | None:
    """Apaga o vídeo enviado. Nunca deixa um erro aqui esconder o resultado."""
    try:
        _chamar('DELETE', f'{API}/v1beta/{nome}', chave)
        return None
    except Exception as exc:  # noqa: BLE001
        return f'Não consegui apagar {nome} no Google ({exc}); ele expira sozinho em até 48 h.'


def testar_chave(chave: str, modelo: str) -> dict:
    """Confere chave e modelo pedindo os dados do modelo (não gasta cota de geração)."""
    nome = modelo if modelo.startswith('models/') else f'models/{modelo}'
    _, _, bruto = _chamar('GET', f'{API}/v1beta/{nome}', chave, timeout=30)
    try:
        dados = json.loads(bruto)
    except ValueError:
        raise ErroGemini('resposta', 'resposta ilegível ao conferir o modelo') from None
    return {'nome_exibido': dados.get('displayName'), 'limite_entrada_tokens': dados.get('inputTokenLimit')}
