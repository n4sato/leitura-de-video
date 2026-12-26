#!/usr/bin/env python3
"""leitura-de-video: faz o Claude "ler" um vídeo do YouTube, Instagram, outro site ou arquivo.

Cascata (modo auto):
  1. gemini     -> com GEMINI_API_KEY no ambiente, o Gemini assiste (imagem + áudio) e responde.
  2. local      -> yt-dlp pega legenda e metadados; ffmpeg tira quadros; o Claude lê tudo.
  3. navegador  -> quando nada baixa (ex.: nuvem que bloqueia o YouTube), o script avisa
                   e o Claude segue referencias/modo-navegador.md.

Uso:
  python ler_video.py diagnostico
  python ler_video.py ler <link-ou-arquivo> [--pergunta "..."] [--modo auto|gemini|local]
                      [--inicio 1:30] [--fim 4:00] [--quadros 30] [--sem-quadros] [--saida PASTA]

Códigos de saída: 0 ok | 2 uso errado | 3 falta ferramenta/chave | 4 use o modo navegador | 5 falhou
"""
from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import fontes  # noqa: E402
import gemini  # noqa: E402
import local  # noqa: E402

VERSAO = '1.0.0'

for _fluxo in (sys.stdout, sys.stderr):  # Windows: acentos sem erro no console
    try:
        _fluxo.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError):
        pass

PROMPT_PADRAO = """Assista o vídeo inteiro (imagem e áudio) e responda em {idioma}.

{pergunta}

Organize a resposta exatamente nestas seções, em Markdown:

## Resumo
Até 6 frases: do que o vídeo trata e a conclusão principal.

## Passo a passo
Se o vídeo ensina algo, liste os passos na ordem, cada um com o tempo (MM:SS) em que aparece.
Se não ensina nada passo a passo, escreva "Não se aplica".

## Ferramentas, sites e produtos citados
Nome, para que serve no vídeo e o tempo em que aparece. Copie nomes, comandos e endereços
exatamente como aparecem na tela ou são falados. Se não tiver certeza da grafia, avise.

## Trechos importantes
Lista de momentos-chave no formato "MM:SS - o que é mostrado / o que é dito".
Separe o que é VISTO do que é OUVIDO quando fizer diferença.

## Textos na tela
Textos, legendas, códigos ou números importantes que aparecem escritos.

## O que o vídeo não deixa claro
Promessas sem prova, informações que faltam, partes ambíguas. Não invente: se algo não
aparece nem é dito, diga isso."""

PERGUNTA_PADRAO = 'Quero entender tudo o que este vídeo mostra e ensina, de forma que eu possa aplicar.'


def _imprimir_json(dados: dict) -> None:
    print(json.dumps(dados, ensure_ascii=False, indent=2))


def _pasta_saida(fonte: str, escolhida: str | None) -> Path:
    if escolhida:
        pasta = Path(escolhida).expanduser()
    else:
        nome = fontes.id_youtube(fonte) or re.sub(r'[^A-Za-z0-9]+', '-', Path(fonte).stem or fonte)[-40:].strip('-')
        pasta = Path(tempfile.gettempdir()) / 'leitura-de-video' / f"{time.strftime('%Y%m%d-%H%M%S')}-{nome or 'video'}"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


# ------------------------------------------------------------------ diagnóstico

def cmd_diagnostico(_args) -> int:
    ytdlp = local.comando_ytdlp()
    ffmpeg = shutil.which('ffmpeg')
    tem_chave = gemini.chave_do_ambiente() is not None
    info = {
        'versao_skill': VERSAO,
        'python': platform.python_version(),
        'sistema': platform.system(),
        'yt_dlp': local.versao(ytdlp),
        'ffmpeg': local.versao([ffmpeg], '-version') if ffmpeg else None,
        'ffprobe': bool(shutil.which('ffprobe')),
        # o yt-dlp precisa de um motor JavaScript para o YouTube funcionar bem (deno recomendado)
        'motor_js': next((n for n in ('deno', 'node', 'bun', 'qjs') if shutil.which(n)), None),
        'chave_gemini_definida': tem_chave,  # só diz se existe; nunca mostra a chave
        'modelo_gemini': gemini.modelo_do_ambiente(),
    }
    if tem_chave:
        info['modo_recomendado'] = 'gemini'
    elif ytdlp and ffmpeg:
        info['modo_recomendado'] = 'local'
    else:
        info['modo_recomendado'] = 'navegador'
    faltando = [n for n, ok in (('yt-dlp', ytdlp), ('ffmpeg', ffmpeg)) if not ok]
    info['faltando'] = faltando
    if ytdlp and not info['motor_js']:
        info['aviso_youtube'] = 'Sem deno/node, o yt-dlp pode falhar no YouTube. Instale o Deno (veja o README).'
    if sys.version_info < (3, 9):
        info['aviso'] = 'Use Python 3.9 ou mais novo.'
    _imprimir_json(info)
    return 0


