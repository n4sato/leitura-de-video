# Referências estudadas (26/12/2026)

O que cada uma faz e o que aproveitamos. Nenhum código foi copiado.

| Referência | Como funciona | O que entrou nesta skill |
|---|---|---|
| [watch / claude-video](https://github.com/bradautomates/claude-video) (MIT) | yt-dlp + ffmpeg, quadros por cena, WhisperX local ou Groq/OpenAI na nuvem, modo Gemini | Cascata Gemini → local, quadros por troca de cena, tirar quadros repetidos por miniatura 16×16 |
| [youtube-transcribe-skill](https://skills.sh/feiskyer/claude-code-settings/youtube-transcribe-skill) | Testa se o yt-dlp existe e tenta o caminho barato primeiro | Diagnóstico antes de rodar e "mais barato primeiro" |
| [util-youtube-analyzer](https://skills.sh/jaganpro/claude-code-sfskills/util-youtube-analyzer) | yt-dlp + ffmpeg + whisper.cpp, tudo local | Transcrição local quando não há legenda (aqui com faster-whisper, que instala por pip no Windows) |
| [youtube-transcript (tapestry)](https://skills.sh/michalparkola/tapestry-skills-for-claude-code/youtube-transcript) e similares | Só baixam a legenda | Legenda do site como primeiro caminho, por ser rápido e fiel |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) | Whisper otimizado, roda em CPU com int8, decodifica áudio sem ffmpeg | Transcrição grátis e offline, com filtro de silêncio (VAD) |
| [youtube-transcript-api](https://pypi.org/project/youtube-transcript-api/) (MIT) | Lê a transcrição pública do YouTube, sem chave; nuvem costuma ser bloqueada | Plano B para legendas do YouTube |
| [Gemini "Video understanding"](https://ai.google.dev/gemini-api/docs/generate-content/video-understanding) | Link do YouTube direto, Files API para arquivos, recorte e fps | Modo Gemini com recorte, fps e resolução baixa |

## O que ficou de fora, e por quê

- **Gemini sem chave:** não existe pela API oficial. Automatizar o site do Gemini quebra fácil e vai contra os termos.
- **Groq/OpenAI Whisper na nuvem:** pedem chave e enviam o áudio para fora; o Whisper local cobre o caso de graça.
- **WhisperX:** melhor alinhamento de palavras, mas instalação pesada no Windows.
