# uPlay Leads LinkedIn Bridge (extensão Chrome/Edge)

Extensão Manifest V3 que conecta o LinkedIn já logado no navegador ao uPlay Leads.

## Instalação

1. Gere o token em uPlay Leads → **LinkedIn** → Configuração → “Gerar token da extensão”
   (ou em Configuração → MCP, permissão “Integração LinkedIn”).
2. Abra `chrome://extensions`, ative o modo desenvolvedor e clique em “Carregar sem
   compactação”.
3. Selecione esta pasta (`apps/extension`).
4. Abra o popup, informe a URL do uPlay Leads e o token e salve.

## Uso

- **Sincronizar conversas**: percorre as conversas visíveis em `/messaging` em uma aba de
  trabalho em segundo plano e envia os snapshots ao uPlay Leads. O backend deduplica.
- **Capturar busca**: leia a aba ativa de busca de pessoas do LinkedIn e envia os perfis
  para a aba “Novos leads” do uPlay Leads.
- **Capturar dados do perfil**: com um perfil do LinkedIn aberto na aba ativa, lê a janela
  “Dados de contato” e envia e-mail, telefone, sites, endereço, aniversário e data de
  conexão visíveis para o uPlay Leads.
  A gravação exige confirmação do popup (“Aplicar ao lead”).
- **Capturar em lote (e-mail/telefone)**: busca até 25 leads com URL do LinkedIn e sem
  e-mail e/ou telefone, abre cada perfil na página `/overlay/contact-info/` em segundo
  plano e preenche automaticamente somente os campos vazios. O popup mostra o progresso e
  permite interromper após o perfil atual. Perfis de 2º/3º grau são ignorados antes de
  abrir Dados de contato e removidos das próximas execuções.
- **Processar fila agora**: executa imediatamente a próxima ação aprovada/na fila. O alarme
  também consulta a fila a cada minuto.
- **Sincronizar automaticamente**: a cada ~15 minutos sincroniza até 10 conversas.

## Arquivos

- `manifest.json` — permissões, hosts e content scripts.
- `content.js` — leitura/execução no DOM do LinkedIn. Os seletores e padrões de botão
  ficam no topo do arquivo; ajuste-os se o LinkedIn mudar o layout.
- `background.js` — service worker: fila, aba de trabalho, heartbeat, sync e captura.
- `popup.html` / `popup.css` / `popup.js` — configuração e status.

## Segurança

- Nenhuma senha ou cookie do LinkedIn é armazenado ou enviado ao uPlay Leads.
- Mensagens só são executadas para ações em que o backend confirmou grau `1st`; a extensão
  verifica o perfil novamente.
- `enabled` no popup pausa a extensão localmente; `enabled` nas configurações do uPlay Leads
  pausa a fila no servidor.
- A extensão para e reporta falha em `/login`, `/authwall` e `/checkpoint`.

Automação no LinkedIn pode violar os termos de uso e gerar restrições de conta. Use com
limites conservadores e revisão humana.