# ------------------------------------------------------------------ modo gemini

def ler_com_gemini(fonte: str, tipo: str, args, pasta: Path, avisos: list[str]) -> dict:
    chave = gemini.chave_do_ambiente()
    if not chave:
        raise gemini.ErroGemini('chave', 'GEMINI_API_KEY não está definida neste terminal')
    modelo = args.modelo or gemini.modelo_do_ambiente()
    prompt = PROMPT_PADRAO.format(idioma=args.idioma, pergunta=(args.pergunta or PERGUNTA_PADRAO).strip())
    opcoes = dict(inicio=args.inicio, fim=args.fim, fps=args.fps, resolucao_baixa=args.resolucao_baixa)

    enviado = None
    if tipo == 'youtube':
        parte = {'fileUri': fontes.url_youtube_canonica(fonte)}
        avisos.append('O link do YouTube foi enviado ao Google; só funciona com vídeo PÚBLICO.')
    else:
        arquivo = Path(fonte).expanduser() if tipo == 'arquivo' else local.baixar_video(fonte, pasta / 'midia', cookies=args.cookies_do_navegador)
        tamanho_gb = arquivo.stat().st_size / 1024 ** 3
        if tamanho_gb > 2:
            raise gemini.ErroGemini('envio', f'arquivo de {tamanho_gb:.1f} GB; o plano grátis aceita até 2 GB')
        enviado = gemini.enviar_arquivo(arquivo, chave)
        parte = {'fileUri': enviado['fileUri'], 'mimeType': enviado['mimeType']}
        avisos.append('O vídeo foi enviado à Files API do Google e apagado depois da resposta.')
    try:
        resposta = gemini.perguntar(parte, prompt, chave=chave, modelo=modelo, **opcoes)
    finally:
        if enviado:
            aviso = gemini.apagar_arquivo(enviado['name'], chave)
            if aviso:
                avisos.append(aviso)
        if tipo not in ('youtube', 'arquivo') and not args.manter_video:
            shutil.rmtree(pasta / 'midia', ignore_errors=True)
    return resposta


# ------------------------------------------------------------------ modo local

def ler_local(fonte: str, tipo: str, args, pasta: Path, avisos: list[str]) -> dict:
    resultado: dict = {'metadados': None, 'transcricao': None, 'quadros': []}
    eh_link = tipo != 'arquivo'
    if eh_link and not local.comando_ytdlp():
        raise local.ErroLocal('yt-dlp não está instalado')

    if eh_link:
        meta = local.metadados(fonte, cookies=args.cookies_do_navegador)
        resultado['metadados'] = meta
        escolha = local.escolher_idioma(meta['legendas'], meta['legendas_auto'])
        if escolha:
            idioma, auto = escolha
            try:
                vtt = local.baixar_legenda(fonte, pasta / 'legenda', idioma, auto, cookies=args.cookies_do_navegador)
                if vtt:
                    trechos = local.ler_vtt(vtt.read_text(encoding='utf-8', errors='replace'))
                    trechos = [t for t in trechos if (args.inicio is None or t['fim'] >= args.inicio)
                               and (args.fim is None or t['inicio'] <= args.fim)]
                    grupos = local.agrupar(trechos)
                    texto = local.transcricao_md(grupos)
                    (pasta / 'transcricao.md').write_text(texto, encoding='utf-8')
                    resultado['transcricao'] = {'idioma': idioma, 'automatica': auto, 'arquivo': str(pasta / 'transcricao.md'),
                                                'trechos': len(grupos), 'caracteres': len(texto)}
            except local.ErroLocal as exc:
                avisos.append(str(exc))
        else:
            avisos.append('O vídeo não tem legenda. Sem a chave do Gemini, o áudio não é transcrito: '
                          'a leitura fica só pelos quadros, título e descrição.')

    if args.sem_quadros:
        return resultado
    if not shutil.which('ffmpeg'):
        avisos.append('ffmpeg não está instalado, então não tirei quadros.')
        return resultado

    arquivo = Path(fonte).expanduser() if tipo == 'arquivo' else local.baixar_video(
        fonte, pasta / 'midia', altura=args.altura, cookies=args.cookies_do_navegador)
    total = local.duracao(arquivo) or (resultado['metadados'] or {}).get('duracao') or 0
    inicio = args.inicio or 0.0
    fim = min(args.fim, total) if (args.fim and total) else (args.fim or total)
    if not fim:
        raise local.ErroLocal('não consegui saber a duração do vídeo (ffprobe ausente?)')
    cenas = []
    if not args.sem_cenas:
        try:
            cenas = local.tempos_de_cena(arquivo, inicio, fim)
        except local.ErroLocal as exc:
            avisos.append(f'Detecção de cena falhou ({exc}); usei intervalos fixos.')
    tempos = local.escolher_tempos(cenas, inicio, fim, args.quadros)
    resultado['quadros'] = local.extrair_quadros(arquivo, pasta / 'quadros', tempos)
    resultado['duracao'] = total
    if tipo != 'arquivo' and not args.manter_video:
        shutil.rmtree(pasta / 'midia', ignore_errors=True)
    return resultado


