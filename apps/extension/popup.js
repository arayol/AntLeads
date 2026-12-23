const els = {
  baseUrl: document.getElementById('base-url'),
  token: document.getElementById('token'),
  enabled: document.getElementById('enabled'),
  autoSync: document.getElementById('auto-sync'),
  save: document.getElementById('save'),
  openAntleads: document.getElementById('open-antleads'),
  sync: document.getElementById('sync'),
  capture: document.getElementById('capture'),
  poll: document.getElementById('poll'),
  dot: document.getElementById('connection-dot'),
  logs: document.getElementById('logs'),
  remoteCard: document.getElementById('remote-card'),
  remoteStatus: document.getElementById('remote-status'),
  message: document.getElementById('message'),
  footerStatus: document.getElementById('footer-status'),
};

let currentBaseUrl = 'https://lead.uplay.com.br';

function sendMessage(message) {
  return chrome.runtime.sendMessage(message).then((response) => {
    if (!response) throw new Error('Sem resposta do service worker.');
    if (!response.ok) throw new Error(response.error || 'Falha na operação.');
    return response;
  });
}

function showMessage(text, kind = '') {
  els.message.textContent = text || '';
  els.message.className = `message ${kind}`.trim();
}

function formatTime(value) {
  if (!value) return 'nunca';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('pt-BR');
}

function renderLogs(logs) {
  els.logs.innerHTML = '';
  if (!logs || !logs.length) {
    const empty = document.createElement('div');
    empty.className = 'log-entry';
    empty.textContent = 'Nenhum evento ainda.';
    els.logs.appendChild(empty);
    return;
  }
  for (const entry of logs.slice(0, 12)) {
    const row = document.createElement('div');
    row.className = 'log-entry';
    const time = document.createElement('span');
    time.className = 'log-time';
    time.textContent = formatTime(entry.at);
    const text = document.createElement('span');
    text.textContent = entry.message;
    row.append(time, text);
    els.logs.appendChild(row);
  }
}

function applyState(state) {
  const config = state.config || {};
  currentBaseUrl = config.antleadsBaseUrl || currentBaseUrl;
  els.baseUrl.value = config.antleadsBaseUrl || '';
  els.token.value = '';
  els.token.placeholder = config.hasToken ? 'Token salvo (deixe em branco para manter)' : 'adk_...';
  els.enabled.checked = Boolean(config.enabled);
  els.autoSync.checked = Boolean(config.autoSync);
  els.footerStatus.textContent = `Último sync: ${formatTime(config.lastSyncAt)} · Último contato: ${formatTime(
    config.lastHeartbeatAt
  )} · v${config.version || ''}`;
  renderLogs(config.logs || []);
  const online =
    Boolean(config.hasToken) &&
    Boolean(config.enabled) &&
    config.lastHeartbeatAt &&
    Date.now() - new Date(config.lastHeartbeatAt).getTime() < 5 * 60 * 1000;
  els.dot.className = `dot ${online ? 'online' : 'offline'}`;
  els.dot.title = online ? 'Extensão conectada' : 'Extensão sem contato recente';
}

function renderRemoteStatus(status) {
  if (!status) {
    els.remoteCard.hidden = true;
    return;
  }
  els.remoteCard.hidden = false;
  els.remoteStatus.innerHTML = '';
  const actions = status.actions || {};
  const items = [
    ['Conexão', status.connected ? 'Online' : 'Offline'],
    ['Conversas', status.conversations ?? 0],
    ['Novos perfis', status.new_candidates ?? 0],
    ['Aguardando aprovação', actions.pending_approval ?? 0],
    ['Na fila', actions.queued ?? 0],
    ['Falhas/bloqueios', (actions.failed ?? 0) + (actions.blocked ?? 0)],
  ];
  for (const [label, value] of items) {
    const item = document.createElement('div');
    item.className = 'status-item';
    const strong = document.createElement('strong');
    strong.textContent = String(value);
    const caption = document.createElement('span');
    caption.textContent = label;
    item.append(strong, caption);
    els.remoteStatus.appendChild(item);
  }
}

