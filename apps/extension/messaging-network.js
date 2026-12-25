/* uPlay Leads LinkedIn Bridge - conversation discovery helper (MAIN world).
 *
 * LinkedIn renders its conversation list from a `messengerConversations` GraphQL
 * response, but the rendered rows no longer expose `/messaging/thread/<id>` links.
 * This script passively observes the responses that LinkedIn itself requests while
 * the user is already on `/messaging` and exposes only minimal conversation
 * metadata (thread URL, unread state, counts, timestamps) to `content.js`.
 *
 * It never issues network requests, never reads cookies or auth headers and never
 * exposes message bodies, tokens or CSRF values.
 */

(() => {
  const CONTENT_SOURCE = 'uplay-leads-content';
  const NETWORK_SOURCE = 'uplay-leads-network';
  const MAX_CONVERSATIONS = 500;
  const state = {
    conversations: new Map(),
    meta: {
      seenRequests: 0,
      responses: 0,
      ok: false,
      error: null,
      updatedAt: null,
    },
  };

  function nowIso() {
    return new Date().toISOString();
  }

  function isConversationListRequest(input) {
    try {
      const raw =
        typeof input === 'string'
          ? input
          : input && typeof input.url === 'string'
            ? input.url
            : '';
      if (!raw) return false;
      const url = new URL(raw, window.location.href);
      if (!/\/voyager\/api\/voyagerMessagingGraphQL\/graphql\/?$/i.test(url.pathname)) {
        return false;
      }
      const queryId = url.searchParams.get('queryId') || '';
      return /^messengerConversations(?:\.|$)/.test(queryId);
    } catch {
      return false;
    }
  }

  function normalizeThreadUrl(conversationUrl, backendUrn) {
    const candidates = [];
    if (conversationUrl) candidates.push(conversationUrl);
    if (
      typeof backendUrn === 'string' &&
      /^urn:li:messagingThread:/i.test(backendUrn)
    ) {
      const id = backendUrn.slice('urn:li:messagingThread:'.length);
      if (id) candidates.push(`https://www.linkedin.com/messaging/thread/${id}/`);
    }
    for (const candidate of candidates) {
      try {
        const url = new URL(candidate, window.location.href);
        if (url.protocol !== 'https:') continue;
        if (url.hostname !== 'www.linkedin.com' && url.hostname !== 'linkedin.com') continue;
        const match = url.pathname.match(/^\/messaging\/thread\/([^/]+)\/?$/);
        if (!match) continue;
        const id = decodeURIComponent(match[1] || '').trim();
        if (!id || /^(new|create|compose)$/i.test(id)) continue;
        return `https://www.linkedin.com${url.pathname.replace(/\/+$/, '')}`;
      } catch {
        /* try the next candidate */
      }
    }
    return null;
  }

  function findConversationElements(payload) {
    if (!payload || typeof payload !== 'object') return null;
    const direct = [
      payload?.data?.messengerConversationsBySearchCriteria,
      payload?.messengerConversationsBySearchCriteria,
    ];
    for (const container of direct) {
      if (container && Array.isArray(container.elements)) return container.elements;
    }
    const data = payload.data;
    if (data && typeof data === 'object') {
      for (const value of Object.values(data)) {
        if (!value || !Array.isArray(value.elements)) continue;
        const looksLikeConversations = value.elements.some(
          (element) =>
            element &&
            typeof element.backendUrn === 'string' &&
            element.backendUrn.startsWith('urn:li:messagingThread:')
        );
        if (looksLikeConversations) return value.elements;
      }
    }
    return null;
  }

  function sanitizeConversation(element) {
    if (!element || typeof element !== 'object') return null;
    const url = normalizeThreadUrl(element.conversationUrl, element.backendUrn);
    if (!url) return null;
    const unreadCount = Math.max(0, Number(element.unreadCount) || 0);
    return {
      url,
      unread: element.read === false || unreadCount > 0,
      unread_count: unreadCount,
      last_activity_at: Number(element.lastActivityAt) || null,
    };
  }

  function snapshot() {
    return {
      conversations: Array.from(state.conversations.values()),
      meta: { ...state.meta },
    };
  }

  function broadcast() {
    try {
      window.postMessage(
        { source: NETWORK_SOURCE, type: 'CAPTURED_CONVERSATIONS', state: snapshot() },
        window.location.origin
      );
    } catch {
      /* page may be navigating away */
    }
  }

  function markRequestSeen() {
    state.meta.seenRequests += 1;
    state.meta.updatedAt = nowIso();
    broadcast();
  }

  function handleError(error) {
    state.meta.error = String(error?.message || error || 'erro ao ler resposta').slice(0, 160);
    state.meta.updatedAt = nowIso();
    broadcast();
  }

  function handlePayload(payload) {
    state.meta.responses += 1;
    state.meta.updatedAt = nowIso();
    const elements = findConversationElements(payload);
    if (!elements) {
      state.meta.error = 'Resposta de conversas sem elementos reconhecíveis.';
      broadcast();
      return;
    }
    let parsed = 0;
    for (const element of elements) {
      const conversation = sanitizeConversation(element);
      if (!conversation) continue;
      parsed += 1;
      const existing = state.conversations.get(conversation.url);
      if (!existing) {
        if (state.conversations.size >= MAX_CONVERSATIONS) continue;
        state.conversations.set(conversation.url, conversation);
      } else {
        existing.unread = existing.unread || conversation.unread;
        existing.unread_count = Math.max(
          existing.unread_count || 0,
          conversation.unread_count || 0
        );
        existing.last_activity_at =
          Math.max(existing.last_activity_at || 0, conversation.last_activity_at || 0) || null;
      }
    }
    state.meta.ok = true;
    if (parsed > 0) state.meta.error = null;
    broadcast();
  }

  const originalFetch = window.fetch;
  if (typeof originalFetch === 'function') {
    window.fetch = function patchedFetch(input, init) {
      if (!isConversationListRequest(input)) {
        return originalFetch.apply(this, arguments);
      }
      markRequestSeen();
      const pending = originalFetch.apply(this, arguments);
      return pending.then((response) => {
        try {
          if (response && typeof response.clone === 'function') {
            response
              .clone()
              .json()
              .then(handlePayload)
              .catch((error) => handleError(error));
          }
        } catch (error) {
          handleError(error);
        }
        return response;
      });
    };
  }

  const XHR = window.XMLHttpRequest;
  if (XHR && XHR.prototype) {
    const originalOpen = XHR.prototype.open;
    const originalSend = XHR.prototype.send;
    XHR.prototype.open = function patchedOpen(method, url) {
      try {
        this.__uplayLeadsConversationRequest = isConversationListRequest(url);
      } catch {
        this.__uplayLeadsConversationRequest = false;
      }
      return originalOpen.apply(this, arguments);
    };
    XHR.prototype.send = function patchedSend() {
      if (this.__uplayLeadsConversationRequest) {
        markRequestSeen();
        this.addEventListener('load', () => {
          try {
            if (this.status >= 200 && this.status < 300) {
              if (this.responseType === '' || this.responseType === 'text') {
                handlePayload(JSON.parse(this.responseText));
              } else if (this.responseType === 'json') {
                handlePayload(this.response);
              } else {
                handleError(`Tipo de resposta não suportado: ${this.responseType}`);
              }
            } else {
              handleError(`HTTP ${this.status}`);
            }
          } catch (error) {
            handleError(error);
          }
        });
        this.addEventListener('error', () => handleError('erro de rede'));
      }
      return originalSend.apply(this, arguments);
    };
  }

  window.addEventListener('message', (event) => {
    if (event.source !== window) return;
    const data = event.data;
    if (!data || data.source !== CONTENT_SOURCE) return;
    if (data.type !== 'GET_CAPTURED_CONVERSATIONS') return;
    try {
      window.postMessage(
        { source: NETWORK_SOURCE, type: 'CAPTURED_CONVERSATIONS', state: snapshot() },
        window.location.origin
      );
    } catch {
      /* ignore */
    }
  });
})();