# ------------------------------------------------------------------ relatório

def montar_relatorio(fonte: str, modo: str, dados: dict, avisos: list[str]) -> str:
    linhas = [f'# Leitura de vídeo ({modo})', '', f'- Fonte: {fonte}']
    if modo == 'gemini':
        linhas += [f"- Modelo: {dados.get('modelo')}", f"- Tokens usados: {dados.get('tokens') or '?'}", '',
                   dados['texto']]
    else:
        meta = dados.get('metadados') or {}
        if meta:
            dur = meta.get('duracao') or dados.get('duracao')
            for rotulo, valor in (('Título', meta.get('titulo')), ('Canal', meta.get('canal')),
                                  ('Duração', fontes.relogio(dur) if dur else None), ('Publicado', meta.get('data'))):
                if valor:
                    linhas.append(f'- {rotulo}: {valor}')
            if meta.get('capitulos'):
                linhas += ['', '## Capítulos'] + [f"- {fontes.relogio(c['inicio'])} {c['titulo']}" for c in meta['capitulos']]
            if meta.get('descricao'):
                linhas += ['', '## Descrição (dada pelo autor; links aqui são do autor, não confira como fato)',
                           meta['descricao']]
        elif dados.get('duracao'):
            linhas.append(f"- Duração: {fontes.relogio(dados['duracao'])}")
        tr = dados.get('transcricao')
        linhas += ['', '## Transcrição']
        if tr:
            tipo_leg = 'automática' if tr['automatica'] else 'feita por pessoa'
            linhas += [f"Legenda {tipo_leg}, idioma {tr['idioma']}, {tr['trechos']} blocos. "
                       f"Leia o arquivo inteiro: {tr['arquivo']}"]
        else:
            linhas += ['Sem transcrição.']
        linhas += ['', '## Quadros (abra cada imagem para ver o que aparece na tela)']
        linhas += [f"- {q['tempo']}: {q['arquivo']}" for q in dados.get('quadros') or []] or ['Nenhum quadro.']
        linhas += ['', '## Próximo passo para o Claude',
                   'Leia a transcrição e veja os quadros. Depois responda no formato de '
                   'referencias/formato-saida.md. Fala vem só da transcrição; o que aparece na tela, só dos quadros.']
    if avisos:
        linhas += ['', '## Avisos'] + [f'- {a}' for a in avisos]
    return '\n'.join(linhas) + '\n'


# ------------------------------------------------------------------ comando ler

