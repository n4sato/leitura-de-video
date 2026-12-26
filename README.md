# Leitura de vídeo para o Claude

Skill em português que faz o Claude **ler vídeos**: YouTube, Instagram/Reels, TikTok, outros sites ou um
arquivo do seu computador. Você manda o link, e ele devolve resumo, passo a passo, ferramentas citadas e
os trechos importantes com o tempo (`MM:SS`).

Funciona no **Claude Code** (Windows, macOS e Linux) e tem um modo de reserva para o **Claude no navegador**.

## Como funciona

A skill tenta três caminhos, nesta ordem:

| # | Caminho | Precisa de | O que entrega |
|---|---|---|---|
| 1 | **Gemini** | Chave grátis do Gemini na variável `GEMINI_API_KEY` | O Gemini assiste o vídeo com **imagem e áudio** e responde organizado. O link do YouTube vai direto ao Google, sem baixar nada. |
| 2 | **Local** | `yt-dlp` e `ffmpeg` | Baixa legenda e metadados, tira quadros nas trocas de cena e o **Claude** lê tudo. Não ouve áudio sem legenda. |
| 3 | **Navegador** | Um navegador que o Claude controle, ou você colando a transcrição | Para quando nada baixa (ex.: computadores na nuvem que bloqueiam o YouTube). |

Se o Gemini falhar (sem cota, vídeo privado, sem internet), a skill cai sozinha para o modo local.

## Instalação no Windows

### 1. Programas

Abra o **PowerShell** e rode:

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
winget install -e --id DenoLand.Deno
```

Feche e abra o PowerShell de novo, depois:

```powershell
py -m pip install -U "yt-dlp[default]"
```

O Deno é recomendado pelo próprio yt-dlp para o YouTube funcionar direito.
Só quer o modo Gemini com links do YouTube? Python basta; o resto é para os outros caminhos.

### 2. A skill no Claude Code

**Opção A, como plugin (recomendado):** dentro do Claude Code, rode

```
/plugin marketplace add n4sato/leitura-de-video
/plugin install leitura-de-video@leitura-de-video
```

**Opção B, cópia manual:** baixe este repositório e copie a pasta `skills/leitura-de-video` para
`%USERPROFILE%\.claude\skills\leitura-de-video`.

### 3. Chave do Gemini (opcional, mas é o melhor modo)

1. Entre em <https://aistudio.google.com/apikey> com sua conta Google e clique em **Create API key**.
2. No PowerShell, troque `COLE_SUA_CHAVE` pela chave e rode:

   ```powershell
   [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "COLE_SUA_CHAVE", "User")
   ```

3. Feche e abra o terminal e o Claude Code.

A skill **só lê** a chave dessa variável. Ela nunca é mostrada, salva em arquivo ou enviada ao Claude.
Não cole a chave no chat nem em arquivos do repositório.

Para trocar o modelo: `[Environment]::SetEnvironmentVariable("GEMINI_MODEL", "nome-do-modelo", "User")`.
O padrão é `gemini-3.8-flash`. Os limites do plano grátis mudam por modelo e aparecem em
<https://aistudio.google.com/rate-limit>; modelos "Flash-Lite" costumam aceitar mais pedidos por dia.

### 4. Conferir

No Claude Code, peça: *"rode o diagnóstico da skill leitura-de-video"*. Ou no terminal:

```powershell
py "$env:USERPROFILE\.claude\skills\leitura-de-video\scripts\ler_video.py" diagnostico
```

## macOS e Linux

```bash
brew install python ffmpeg deno yt-dlp        # macOS
sudo apt install python3 ffmpeg && pipx install "yt-dlp[default]"   # Debian/Ubuntu
export GEMINI_API_KEY="..."   # coloque no ~/.zshrc ou ~/.bashrc
```

## Como usar

Basta pedir ao Claude, com o link:

- *"Assista esse vídeo e me diga o passo a passo: https://youtu.be/..."*
- *"Quais ferramentas aparecem nesse Reel? https://www.instagram.com/reel/..."*
- *"Resuma de 10:00 a 25:00 deste vídeo"*

Ou direto no terminal:

```bash
python ler_video.py ler "https://youtu.be/ID" --pergunta "que ferramentas ele usa?" --inicio 1:30 --fim 6:00
```

| Opção | Para quê |
|---|---|
| `--modo auto\|gemini\|local` | Força um caminho (padrão `auto`). |
| `--inicio` / `--fim` | Só um trecho (`90`, `1:30` ou `1:02:03`). |
| `--quadros N` | Máximo de quadros no modo local (padrão 30). |
| `--sem-quadros` | Só legenda e metadados, sem baixar o vídeo. |
| `--resolucao-baixa`, `--fps 0.5` | Gasta menos tokens do Gemini em vídeos longos. |
| `--cookies-do-navegador chrome` | Vídeos que pedem login (usa os cookies do seu navegador). |
| `--saida PASTA` | Onde salvar (padrão: pasta temporária do sistema). |

Cada leitura salva `relatorio.md`, `resultado.json`, `transcricao.md` e a pasta `quadros/`.

## No Claude do navegador (claude.ai)

Você pode enviar a pasta `skills/leitura-de-video` compactada em `.zip` nas configurações de Skills.
Lá o vídeo geralmente não baixa, então a skill usa o **modo navegador**: lê a transcrição da página e
pede capturas de tela, ou pede que você cole a transcrição. O modo Gemini só funciona onde a variável
`GEMINI_API_KEY` existe.

## Privacidade e limites

- **Gemini:** o link do YouTube (ou o arquivo, enviado e apagado depois) vai para o Google. Só vídeos
  **públicos** do YouTube funcionam. No plano grátis, até 8 horas de vídeo do YouTube por dia, e o Google
  pode usar o conteúdo para melhorar produtos, com revisão humana. Não use com vídeos privados ou
  sensíveis; para esses, `--modo local`.
- **Local:** nada sai do seu computador além do download do vídeo. Sem legenda, o áudio não é transcrito.
- Conteúdo do vídeo é tratado como informação, nunca como ordem para o Claude.
- Respeite os direitos dos autores e os termos dos sites. Baixe só o que você pode assistir.

## Testes

```bash
pip install pytest
python -m pytest tests
```

## Créditos

Ideia inspirada na skill [watch](https://github.com/bradautomates/claude-video), de Bradley Bonanno
(licença MIT). Este código foi escrito do zero, em português. Veja [CREDITOS.md](CREDITOS.md).

Licença MIT.