async function refreshState() {
  try {
    const response = await sendMessage({ type: 'GET_STATE' });
    applyState(response);
  } catch (error) {
    showMessage(error.message, 'error');
  }
}

async function refreshRemoteStatus() {
  try {
    const response = await sendMessage({ type: 'GET_REMOTE_STATUS' });
    renderRemoteStatus(response.status);
    renderLogs(response.logs || []);
  } catch (error) {
    renderRemoteStatus(null);
    showMessage(error.message, 'error');
  }
}

async function ensureHostPermission(baseUrl) {
  let origin;
  try {
    origin = new URL(baseUrl).origin;
  } catch {
    throw new Error('URL do AntLeads inválida.');
  }
  const origins = [`${origin}/*`];
  const hasPermission = await chrome.permissions.contains({ origins });
  if (hasPermission) return;
  const granted = await chrome.permissions.request({ origins });
  if (!granted) throw new Error(`Permissão de acesso a ${origin} não concedida.`);
}

async function withButton(button, task) {
  const original = button.textContent;
  button.disabled = true;
  try {
    await task();
  } catch (error) {
    showMessage(error.message, 'error');
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

els.save.addEventListener('click', async () => {
  await withButton(els.save, async () => {
    const baseUrl = els.baseUrl.value.trim().replace(/\/+$/, '');
    if (!baseUrl) throw new Error('Informe a URL do AntLeads.');
    await ensureHostPermission(baseUrl);
    const payload = {
      type: 'SAVE_CONFIG',
      antleadsBaseUrl: baseUrl,
      enabled: els.enabled.checked,
      autoSync: els.autoSync.checked,
    };
    if (els.token.value.trim()) payload.antleadsToken = els.token.value.trim();
    await sendMessage(payload);
    showMessage('Configuração salva.', 'success');
    await refreshState();
    await refreshRemoteStatus();
  });
});

els.openAntleads.addEventListener('click', async () => {
  const baseUrl = els.baseUrl.value.trim().replace(/\/+$/, '') || currentBaseUrl;
  await chrome.tabs.create({ url: `${baseUrl}/linkedin` });
});

els.sync.addEventListener('click', async () => {
  await withButton(els.sync, async () => {
    showMessage('Sincronizando conversas no LinkedIn...');
    const response = await sendMessage({ type: 'SYNC_NOW', maxConversations: 25 });
    showMessage(
      `Sincronização concluída: ${response.result?.conversations ?? 0} conversa(s), ${
        response.result?.messages ?? 0
      } mensagem(ns) nova(s).`,
      'success'
    );
    await refreshState();
    await refreshRemoteStatus();
  });
});

els.capture.addEventListener('click', async () => {
  await withButton(els.capture, async () => {
    showMessage('Capturando perfis da busca ativa...');
    const response = await sendMessage({ type: 'CAPTURE_SEARCH' });
    const result = response.result || {};
    showMessage(
      `Busca capturada: ${result.created ?? 0} novo(s), ${result.updated ?? 0} atualizado(s), ${
        result.duplicates ?? 0
      } já existente(s).`,
      'success'
    );
    await refreshState();
    await refreshRemoteStatus();
  });
});

els.poll.addEventListener('click', async () => {
  await withButton(els.poll, async () => {
    showMessage('Processando fila...');
    const response = await sendMessage({ type: 'POLL_NOW' });
    showMessage(
      response.result?.processed
        ? 'Ação executada.'
        : 'Nenhuma ação disponível para execução agora.',
      'success'
    );
    await refreshState();
    await refreshRemoteStatus();
  });
});

refreshState().then(() => refreshRemoteStatus());
setInterval(() => refreshState(), 5000);