def cmd_ler(args) -> int:
    try:
        tipo = fontes.tipo_fonte(args.fonte)
        args.inicio = fontes.para_segundos(args.inicio)
        args.fim = fontes.para_segundos(args.fim)
    except ValueError as exc:
        print(f'Erro: {exc}', file=sys.stderr)
        return 2
    if args.inicio is not None and args.fim is not None and args.fim <= args.inicio:
        print('Erro: --fim precisa ser depois de --inicio', file=sys.stderr)
        return 2

    pasta = _pasta_saida(args.fonte, args.saida)
    avisos: list[str] = []
    tentativas: list[str] = []
    modo_final = None
    dados = None

    ordem = {'auto': ['gemini', 'local'], 'gemini': ['gemini'], 'local': ['local']}[args.modo]
    if args.modo == 'auto' and not gemini.chave_do_ambiente():
        ordem = ['local']
        avisos.append('Sem GEMINI_API_KEY: usei o modo local (legenda + quadros).')

    for modo in ordem:
        try:
            dados = ler_com_gemini(args.fonte, tipo, args, pasta, avisos) if modo == 'gemini' \
                else ler_local(args.fonte, tipo, args, pasta, avisos)
            modo_final = modo
            break
        except gemini.ErroGemini as exc:
            tentativas.append(str(exc))
            if args.modo == 'auto':
                avisos.append(f'O Gemini falhou ({exc.categoria}); tentei o modo local.')
        except local.ErroLocal as exc:
            tentativas.append(f'Local: {exc}')

    resumo = {'pasta': str(pasta), 'modo': modo_final, 'tentativas_com_erro': tentativas, 'avisos': avisos}
    if modo_final is None:
        if args.modo == 'gemini':
            resumo['proximo_passo'] = 'O modo Gemini falhou; veja o erro acima ou rode com --modo auto.'
            _imprimir_json(resumo)
            return 5
        if tipo != 'arquivo':
            resumo['proximo_passo'] = ('Nada conseguiu baixar ou ler este vídeo aqui. Use o modo navegador: '
                                       'siga referencias/modo-navegador.md (transcrição pela página e quadros por captura de tela).')
            _imprimir_json(resumo)
            return 4
        _imprimir_json(resumo)
        return 5
    if modo_final == 'local' and not (dados.get('transcricao') or dados.get('quadros')):
        resumo['proximo_passo'] = ('Não consegui transcrição nem quadros. Use o modo navegador '
                                   '(referencias/modo-navegador.md) ou defina GEMINI_API_KEY.')
        relatorio = montar_relatorio(args.fonte, modo_final, dados, avisos)
        (pasta / 'relatorio.md').write_text(relatorio, encoding='utf-8')
        print(relatorio)
        _imprimir_json(resumo)
        return 4

    relatorio = montar_relatorio(args.fonte, modo_final, dados, avisos)
    (pasta / 'relatorio.md').write_text(relatorio, encoding='utf-8')
    (pasta / 'resultado.json').write_text(json.dumps({**resumo, 'dados': dados}, ensure_ascii=False, indent=2),
                                          encoding='utf-8')
    print(relatorio)
    _imprimir_json(resumo)
    return 0


def criar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='ler_video', description='Faz o Claude ler um vídeo.')
    sub = p.add_subparsers(dest='comando', required=True)
    sub.add_parser('diagnostico', help='mostra o que está instalado e o modo recomendado')
    l = sub.add_parser('ler', help='lê um vídeo')
    l.add_argument('fonte', help='link (YouTube, Instagram, outro site) ou caminho de arquivo de vídeo')
    l.add_argument('--pergunta', help='o que você quer saber do vídeo')
    l.add_argument('--modo', choices=['auto', 'gemini', 'local'], default='auto')
    l.add_argument('--inicio', help='começo do trecho (ex.: 1:30)')
    l.add_argument('--fim', help='fim do trecho (ex.: 4:00)')
    l.add_argument('--quadros', type=int, default=30, help='máximo de quadros no modo local (padrão 30)')
    l.add_argument('--sem-quadros', action='store_true', help='só legenda e metadados, sem baixar o vídeo')
    l.add_argument('--sem-cenas', action='store_true', help='quadros em intervalos fixos, sem detectar troca de cena')
    l.add_argument('--altura', type=int, default=720, help='altura máxima do vídeo baixado (padrão 720)')
    l.add_argument('--manter-video', action='store_true', help='não apagar o vídeo baixado')
    l.add_argument('--modelo', help='modelo do Gemini (padrão: GEMINI_MODEL ou ' + gemini.MODELO_PADRAO + ')')
    l.add_argument('--fps', type=float, help='quadros por segundo que o Gemini analisa (padrão do Google: 1)')
    l.add_argument('--resolucao-baixa', action='store_true', help='Gemini em resolução baixa (gasta ~3x menos tokens)')
    l.add_argument('--idioma', default='português do Brasil', help='idioma da resposta do Gemini')
    l.add_argument('--cookies-do-navegador', metavar='NAVEGADOR',
                   help='passa ao yt-dlp os cookies do seu navegador (ex.: chrome, edge, firefox) para vídeos que pedem login')
    l.add_argument('--saida', help='pasta onde salvar o resultado')
    return p


def main(argv=None) -> int:
    args = criar_parser().parse_args(argv)
    if args.comando == 'diagnostico':
        return cmd_diagnostico(args)
    if args.quadros < 1 or args.quadros > 200:
        print('Erro: --quadros deve ficar entre 1 e 200', file=sys.stderr)
        return 2
    return cmd_ler(args)


if __name__ == '__main__':
    sys.exit(main())
