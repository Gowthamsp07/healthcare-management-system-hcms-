(() => {
  const changedPath = path => /^\/(patient|doctor|appointment|department|nurse|medication|room|procedure|prescribes|undergoes|assistant\/execute)(\/|$)/.test(path);
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('gm-care-live-data') : null;
  if (channel) channel.onmessage = () => window.location.reload();
  else window.addEventListener('storage', event => { if (event.key === 'gm-care-live-data') window.location.reload(); });

  const announceDataChanged = () => {
    if (channel) channel.postMessage({changed: true, at: Date.now()});
    else {
      localStorage.setItem('gm-care-live-data', String(Date.now()));
      localStorage.removeItem('gm-care-live-data');
    }
  };

  const originalFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    const url = new URL(typeof input === 'string' ? input : input.url, location.href);
    const response = await originalFetch(input, init);
    if (method !== 'GET' && response.ok && changedPath(url.pathname)) announceDataChanged();
    return response;
  };

  const originalXhrOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function(method, url, ...rest) {
    this._gmCareMethod = String(method || 'GET').toUpperCase();
    this._gmCarePath = new URL(url, location.href).pathname;
    return originalXhrOpen.call(this, method, url, ...rest);
  };
  const originalXhrSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.send = function(...args) {
    this.addEventListener('loadend', () => {
      if (this.status >= 200 && this.status < 300 && this._gmCareMethod !== 'GET' && changedPath(this._gmCarePath || '')) announceDataChanged();
    }, {once: true});
    return originalXhrSend.apply(this, args);
  };

  const style = document.createElement('style');
  style.textContent = `
  .ac-fab{position:fixed;right:22px;bottom:22px;z-index:9000;border:0;border-radius:16px;background:#0d725c;color:#fff;padding:13px 17px;font:600 13px 'DM Sans',Arial,sans-serif;box-shadow:0 8px 28px #102b2540;cursor:pointer}.ac-fab:hover{background:#095b49}.ac-panel{position:fixed;right:22px;bottom:78px;z-index:9000;width:min(380px,calc(100vw - 28px));height:min(530px,calc(100vh - 110px));display:none;flex-direction:column;background:#fff;border:1px solid #dce9e5;border-radius:18px;box-shadow:0 16px 55px #102b2530;overflow:hidden;color:#183438;font:13px 'DM Sans',Arial,sans-serif}.ac-panel.open{display:flex}.ac-head{padding:16px 17px;background:#09252a;color:#fff;display:flex;align-items:center;justify-content:space-between}.ac-head b{font-size:14px}.ac-head small{display:block;color:#9ebdb6;margin-top:3px;font-size:10px}.ac-close{background:transparent;color:#d6e7e3;border:0;font-size:20px;cursor:pointer}.ac-feed{padding:14px;overflow:auto;display:flex;flex-direction:column;gap:10px;flex:1;background:#f7faf9}.ac-msg{max-width:91%;padding:10px 12px;border-radius:12px;line-height:1.5;white-space:pre-wrap}.ac-msg.bot{align-self:flex-start;background:white;border:1px solid #e5eeeb}.ac-msg.user{align-self:flex-end;background:#d8f5e9;color:#164f42}.ac-form{display:flex;gap:8px;padding:12px;border-top:1px solid #e4eceb}.ac-form input{min-width:0;flex:1;border:1px solid #dae6e3;border-radius:10px;padding:10px 11px;font:inherit;outline-color:#49b796}.ac-form button,.ac-login button{border:0;background:#15775f;color:#fff;border-radius:10px;padding:0 14px;font:600 12px Arial,sans-serif;cursor:pointer}.ac-login-wrap{position:fixed;inset:0;z-index:10000;background:#071b22b8;display:grid;place-items:center;padding:18px;font-family:Arial,sans-serif}.ac-login{width:min(390px,100%);background:white;border-radius:18px;padding:25px;box-shadow:0 20px 65px #0004}.ac-login h2{margin:0 0 7px;color:#102a30}.ac-login p{font-size:12px;line-height:1.5;color:#718489;margin:0 0 17px}.ac-login label{display:block;font-size:11px;font-weight:700;color:#456064;margin:12px 0 6px}.ac-login input{width:100%;box-sizing:border-box;padding:11px;border:1px solid #dce8e4;border-radius:9px;font-size:14px}.ac-login button{width:100%;padding:11px;margin-top:16px}.ac-login .error{min-height:17px;color:#b43d47;font-size:11px;margin-top:9px}.ac-note{font-size:10px;color:#849493;margin:0 14px 9px}.ac-confirm{border:0;border-radius:9px;background:#13775f;color:white;font:600 11px Arial,sans-serif;padding:8px 11px;margin-top:8px;cursor:pointer}.ac-confirm:disabled{opacity:.55;cursor:wait}.ac-meta{display:block;color:#819391;font-size:10px;margin-top:6px}@media(max-width:500px){.ac-fab{right:14px;bottom:14px}.ac-panel{right:14px;bottom:68px}}`;
  document.head.appendChild(style);

  function showLogin() {
    if (document.querySelector('.ac-login-wrap')) return;
    const wrap = document.createElement('div');
    wrap.className = 'ac-login-wrap';
    wrap.innerHTML = '<form class="ac-login"><h2>Welcome to GM Care</h2><p>Sign in to view clinic records and use the private assistant.</p><label for="ac-user">Username</label><input id="ac-user" name="username" autocomplete="username" required><label for="ac-pass">Password</label><input id="ac-pass" name="password" type="password" autocomplete="current-password" required><button type="submit">Sign in</button><div class="error" role="status"></div></form>';
    wrap.querySelector('form').addEventListener('submit', async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const error = form.querySelector('.error');
      const button = form.querySelector('button');
      button.disabled = true;
      try {
        const response = await fetch('/auth/login', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:form.username.value,password:form.password.value})});
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Sign in failed.');
        location.reload();
      } catch (reason) { error.textContent = reason.message; button.disabled = false; }
    });
    document.body.appendChild(wrap);
  }

  async function addAssistant() {
    let assistantContext = null;
    const button = document.createElement('button');
    button.className = 'ac-fab';
    button.type = 'button';
    button.textContent = '✦ AI Bot';
    button.setAttribute('aria-label', 'Open AI Bot');
    const panel = document.createElement('section');
    panel.className = 'ac-panel';
    panel.innerHTML = '<header class="ac-head"><div><b>AI Bot</b><small>Live clinic data · sources shown</small></div><button class="ac-close" aria-label="Close AI Bot">×</button></header><div class="ac-feed" aria-live="polite"></div><p class="ac-note">Operational context only · not medical advice</p><form class="ac-form"><input name="question" maxlength="500" placeholder="Ask a question or book a visit…" autocomplete="off" required><button type="submit">Ask</button></form>';
    document.body.append(button, panel);
    const feed = panel.querySelector('.ac-feed');
    const addMessage = (text, role) => { const item = document.createElement('div'); item.className = `ac-msg ${role}`; item.textContent = text; feed.appendChild(item); feed.scrollTop = feed.scrollHeight; };
    addMessage('I can summarize the current scenario and retrieve demo or local legacy records. I can draft demo appointments, reschedules and care assignments; you approve every write before it is saved.', 'bot');
    button.addEventListener('click', () => { panel.classList.toggle('open'); if (panel.classList.contains('open')) panel.querySelector('input').focus(); });
    panel.querySelector('.ac-close').addEventListener('click', () => panel.classList.remove('open'));
    panel.querySelector('form').addEventListener('submit', async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const question = form.question.value.trim();
      if (!question) return;
      form.question.value = '';
      addMessage(question, 'user');
      const pending = document.createElement('div'); pending.className = 'ac-msg bot'; pending.textContent = 'Checking live records…'; feed.appendChild(pending); feed.scrollTop = feed.scrollHeight;
      try {
        const response = await fetch('/assistant', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({question, context:assistantContext})});
        const contentType = response.headers.get('content-type') || '';
        if (!contentType.includes('application/json')) throw new Error('The AI Bot endpoint returned a webpage instead of JSON. Refresh GM Care and try again.');
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Could not answer that right now.');
        pending.textContent = result.answer;
        if (result.context) assistantContext = result.context;
        if (result.sources && result.sources.length) {
          const sources = document.createElement('small');
          sources.className = 'ac-meta';
          sources.textContent = `Sources: ${result.sources.join(', ')} · ${result.mode}`;
          pending.appendChild(sources);
        }
        if (result.proposal) {
          const confirm = document.createElement('button');
          confirm.type = 'button';
          confirm.className = 'ac-confirm';
          confirm.textContent = 'Confirm and save';
          pending.appendChild(document.createElement('br'));
          pending.appendChild(confirm);
          confirm.addEventListener('click', async () => {
            confirm.disabled = true;
            confirm.textContent = 'Saving…';
            try {
              const saved = await fetch('/assistant/execute', {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({proposal:result.proposal})});
              if (!(saved.headers.get('content-type') || '').includes('application/json')) throw new Error('The save endpoint returned a webpage instead of JSON. Refresh GM Care and try again.');
              const receipt = await saved.json();
              if (!saved.ok) throw new Error(receipt.error || 'Could not save this operation.');
              confirm.remove();
              addMessage(`${receipt.message} You can ask for an updated scenario now.`, 'bot');
              window.setTimeout(() => window.location.reload(), 900);
            } catch (reason) { confirm.disabled = false; confirm.textContent = 'Confirm and save'; addMessage(reason.message, 'bot'); }
          });
        }
      } catch (reason) { pending.textContent = reason.message; }
      feed.scrollTop = feed.scrollHeight;
    });
  }

  fetch('/auth/status', {credentials:'same-origin',cache:'no-store'}).then(response => response.json()).then(state => { if (state.required && !state.authenticated) showLogin(); }).catch(() => {});
  addAssistant();
})();

