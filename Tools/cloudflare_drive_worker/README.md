# Cloudflare Worker Free (Zero Cartão) — Streaming CORS do Google Drive

Este Worker permite que o site hospedado no GitHub Pages carregue o seu backup pessoal em `.chd` (99,24 MiB) armazenado no seu próprio Google Drive, **sem precisar cadastrar cartão de crédito** (ao contrário do Cloudflare R2).

## Por que funciona sem cartão e sem estourar limites?
- **Google Drive Grátis (15 GB):** armazena o seu backup pessoal (`.chd`) com permissão *"Qualquer pessoa com o link → Leitor"*.
- **Cloudflare Workers Plano Free (100.000 req/dia, \$0, zero cartão):** atua como ponte em *streaming puro* (Web Streams), resolvendo automaticamente a tela de confirmação > 25 MB do Google Drive, adicionando os cabeçalhos CORS restritos ao seu domínio (`ALLOWED_ORIGINS`) e preservando `Content-Length` / `Range` para a barra de progresso.
- **Cofre OPFS no Navegador:** na 1ª vez que você abrir o link em qualquer PC, celular ou tablet, o site salva o `.chd` localmente no navegador — nas próximas partidas abre instantaneamente sem baixar novamente.

## Configuração rápida (Deploy)
1. Suba seu backup `.chd` no Google Drive, compartilhe como **"Qualquer pessoa com o link → Leitor"** e copie o `FILE_ID` do link (`https://drive.google.com/file/d/<FILE_ID>/view`).
2. Publique o Worker na sua conta Cloudflare (via Dashboard ou `npx wrangler deploy`):
   ```bash
   cd Tools/cloudflare_drive_worker
   npx wrangler deploy
   npx wrangler secret put GDRIVE_FILE_ID
   ```
3. Abra seu link pessoal 1-clique no navegador:
   ```text
   https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/?romUrl=https://crash3-drive-proxy.<seu-subdominio>.workers.dev/Crash3_Warped_USA.chd#jogar-crash3
   ```

> **Privacidade & Direitos Autorais:** Nunca versione `GDRIVE_FILE_ID` ou arquivos `.chd`/`.bin` no repositório público Git. Mantenha o `GDRIVE_FILE_ID` exclusivamente em *Variables and Secrets* da sua conta Cloudflare.
