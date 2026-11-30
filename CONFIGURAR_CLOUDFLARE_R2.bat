@echo off
setlocal
cd /d "%~dp0"
echo =========================================================================
echo   CONFIGURAR CLOUDFLARE R2 (10 GB GRATIS) - CRASH 3 EM QUALQUER LUGAR
echo =========================================================================
echo Este assistente vai abrir o login oficial da Cloudflare no seu navegador,
echo criar seu bucket privado R2, configurar o CORS, enviar seu .chd (99 MiB)
echo e imprimir o seu LINK DE 1 CLIQUE pronto para jogar em qualquer PC/celular.
echo.
python Tools\deploy_cloudflare_r2_backup.py %*
echo.
pause
