# Instalar a versão do PC do SlideDSL em outro computador

> Roteiro para o assistente (Claude Code) que vai instalar tudo num PC Windows novo.
> O usuário só fez `git clone`/`git pull` e pediu "instale tudo". Siga na ordem, confira
> cada passo antes do próximo e relate ao fim o que funcionou e o que não funcionou.
> Ramo usado na feira: `feat/feira`.

## Objetivo

Deixar o editor do PC abrindo em http://127.0.0.1:8000 com o Ollama e o modelo
`qwen3:4b-instruct`, capaz de gerar e editar slides a partir de um documento.
O SearXNG (pesquisa na internet) e o Docker **não** são necessários para a feira.

## Regras

- Não crie nem copie `.env` com chave de API. A chave do GPT, se o usuário quiser, ele
  digita na tela do editor (fica em `~/.slidedsl/config.json`, fora do repositório).
- Não faça commit nem push neste PC; é só instalação.
- Peça confirmação antes de instalar programas no sistema (winget) se o modo de
  permissão exigir. Instalar dentro da pasta do projeto (venv, node_modules) pode seguir.
- O caminho do projeto pode ter acento ou espaço (ex.: OneDrive\Área de Trabalho):
  sempre use aspas nos caminhos.

## 1. Programas do sistema

Verifique cada um; instale só o que faltar.

| Programa | Conferir | Instalar (winget) |
| --- | --- | --- |
| Git | `git --version` | `winget install -e --id Git.Git` |
| Python **3.12** (exatamente 3.12.x) | `python --version` | `winget install -e --id Python.Python.3.12` |
| Node.js LTS | `node --version` | `winget install -e --id OpenJS.NodeJS.LTS` |
| Ollama | `ollama --version` | `winget install -e --id Ollama.Ollama` |

Depois de instalar, abra um terminal novo (o PATH muda). Se `python --version` não for
3.12, o script do passo 3 para com erro: ajuste o PATH ou use `py -3.12` para criar a
venv (`py -3.12 -m venv .venv`) e rode o script de novo.

Espaço em disco: cerca de 6 GB (modelo 2,5 GB, venv, node_modules, Chromium).

## 2. Código

Se o repositório ainda não existe neste PC:

```
git clone -b feat/feira https://github.com/Thiago-Brito/AI4good.git
```

Se já existe: `git checkout feat/feira` e `git pull`.

Todos os comandos abaixo rodam em `AI4good\code\slidedsl`.

## 3. Ambiente do projeto

```
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
npm run build --prefix editor
```

O script cria `.venv`, instala `requirements-lock.txt` e o pacote em modo editável,
instala `renderer` e `editor` (npm ci) e baixa o Chromium do Playwright se não houver
Chrome. Leva de 5 a 15 min.

O `npm run build --prefix editor` é obrigatório: sem ele o editor servido na porta 8000
fica velho ou ausente (sem Minhas apresentações, carrossel e "Pedir à IA").

## 4. Modelo

```
ollama pull qwen3:4b-instruct
ollama run qwen3:4b-instruct "responda só: ok"
```

O segundo comando confirma que o modelo responde. Precisa de uns 8 GB de RAM livres;
sem placa de vídeo cada geração demora bem mais (anote o tempo no relato).

## 5. Conferência

1. Suba o servidor (deixe rodando em segundo plano):
   `.venv\Scripts\slidedsl.exe serve`
2. `curl http://127.0.0.1:8000/api/health` deve responder.
3. Teste rápido de geração pela linha de comando ou pelo editor: abra
   http://127.0.0.1:8000, use um documento curto (um .md ou .txt do usuário; os da feira
   ficam no iCloud Drive dele, pasta `SlideDSL\documentos`, ou escreva um .md de 10 linhas), gere 3 a 5 slides e edite um slide com "deixa mais curto".
4. Opcional, mais longo: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test_windows.ps1`
   (lint, build e testes). Existe 1 falha conhecida e antiga em
   `tests/test_visual_planning.py::test_provider_selection_falls_back_and_excludes_unreviewed_nasa`;
   ela não afeta a feira.

O aviso de "SearXNG não responde" no painel é esperado sem Docker; evite o modo
"Criar com pesquisa" e use geração a partir de documento.

## 6. Mostrar pelo celular ou outro aparelho (opcional)

`.venv\Scripts\slidedsl.exe serve --host 0.0.0.0` e abra `http://IP-DO-PC:8000` na
mesma rede. O microfone do navegador só funciona em `localhost` ou HTTPS.

## 7. Relato ao usuário

Diga em português simples: o que foi instalado, tempo de uma geração de 5 slides neste
PC, se a edição funcionou, e qualquer erro com a mensagem. Para atualizar depois:
`git pull` e `npm run build --prefix editor`.

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
| --- | --- | --- |
| `Python 3.12 deve estar disponível como python.exe` | outra versão no PATH | criar a venv com `py -3.12 -m venv .venv` e rodar o script de novo |
| Editor antigo ou tela em branco | editor não compilado ou cache | `npm run build --prefix editor` e Ctrl + F5 |
| Geração falha logo no início | Ollama fechado ou modelo ausente | abrir o Ollama; `ollama list` deve mostrar `qwen3:4b-instruct` |
| Porta 8000 ocupada | outro servidor aberto | fechar o outro ou `serve --port 8010` |
| Script bloqueado | política de execução | usar o comando com `-ExecutionPolicy Bypass` como acima |
