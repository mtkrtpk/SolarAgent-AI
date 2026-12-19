/* SolarAgent AI — Context-Aware Floating GES Engineering & Sales Assistant Bot */

(() => {
  'use strict';

  const PAGE_KEY = window.location.pathname.includes('admin')
    ? 'admin'
    : window.location.pathname.includes('studio')
      ? 'studio'
      : 'landing';

  const state = {
    open: false,
    busy: false,
    history: [],
  };

  function injectStyles() {
    const css = `
      .sa-bot-fab {
        position: fixed;
        right: 20px;
        bottom: 20px;
        z-index: 9800;
        display: inline-flex;
        align-items: center;
        gap: 9px;
        padding: 11px 16px;
        border-radius: 999px;
        border: 1.5px solid #F59E0B;
        background: linear-gradient(135deg, #0A1A36 0%, #162E58 100%);
        color: #FFFFFF;
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
        font-size: 13.5px;
        font-weight: 700;
        cursor: pointer;
        box-shadow: 0 14px 32px rgba(10, 26, 54, 0.36);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
      }
      .sa-bot-fab:hover {
        transform: translateY(-2px);
        box-shadow: 0 18px 38px rgba(10, 26, 54, 0.44);
      }
      .sa-bot-orb {
        width: 26px;
        height: 26px;
        border-radius: 50%;
        background: #F59E0B;
        color: #0A1A36;
        display: grid;
        place-items: center;
        font-weight: 800;
        font-size: 13px;
        flex-shrink: 0;
      }
      .sa-bot-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #10B981;
        box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.25);
      }
      .sa-bot-panel {
        position: fixed;
        right: 20px;
        bottom: 76px;
        width: min(390px, calc(100vw - 28px));
        height: min(540px, calc(100vh - 110px));
        z-index: 9801;
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 16px;
        box-shadow: 0 24px 64px rgba(10, 26, 54, 0.32);
        display: flex;
        flex-direction: column;
        overflow: hidden;
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
        transition: opacity 0.18s ease, transform 0.18s ease;
      }
      .sa-bot-panel.sa-hidden {
        opacity: 0;
        pointer-events: none;
        transform: translateY(12px) scale(0.98);
      }
      .sa-bot-head {
        background: linear-gradient(135deg, #0A1A36 0%, #132A52 100%);
        color: #FFFFFF;
        padding: 13px 15px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        border-bottom: 2px solid #F59E0B;
      }
      .sa-bot-head-title {
        display: flex;
        align-items: center;
        gap: 10px;
      }
      .sa-bot-head-title strong {
        display: block;
        font-size: 13.8px;
        line-height: 1.2;
      }
      .sa-bot-ctx-pill {
        display: inline-block;
        margin-top: 3px;
        padding: 2px 7px;
        border-radius: 999px;
        background: rgba(245, 158, 11, 0.18);
        color: #FCD34D;
        font-size: 10.5px;
        font-weight: 700;
      }
      .sa-bot-close {
        border: none;
        background: rgba(255, 255, 255, 0.12);
        color: #FFFFFF;
        width: 28px;
        height: 28px;
        border-radius: 8px;
        cursor: pointer;
        font-size: 14px;
      }
      .sa-bot-msgs {
        flex: 1;
        overflow-y: auto;
        padding: 13px 14px;
        background: #F8FAFC;
        display: flex;
        flex-direction: column;
        gap: 10px;
      }
      .sa-msg {
        max-width: 88%;
        padding: 9px 12px;
        border-radius: 12px;
        font-size: 12.6px;
        line-height: 1.48;
        color: #0F172A;
        word-wrap: break-word;
      }
      .sa-msg.bot {
        align-self: flex-start;
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-bottom-left-radius: 4px;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
      }
      .sa-msg.user {
        align-self: flex-end;
        background: #0A1A36;
        color: #FFFFFF;
        border-bottom-right-radius: 4px;
      }
      .sa-chips {
        padding: 7px 12px;
        background: #F1F5F9;
        border-top: 1px solid #E2E8F0;
        display: flex;
        gap: 6px;
        overflow-x: auto;
        scrollbar-width: none;
      }
      .sa-chip {
        flex-shrink: 0;
        padding: 5px 10px;
        border-radius: 999px;
        border: 1px solid #CBD5E1;
        background: #FFFFFF;
        color: #1E3A8A;
        font-family: inherit;
        font-size: 11.2px;
        font-weight: 600;
        cursor: pointer;
        transition: background 0.14s ease, border-color 0.14s ease;
      }
      .sa-chip:hover {
        background: #EFF6FF;
        border-color: #3B82F6;
      }
      .sa-bot-form {
        display: flex;
        gap: 7px;
        padding: 10px 12px;
        background: #FFFFFF;
        border-top: 1px solid #E2E8F0;
      }
      .sa-bot-input {
        flex: 1;
        border: 1px solid #CBD5E1;
        border-radius: 9px;
        padding: 8px 11px;
        font-family: inherit;
        font-size: 12.6px;
        outline: none;
      }
      .sa-bot-input:focus {
        border-color: #2563EB;
      }
      .sa-bot-send {
        border: none;
        border-radius: 9px;
        padding: 0 13px;
        background: #F59E0B;
        color: #0A1A36;
        font-family: inherit;
        font-weight: 800;
        font-size: 12.5px;
        cursor: pointer;
      }
      .sa-bot-send:disabled {
        opacity: 0.55;
        cursor: default;
      }
    `;
    const style = document.createElement('style');
    style.textContent = css;
    document.head.appendChild(style);
  }

  function formatMarkdownLite(raw) {
    const safe = String(raw || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
    return safe
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code style="background:#F1F5F9;padding:1px 4px;border-radius:4px;font-size:11.5px;">$1</code>')
      .replace(/\n/g, '<br/>');
  }

  function getContextLabel() {
    const ctx = window.__solarAgentContext;
    if (ctx && ctx.geometry_result && ctx.geometry_result.system_kwp) {
      const g = ctx.geometry_result;
      const city = (ctx.bill_data && ctx.bill_data.city) || 'Saha';
      return `Aktif Saha: ${city} • ${Number(g.system_kwp).toFixed(1)} kWp`;
    }
    if (ctx && ctx.system_kwp) {
      return `Seçili Proje: ${ctx.project_code || ''} • ${Number(ctx.system_kwp).toFixed(1)} kWp`;
    }
    if (PAGE_KEY === 'admin') return 'Kurumsal CRM & Onay Asistanı';
    if (PAGE_KEY === 'studio') return '3D Mühendislik & TKGM Asistanı';
    return 'GES Mühendis & Satış Asistanı';
  }

  function initWidget() {
    injectStyles();

    const fab = document.createElement('button');
    fab.type = 'button';
    fab.className = 'sa-bot-fab';
    fab.id = 'saBotFab';
    fab.setAttribute('aria-label', 'SolarAgent AI Asistan');
    fab.innerHTML = `
      <span class="sa-bot-orb">☀</span>
      <span>AI Mühendis Asistan</span>
      <span class="sa-bot-dot"></span>
    `;

    const panel = document.createElement('aside');
    panel.className = 'sa-bot-panel sa-hidden';
    panel.id = 'saBotPanel';
    panel.innerHTML = `
      <div class="sa-bot-head">
        <div class="sa-bot-head-title">
          <span class="sa-bot-orb">☀</span>
          <div>
            <strong>SolarAgent AI Asistan</strong>
            <span class="sa-bot-ctx-pill" id="saBotCtxPill">${getContextLabel()}</span>
          </div>
        </div>
        <button type="button" class="sa-bot-close" id="saBotClose" aria-label="Kapat">✕</button>
      </div>
      <div class="sa-bot-msgs" id="saBotMsgs"></div>
      <div class="sa-chips" id="saBotChips"></div>
      <form class="sa-bot-form" id="saBotForm">
        <input type="text" class="sa-bot-input" id="saBotInput" placeholder="Trafo, ROI, TKGM parsel veya onay sor..." autocomplete="off" />
        <button type="submit" class="sa-bot-send" id="saBotSend">Sor</button>
      </form>
    `;

    document.body.appendChild(fab);
    document.body.appendChild(panel);

    const msgsBox = document.getElementById('saBotMsgs');
    const chipsBox = document.getElementById('saBotChips');
    const inputEl = document.getElementById('saBotInput');
    const sendBtn = document.getElementById('saBotSend');
    const ctxPill = document.getElementById('saBotCtxPill');

    function appendBubble(role, text) {
      const div = document.createElement('div');
      div.className = `sa-msg ${role}`;
      if (role === 'bot') {
        div.innerHTML = formatMarkdownLite(text);
      } else {
        div.textContent = text;
      }
      msgsBox.appendChild(div);
      msgsBox.scrollTop = msgsBox.scrollHeight;
      return div;
    }

    function renderChips(list) {
      chipsBox.innerHTML = '';
      (list || []).forEach((q) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'sa-chip';
        b.textContent = q;
        b.addEventListener('click', () => sendQuestion(q));
        chipsBox.appendChild(b);
      });
    }

    async function sendQuestion(qText) {
      const clean = (qText || '').trim();
      if (!clean || state.busy) return;
      state.busy = true;
      sendBtn.disabled = true;
      inputEl.value = '';
      ctxPill.textContent = getContextLabel();

      appendBubble('user', clean);
      const typingEl = appendBubble('bot', 'Hesaplanıyor...');

      try {
        const resp = await fetch('/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: clean,
            history: state.history.slice(-6),
            page: PAGE_KEY,
            project_context: window.__solarAgentContext || null,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        const reply = resp.ok ? data.reply : (data.detail || 'Şu an yanıt alınamadı.');
        typingEl.innerHTML = formatMarkdownLite(reply);
        state.history.push({ role: 'user', content: clean }, { role: 'assistant', content: reply });
        if (data.suggestions && data.suggestions.length) {
          renderChips(data.suggestions);
        }
      } catch {
        typingEl.textContent = 'Sunucu bağlantısı kurulamadı.';
      } finally {
        state.busy = false;
        sendBtn.disabled = false;
        msgsBox.scrollTop = msgsBox.scrollHeight;
      }
    }

    function toggleOpen(force) {
      state.open = typeof force === 'boolean' ? force : !state.open;
      panel.classList.toggle('sa-hidden', !state.open);
      ctxPill.textContent = getContextLabel();
      if (state.open && msgsBox.children.length === 0) {
        appendBubble(
          'bot',
          'Merhaba! Ben **SolarAgent AI Mühendis & Satış Asistanı**. Ekrandaki aktif santralin **trafo (kVA), masa dizilimi (2P/2L), amortisman (ROI), TKGM çoklu parsel** veya **Admin onay süreci** hakkında soru sorabilirsiniz.'
        );
        renderChips(
          PAGE_KEY === 'admin'
            ? [
                'Proje içi mesajlaşma ve Admin onayı nasıl çalışır?',
                'Satıcı indirim limiti ve $/kWp fiyatları nereden değişir?',
                'PDF tekliflere şirket logosu nasıl eklenir?',
              ]
            : [
                'Bu projede trafo ve OG hücre seçimi nasıl yapıldı?',
                'Amortisman süresini nasıl düşürebiliriz?',
                'Yan yana iki TKGM parseli nasıl birleştirilir?',
                '2P ile 2L masa dizilimi farkı nedir?',
              ]
        );
      }
      if (state.open) setTimeout(() => inputEl.focus(), 80);
    }

    fab.addEventListener('click', () => toggleOpen());
    document.getElementById('saBotClose').addEventListener('click', () => toggleOpen(false));
    document.getElementById('saBotForm').addEventListener('submit', (e) => {
      e.preventDefault();
      sendQuestion(inputEl.value);
    });

    window.addEventListener('solaragent:analysis', () => {
      ctxPill.textContent = getContextLabel();
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initWidget);
  } else {
    initWidget();
  }
})();
