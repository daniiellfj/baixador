# Baixador

Programa para Windows que baixa **vídeo (MP4)**, **áudio (MP3)** e **imagens** do YouTube, TikTok, Instagram e Pinterest.

- Janela própria (WebView2) com o design system do CRM
- Servidor local em `127.0.0.1:8765`, que liga junto com o Windows
- **Atualização automática**: ao abrir, o programa lê o `update.json` deste repositório e instala a versão nova sozinho
- yt-dlp e gallery-dl se atualizam a cada inicialização

## Instalar
Baixe o ZIP do repositório (**Code → Download ZIP**), extraia e rode `Instalar.bat`.

## Publicar uma versão nova
1. Altere os arquivos em `app/`
2. `python publicar_versao.py 1.1.0`
3. Faça commit e push. Os Baixadores instalados se atualizam na próxima vez que abrirem (ou em até 6 horas).

Use só com conteúdo que você tem direito de baixar.
