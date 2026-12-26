# Configurar o Gemini (opcional, grátis)

Leia isto quando o resultado trouxer `"oferecer_gemini": true` ou a pessoa pedir o modo Gemini.

## Quando oferecer

Ofereça **uma vez por conversa**, em uma frase, depois de entregar a leitura, e só se ajudar de verdade:
o vídeo não tinha legenda, era muito visual, ou a pessoa quer que o áudio seja ouvido. Se ela disser não,
não ofereça de novo. A skill funciona sem chave; o Gemini é um extra.

Exemplo: "Quer que eu te mostre como ligar o Gemini? Ele assiste o vídeo com o áudio, é grátis e leva uns 3 minutos."

## Existe jeito sem chave?

Não. A API do Gemini sempre pede uma chave, mas criar uma é grátis e não pede cartão no plano grátis.
Não automatize o site do Gemini (gemini.google.com) para contornar isso: quebra fácil e vai contra os termos.

## Regras sobre a chave

- **Nunca** peça para a pessoa colar a chave no chat, nunca leia, mostre, salve em arquivo ou repita a chave.
- A skill só lê a variável de ambiente `GEMINI_API_KEY`.
- Para conferir, rode `ler_video.py testar-chave`. Ele diz se funciona sem mostrar a chave.

## Passo a passo para guiar a pessoa (Windows)

Mande um passo por vez e espere ela dizer que fez.

1. Abrir <https://aistudio.google.com/apikey> e entrar com a conta Google.
2. Clicar em **Create API key** (ou "Criar chave de API") e copiar a chave.
3. Abrir o **PowerShell** dela (menu Iniciar > "PowerShell") e rodar o configurador da skill, que pede a
   chave escondida e já testa. Mostre o caminho completo do arquivo `scripts/configurar-gemini.ps1`:

   ```powershell
   powershell -ExecutionPolicy Bypass -File "CAMINHO_DA_SKILL\scripts\configurar-gemini.ps1"
   ```

   Sem o configurador, ela pode rodar isto trocando `COLE_SUA_CHAVE`:

   ```powershell
   [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "COLE_SUA_CHAVE", "User")
   ```

4. Fechar e abrir o terminal e o Claude Code.
5. Você roda `ler_video.py testar-chave`. Com `"ok": true`, está pronto.

## macOS e Linux

```bash
read -rs -p "Chave do Gemini: " CHAVE && echo "export GEMINI_API_KEY=\"$CHAVE\"" >> ~/.zshrc && unset CHAVE
```

(Use `~/.bashrc` no Linux.) Depois, abrir um terminal novo.

## Bom saber antes de ligar

- Plano grátis: até 8 horas de vídeo do YouTube por dia, só vídeo público, e limite de pedidos por dia que
  muda por modelo (veja em <https://aistudio.google.com/rate-limit>). Se acabar, a skill volta sozinha para o modo local.
- No plano grátis, o Google pode usar o que é enviado para melhorar os produtos, com revisão humana.
  Vídeo privado ou sensível: use `--modo local`.
- Para trocar o modelo: variável `GEMINI_MODEL` (ex.: um modelo Flash-Lite, que costuma ter mais pedidos por dia).
