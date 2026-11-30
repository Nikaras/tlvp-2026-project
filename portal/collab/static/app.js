/* CollabField — Vanilla JS (χωρίς build). Ενότητες: helpers, App(state), Navbar, ChatView,
   Popups, Messenger, σελίδες, SSE, init. */
(() => {
  'use strict';

  const BODY = document.body;
  const PAGE = BODY.dataset.page || '';
  const ME = BODY.dataset.userId ? Number(BODY.dataset.userId) : null;
  const MAX_POPUPS = 3;
  const STORE_KEY = 'collab.popups';
  const SSE_EVENTS = ['message', 'contact_request', 'contact_accepted', 'contact_declined'];

  /* ======================= Βοηθητικά ======================= */
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k === 'dataset') Object.assign(node.dataset, v);
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    }
    for (const c of children.flat()) if (c != null && c !== false) node.append(c);
    return node;
  }
  const icon = (name) => el('i', { class: `bi bi-${name}` });

  async function api(method, url, body) {
    const opts = { method, credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    try {
      const res = await fetch(url, opts);
      let data = null;
      if (res.status !== 204) { try { data = await res.json(); } catch { data = null; } }
      return { ok: res.ok, status: res.status, data };
    } catch {
      return { ok: false, status: 0, data: { error: 'Σφάλμα δικτύου. Δοκιμάστε ξανά.' } };
    }
  }
  const errorText = (r, fallback) => (r.data && r.data.error) || fallback;
  const truncate = (t, n) => (t.length > n ? t.slice(0, n).trimEnd() + '…' : t);
  const showMsg = (box, msg) => { if (box) { box.textContent = msg; box.classList.remove('d-none'); } };
  const hideMsg = (box) => { if (box) box.classList.add('d-none'); };

  function fmtTime(d) { return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('el-GR', { hour: '2-digit', minute: '2-digit' }); }
  function fmtDay(d) {
    const today = new Date(); const yest = new Date(); yest.setDate(today.getDate() - 1);
    if (d.toDateString() === today.toDateString()) return 'Σήμερα';
    if (d.toDateString() === yest.toDateString()) return 'Χθες';
    return d.toLocaleDateString('el-GR', { day: 'numeric', month: 'long', year: 'numeric' });
  }
  function fmtShort(iso) {
    if (!iso) return '';
    const d = new Date(iso); if (Number.isNaN(d.getTime())) return '';
    return d.toDateString() === new Date().toDateString() ? fmtTime(d) : d.toLocaleDateString('el-GR');
  }

  function toast(message, kind = 'primary') {
    const box = $('#toast-box'); if (!box) return;
    const t = el('div', { class: `toast align-items-center text-bg-${kind} border-0`, role: 'alert' },
      el('div', { class: 'd-flex' },
        el('div', { class: 'toast-body', text: message }),
        el('button', { type: 'button', class: 'btn-close btn-close-white me-2 m-auto', 'data-bs-dismiss': 'toast', 'aria-label': 'Κλείσιμο' })));
    box.append(t);
    t.addEventListener('hidden.bs.toast', () => t.remove());
    new bootstrap.Toast(t, { delay: 5000 }).show();
  }

  /* ======================= Κατάσταση εφαρμογής ======================= */
  const App = {
    state: null,          // απάντηση του /api/ui/state
    activity: {},         // {conv_id: ISO τελευταίου μηνύματος}
    listeners: new Set(),
    inflight: null,
    again: false,

    on(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); },

    refreshState() {
      if (ME === null) return Promise.resolve();
      if (this.inflight) { this.again = true; return this.inflight; }
      this.inflight = this._fetch().finally(() => {
        this.inflight = null;
        if (this.again) { this.again = false; this.refreshState(); }
      });
      return this.inflight;
    },
    async _fetch() {
      const [s, a] = await Promise.all([api('GET', '/api/ui/state'), api('GET', '/api/ui/activity')]);
      if (!s.ok) return;
      this.state = s.data;
      if (a.ok) this.activity = a.data;
      this.listeners.forEach((fn) => fn());
    },

    /* Νεότερες πρώτα: με βάση το τελευταίο μήνυμα, μετά το id. */
    sortedConversations() {
      if (!this.state) return [];
      const ts = (c) => { const t = Date.parse(this.activity[c.id] || ''); return Number.isNaN(t) ? 0 : t; };
      return [...this.state.conversations].sort((a, b) => ts(b) - ts(a) || b.id - a.id);
    },
  };

  /* ======================= Navbar ======================= */
  function setBadge(node, n) {
    if (!node) return;
    node.textContent = String(n);
    node.classList.toggle('d-none', !n);
  }
  const emptyItem = (text) => el('li', {}, el('span', { class: 'dropdown-item-text text-muted small', text }));

  async function answerRequest(userId, accept) {
    const r = accept ? await api('PUT', `/contacts/${userId}`) : await api('DELETE', `/contacts/${userId}`);
    if (!r.ok) toast(errorText(r, 'Η ενέργεια απέτυχε.'), 'danger');
    App.refreshState();
  }
  async function removeContact(userId, name) {
    if (!confirm(`Να αφαιρεθεί ο/η ${name} από τις επαφές σας;`)) return;
    const r = await api('DELETE', `/contacts/${userId}`);
    if (!r.ok) toast(errorText(r, 'Η αφαίρεση απέτυχε.'), 'danger');
    App.refreshState();
  }

  const Navbar = {
    render() {
      const st = App.state; if (!st) return;
      setBadge($('#nav-conv-badge'), st.unread_conversations);
      setBadge($('#nav-req-badge'), st.pending_requests_count);

      const convs = App.sortedConversations();
      $('#nav-conv-list').replaceChildren(...(convs.length ? convs.map((c) =>
        el('li', {}, el('a', {
          class: `dropdown-item d-flex justify-content-between align-items-center gap-2${c.unseen > 0 ? ' unread' : ''}`,
          href: `/messenger?c=${c.id}`,
          onclick: (ev) => { ev.preventDefault(); openChat(c.id); },
        }, el('span', { class: 'text-truncate', text: c.title }),
          c.unseen > 0 ? el('span', { class: 'badge rounded-pill text-bg-danger', text: String(c.unseen) }) : null)))
        : [emptyItem('Δεν υπάρχουν συνομιλίες.')]));

      const pending = st.contacts.filter((c) => !c.accepted && !c.requested_by_me);
      $('#nav-req-list').replaceChildren(...(pending.length ? pending.map((c) =>
        el('li', { class: 'req-row' },
          el('span', { class: 'text-truncate', text: c.name }),
          el('span', { class: 'btn-group btn-group-sm' },
            el('button', { type: 'button', class: 'btn btn-success', title: 'Αποδοχή', onclick: () => answerRequest(c.user_id, true) }, icon('check-lg')),
            el('button', { type: 'button', class: 'btn btn-outline-danger', title: 'Απόρριψη', onclick: () => answerRequest(c.user_id, false) }, icon('x-lg')))))
        : [emptyItem('Κανένα εκκρεμές αίτημα.')]));

      const accepted = st.contacts.filter((c) => c.accepted);
      $('#nav-contacts-list').replaceChildren(...(accepted.length ? accepted.map((c) =>
        el('li', { class: 'contact-row' },
          el('span', { class: 'text-truncate', text: c.name }),
          el('button', { type: 'button', class: 'btn btn-sm btn-outline-danger', title: 'Αφαίρεση επαφής', onclick: () => removeContact(c.user_id, c.name) },
            icon('person-dash'))))
        : [emptyItem('Δεν έχετε επαφές ακόμα.')]));
    },
  };

  /* ======================= ChatView (popup ή pane του /messenger) ======================= */
  class ChatView {
    constructor(id, opts) {
      this.id = id;
      this.opts = opts;
      this.popup = opts.mode === 'popup';
      this.minimized = !!opts.minimized;
      this.msgs = new Map();
      this.info = null;
      this.hasMore = false;
      this.nextBefore = 0;
      this.initialized = false;
      this.loadingOlder = false;
      this.sending = false;
      this.stale = false;
      this.dead = false;
      this.subSig = '';
      this.build();
      this.unsub = App.on(() => this.renderSub());
      this.load();
    }

    build() {
      const p = this.popup;
      this.titleEl = el('div', { class: 'chat-title text-truncate', text: '…' });
      const back = !p ? el('button', { type: 'button', class: 'btn-icon d-md-none me-1', title: 'Πίσω', onclick: () => this.opts.onBack() }, icon('arrow-left')) : null;
      const minBtn = p ? el('button', { type: 'button', class: 'btn-icon', title: 'Ελαχιστοποίηση', onclick: () => this.setMinimized(!this.minimized) }, icon('dash-lg')) : null;
      const closeBtn = p ? el('button', { type: 'button', class: 'btn-icon', title: 'Κλείσιμο', onclick: () => this.opts.onClose() }, icon('x-lg')) : null;
      const header = el('div', {
        class: 'chat-header',
        onclick: p ? (e) => { if (!e.target.closest('button')) this.setMinimized(!this.minimized); } : null,
      }, back, this.titleEl, minBtn, closeBtn);
      this.subEl = el('div', { class: 'chat-sub d-none' });

      this.list = el('div', { class: 'chat-messages' });
      this.body = el('div', { class: 'chat-body', onscroll: () => { if (this.body.scrollTop === 0) this.loadOlder(); } }, this.list);
      this.errEl = el('div', { class: 'chat-error d-none' });
      this.input = el('textarea', {
        class: 'form-control form-control-sm', rows: '1', placeholder: 'Γράψτε μήνυμα…', maxlength: '2000',
        oninput: () => this.autosize(),
        onkeydown: (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.send(); } },
      });
      this.sendBtn = el('button', { type: 'submit', class: 'btn btn-primary btn-sm', title: 'Αποστολή' }, icon('send-fill'));
      const form = el('form', { class: 'chat-form', onsubmit: (e) => { e.preventDefault(); this.send(); } }, this.input, this.sendBtn);

      this.root = el('div', { class: `chat-window${this.minimized ? ' minimized' : ''}` },
        el('div', { class: 'chat-head' }, header, this.subEl), this.body, this.errEl, form);
    }

    autosize() { this.input.style.height = 'auto'; this.input.style.height = Math.min(this.input.scrollHeight, 96) + 'px'; }
    focus() { if (!this.minimized) this.input.focus(); }
    showError(msg) { showMsg(this.errEl, msg); }
    hideError() { hideMsg(this.errEl); }

    destroy() { this.dead = true; this.unsub(); this.root.remove(); }

    setMinimized(v) {
      this.minimized = v;
      this.root.classList.toggle('minimized', v);
      if (!v) {
        this.root.classList.remove('has-new');
        if (this.stale) this.fetchLatest(true).then(() => App.refreshState());
        else this.body.scrollTop = this.body.scrollHeight;
        this.input.focus();
      }
      if (this.opts.onChange) this.opts.onChange();
    }

    /* ---- Φόρτωση ---- */
    async load() {
      const ok = await this.fetchLatest(true);
      if (ok) App.refreshState();                          // το open() σημάδεψε τα μηνύματα ως διαβασμένα
      else if (this.popup && this.opts.onClose) this.opts.onClose();
    }

    async refresh() {
      if (this.dead) return;
      if (this.popup && this.minimized) {                  // μην «διαβάσεις» μηνύματα σε ελαχιστοποιημένο παράθυρο
        this.stale = true; this.root.classList.add('has-new'); return;
      }
      await this.fetchLatest(false);
    }

    async fetchLatest(forceBottom) {
      const r = await api('GET', `/api/ui/conversations/${this.id}`);
      if (this.dead) return false;
      if (!r.ok) { this.showError(errorText(r, 'Αδυναμία φόρτωσης της συνομιλίας.')); return false; }
      const d = r.data;
      this.applyInfo(d);
      const known = this.msgs.size ? Math.max(...this.msgs.keys()) : -1;
      const first = d.messages.length ? d.messages[0].index : null;
      if (known >= 0 && first !== null && first > known + 1) {   // κενό στο ιστορικό: ξεκίνα από την αρχή
        this.msgs.clear(); this.initialized = false;
      }
      for (const m of d.messages) this.msgs.set(m.index, m);
      if (!this.initialized) { this.hasMore = d.has_more; this.nextBefore = d.next_before; this.initialized = true; }
      this.stale = false;
      this.render(forceBottom ? 'bottom' : 'auto');
      return true;
    }

    async loadOlder() {
      if (this.loadingOlder || !this.hasMore) return;
      this.loadingOlder = true; this.render('keep');
      const r = await api('GET', `/api/ui/conversations/${this.id}?before=${this.nextBefore}`);
      this.loadingOlder = false;
      if (this.dead) return;
      if (!r.ok) { this.showError(errorText(r, 'Αδυναμία φόρτωσης παλαιότερων μηνυμάτων.')); this.render('keep'); return; }
      for (const m of r.data.messages) this.msgs.set(m.index, m);
      this.hasMore = r.data.has_more; this.nextBefore = r.data.next_before;
      this.render('older');
    }

    applyInfo(d) {
      this.info = { kind: d.kind, title: d.title, other: d.other_user_id, members: d.members };
      this.titleEl.textContent = d.title;
      this.subSig = '';                                    // τα μέλη μπορεί να άλλαξαν
      this.renderSub();
    }

    /* ---- Αποστολή ---- */
    async send() {
      const text = this.input.value.trim();
      if (!text || this.sending) return;
      this.sending = true; this.sendBtn.disabled = true; this.hideError();
      const r = await api('POST', `/conversations/${this.id}/messages`, { text });
      this.sending = false; this.sendBtn.disabled = false;
      if (this.dead) return;
      if (!r.ok) { this.showError(errorText(r, 'Η αποστολή απέτυχε.')); return; }
      this.input.value = ''; this.autosize();
      await this.fetchLatest(true);
      App.refreshState();
      this.input.focus();
    }

    /* ---- Σχεδίαση μηνυμάτων ---- */
    render(mode) {
      const box = this.body;
      const prevH = box.scrollHeight, prevTop = box.scrollTop;
      const nearBottom = prevH - prevTop - box.clientHeight < 60;
      const items = [...this.msgs.values()].sort((a, b) => a.index - b.index);
      const isGroup = this.info && this.info.kind === 'group';
      const nodes = [];
      if (this.hasMore) {
        nodes.push(el('button', { type: 'button', class: 'btn btn-sm btn-light border chat-older', disabled: this.loadingOlder,
          onclick: () => this.loadOlder(), text: this.loadingOlder ? 'Φόρτωση…' : 'Φόρτωση παλαιότερων' }));
      }
      if (!items.length) nodes.push(el('div', { class: 'text-center text-muted small my-3', text: 'Δεν υπάρχουν μηνύματα ακόμα.' }));
      let lastDay = '';
      for (const m of items) {
        const d = new Date(m.created_at);
        const day = d.toDateString();
        if (day !== lastDay) { nodes.push(el('div', { class: 'chat-date', text: Number.isNaN(d.getTime()) ? '' : fmtDay(d) })); lastDay = day; }
        const mine = m.from === ME;
        nodes.push(el('div', { class: `chat-msg ${mine ? 'sent' : 'received'}` },
          !mine && isGroup ? el('div', { class: 'chat-author', text: m.author_name }) : null,
          el('div', { class: 'chat-bubble', text: m.text }),
          el('div', { class: 'chat-time', text: fmtTime(d) })));
      }
      this.list.replaceChildren(...nodes);
      if (mode === 'bottom' || (mode === 'auto' && nearBottom)) box.scrollTop = box.scrollHeight;
      else if (mode === 'older') box.scrollTop = prevTop + (box.scrollHeight - prevH);
      else box.scrollTop = prevTop;
    }

    /* ---- Δεύτερη γραμμή κεφαλίδας: κατάσταση επαφής + προσθήκη μέλους ---- */
    renderSub() {
      if (!this.info || this.dead) return;
      const info = this.info;
      const contacts = App.state ? App.state.contacts : [];
      const memberIds = info.members.map((m) => m.id);
      const isPrivate = info.other != null && info.kind !== 'group';
      let status = null;
      if (isPrivate) {
        const c = contacts.find((x) => x.user_id === info.other);
        status = !c ? 'none' : c.accepted ? 'contact' : c.requested_by_me ? 'pending-me' : 'pending-them';
      }
      const candidates = contacts.filter((c) => c.accepted && !memberIds.includes(c.user_id));
      const sig = JSON.stringify([status, candidates.map((c) => c.user_id), memberIds]);
      if (sig === this.subSig) return;                     // μην ξανασχεδιάζεις (κρατά την επιλογή του select)
      this.subSig = sig;

      const parts = [];
      if (status === 'none') {
        const btn = el('button', { type: 'button', class: 'btn btn-sm btn-outline-primary py-0', onclick: () => this.requestContact(btn) },
          icon('person-plus'), ' Αίτημα επαφής');
        parts.push(btn);
      } else if (status === 'contact') parts.push(el('span', { class: 'badge text-bg-success', text: 'Επαφή' }));
      else if (status === 'pending-me') parts.push(el('span', { class: 'badge text-bg-warning', text: 'Σε αναμονή' }));
      else if (status === 'pending-them') parts.push(el('span', { class: 'badge text-bg-warning', text: 'Εκκρεμές αίτημα' }));

      if (info.kind === 'group') {
        parts.push(el('span', { class: 'text-muted text-truncate flex-grow-1', title: info.members.map((m) => m.name).join(', '),
          text: 'Μέλη: ' + info.members.map((m) => m.name).join(', ') }));
      }
      if (candidates.length) {
        const select = el('select', { class: 'form-select form-select-sm py-0', 'aria-label': 'Προσθήκη επαφής' },
          el('option', { value: '', text: 'Προσθήκη επαφής…' }),
          candidates.map((c) => el('option', { value: String(c.user_id), text: c.name })));
        const add = el('button', { type: 'button', class: 'btn btn-sm btn-primary py-0', title: 'Προσθήκη', onclick: () => this.addMember(select, add) }, icon('plus-lg'));
        parts.push(el('span', { class: 'd-flex gap-1 ms-auto' }, select, add));
      }
      this.subEl.replaceChildren(...parts);
      this.subEl.classList.toggle('d-none', parts.length === 0);
    }

    async requestContact(btn) {
      btn.disabled = true; this.hideError();
      const r = await api('POST', '/contacts', { user_id: this.info.other });
      if (!r.ok) { this.showError(errorText(r, 'Το αίτημα επαφής απέτυχε.')); btn.disabled = false; return; }
      await App.refreshState();
    }

    async addMember(select, btn) {
      const uid = Number(select.value);
      if (!uid) return;
      btn.disabled = true; this.hideError();
      const r = await api('POST', `/conversations/${this.id}/members`, { user_id: uid });
      btn.disabled = false;
      if (!r.ok) { this.showError(errorText(r, 'Η προσθήκη μέλους απέτυχε.')); return; }
      await App.refreshState();
      const newId = r.data.id;
      if (newId === this.id) { this.fetchLatest(false); return; }   // ομαδική: προστέθηκε μέλος
      if (this.popup) Popups.open(newId); else Messenger.select(newId);  // ιδιωτική -> νέα ομαδική
    }
  }

  /* ======================= Αναδυόμενα παράθυρα ======================= */
  const Popups = {
    box: null,
    views: new Map(),

    init() { this.box = $('#chat-popups'); },

    open(id, { minimized = false } = {}) {
      if (!this.box) return;
      if (Messenger.activeId === id) return;               // ποτέ popup για τη συνομιλία του /messenger
      const existing = this.views.get(id);
      if (existing) { existing.setMinimized(false); existing.focus(); return; }
      while (this.views.size >= MAX_POPUPS) this.close(this.views.keys().next().value);
      const view = new ChatView(id, {
        mode: 'popup', minimized,
        onClose: () => this.close(id),
        onChange: () => this.persist(),
      });
      this.views.set(id, view);
      this.box.append(view.root);
      this.persist();
      if (!minimized) view.focus();
    },

    close(id) {
      const v = this.views.get(id);
      if (!v) return;
      v.destroy();
      this.views.delete(id);
      this.persist();
    },

    persist() {
      try { sessionStorage.setItem(STORE_KEY, JSON.stringify([...this.views].map(([id, v]) => ({ id, min: v.minimized })))); } catch { /* αγνόησε */ }
    },

    restore() {
      let saved = [];
      try { saved = JSON.parse(sessionStorage.getItem(STORE_KEY) || '[]'); } catch { saved = []; }
      const known = new Set((App.state ? App.state.conversations : []).map((c) => c.id));
      for (const s of saved) if (known.has(s.id)) this.open(s.id, { minimized: !!s.min });
    },
  };

  /* ======================= Σελίδα Messenger ======================= */
  const Messenger = {
    root: null, listEl: null, paneEl: null, placeholder: null,
    activeId: null, view: null,

    init() {
      this.root = $('#messenger'); if (!this.root) return;
      this.listEl = $('#conv-list'); this.paneEl = $('#conv-pane'); this.placeholder = $('#conv-placeholder');
      App.on(() => this.renderList());
      const c = new URLSearchParams(location.search).get('c');
      if (c && Number(c)) this.select(Number(c));
    },

    renderList() {
      if (!this.listEl || !App.state) return;
      const convs = App.sortedConversations();
      this.listEl.replaceChildren(...(convs.length ? convs.map((c) =>
        el('button', {
          type: 'button',
          class: `list-group-item list-group-item-action conv-item${c.unseen > 0 ? ' unread' : ''}${c.id === this.activeId ? ' active' : ''}`,
          onclick: () => this.select(c.id),
        }, el('div', { class: 'd-flex justify-content-between align-items-center gap-2' },
          el('span', { class: 'text-truncate', text: c.title }),
          el('span', { class: 'd-flex align-items-center gap-2 flex-none' },
            el('small', { class: 'text-muted', text: fmtShort(App.activity[c.id]) }),
            c.unseen > 0 ? el('span', { class: 'badge rounded-pill text-bg-danger', text: String(c.unseen) }) : null))))
        : [el('div', { class: 'p-3 text-muted', text: 'Δεν υπάρχουν συνομιλίες.' })]));
    },

    select(id) {
      if (!this.root || this.activeId === id) return;
      Popups.close(id);                                    // όχι ταυτόχρονα popup και pane
      if (this.view) this.view.destroy();
      this.activeId = id;
      this.placeholder.classList.add('d-none');
      this.view = new ChatView(id, { mode: 'pane', onBack: () => this.back() });
      this.paneEl.append(this.view.root);
      this.root.classList.add('show-chat');
      history.replaceState(null, '', `/messenger?c=${id}`);
      this.renderList();
    },

    back() {
      if (this.view) this.view.destroy();
      this.view = null; this.activeId = null;
      this.placeholder.classList.remove('d-none');
      this.root.classList.remove('show-chat');
      history.replaceState(null, '', '/messenger');
      this.renderList();
    },
  };

  /* Ενιαίο σημείο ανοίγματος συνομιλίας (navbar, post, κ.λπ.) */
  function openChat(id) {
    if (Messenger.activeId === id) { if (Messenger.view) Messenger.view.focus(); return; }
    Popups.open(id);
  }

  /* ======================= Κάρτες post & modal ======================= */
  function postCard(p) {
    const author = p.author_name || '';
    const date = p.created_at ? new Date(p.created_at).toLocaleDateString('el-GR') : '';
    return el('div', { class: 'col-12 col-md-6' },
      el('div', {
        class: 'card post-card h-100 shadow-sm', role: 'button', tabindex: '0',
        dataset: { postId: p.id, title: p.title, author, category: p.category, content: p.content },
      }, el('div', { class: 'card-body' },
        el('span', { class: 'badge text-bg-secondary mb-2', text: p.category }),
        el('h5', { class: 'card-title', text: p.title }),
        el('p', { class: 'card-text text-muted small', text: truncate(p.content, 140) }),
        el('div', { class: 'small text-muted' }, icon('person'), ` ${author} · ${date}`))));
  }

  function initPostModal() {
    const modalEl = $('#post-modal'); if (!modalEl) return;
    const modal = new bootstrap.Modal(modalEl);
    const open = (card) => {
      const d = card.dataset;
      $('#pm-title').textContent = d.title;
      $('#pm-author').textContent = d.author;
      $('#pm-category').textContent = d.category;
      $('#pm-content').textContent = d.content;
      $('#pm-link').href = `/posts/${d.postId}`;
      modal.show();
    };
    document.addEventListener('click', (e) => { const c = e.target.closest('.post-card'); if (c) open(c); });
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const c = e.target.closest && e.target.closest('.post-card');
      if (c) { e.preventDefault(); open(c); }
    });
  }

  /* ======================= Σελίδα κλάδου ======================= */
  function initBranch() {
    const main = $('#branch-page'); if (!main) return;
    const perPage = Number(main.dataset.perPage) || 10;
    const grid = $('#post-grid'), empty = $('#empty-state'), more = $('#load-more');
    const spinner = $('#grid-spinner'), errBox = $('#grid-error'), form = $('#search-form');
    const st = { category: main.dataset.root, q: '', page: 1, ticket: 0 };

    async function load(reset) {
      if (reset) { st.page = 1; grid.replaceChildren(); }
      const ticket = ++st.ticket;                          // αγνόηση παλαιών απαντήσεων
      spinner.classList.remove('d-none');
      more.classList.add('d-none'); empty.classList.add('d-none'); hideMsg(errBox);
      const qs = new URLSearchParams({ category: st.category, q: st.q, page: String(st.page) });
      const r = await api('GET', `/posts?${qs}`);
      if (ticket !== st.ticket) return;
      spinner.classList.add('d-none');
      if (!r.ok) {
        if (!reset && st.page > 1) st.page -= 1;
        showMsg(errBox, errorText(r, 'Αδυναμία φόρτωσης των αναρτήσεων.'));
        more.classList.toggle('d-none', grid.children.length === 0);
        return;
      }
      r.data.forEach((p) => grid.append(postCard(p)));
      empty.classList.toggle('d-none', grid.children.length > 0);
      more.classList.toggle('d-none', r.data.length < perPage);
    }

    $$('.cat-filter', main).forEach((btn) => btn.addEventListener('click', () => {
      $$('.cat-filter', main).forEach((b) => b.classList.remove('active', 'btn-primary'));
      btn.classList.add('active');
      st.category = btn.dataset.category;
      load(true);
    }));
    $$('.cat-filter', main)[0].classList.add('active');
    form.addEventListener('submit', (e) => { e.preventDefault(); st.q = form.elements.q.value.trim(); load(true); });
    more.addEventListener('click', () => { st.page += 1; load(false); });
    load(true);
  }

  /* ======================= Σελίδα post ======================= */
  function initPost() {
    const form = $('#contact-form'); if (!form) return;
    const errBox = $('#contact-error');
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); hideMsg(errBox);
      const text = form.elements.text.value.trim();
      if (!text) { showMsg(errBox, 'Γράψτε ένα μήνυμα.'); return; }
      const btn = $('button[type=submit]', form); btn.disabled = true;
      const r = await api('POST', `/posts/${form.dataset.postId}/contact`, { text });
      btn.disabled = false;
      if (!r.ok) { showMsg(errBox, errorText(r, 'Η αποστολή απέτυχε.')); return; }
      form.classList.add('d-none');
      $('#contact-success').classList.remove('d-none');
      await App.refreshState();
      openChat(r.data.id);
    });
  }

  /* ======================= Νέο post ======================= */
  function initNewPost() {
    const form = $('#new-post-form'); if (!form) return;
    const errBox = $('#np-error');
    form.elements.content.addEventListener('input', (e) => { $('#np-counter').textContent = String(e.target.value.length); });
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); hideMsg(errBox);
      const category = form.elements.category.value;
      const title = form.elements.title.value.trim();
      const content = form.elements.content.value.trim();
      if (!category) return showMsg(errBox, 'Επιλέξτε κατηγορία.');
      if (title.length < 5 || title.length > 255) return showMsg(errBox, 'Ο τίτλος πρέπει να έχει 5–255 χαρακτήρες.');
      if (content.length < 20 || content.length > 1000) return showMsg(errBox, 'Το περιεχόμενο πρέπει να έχει 20–1000 χαρακτήρες.');
      const btn = $('button[type=submit]', form); btn.disabled = true;
      const r = await api('POST', '/posts', { category, title, content });
      btn.disabled = false;
      if (r.status === 201) { location.href = `/posts/${r.data.id}`; return; }
      showMsg(errBox, errorText(r, 'Η δημοσίευση απέτυχε.'));    // 422 / 401 κ.λπ.
    });
  }

  /* ======================= Σύνδεση / Εγγραφή ======================= */
  function initAuthForms() {
    $$('form[data-auth]').forEach((form) => form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = $('.form-error', form); hideMsg(errBox);
      const btn = $('button[type=submit]', form); btn.disabled = true;
      const r = await api('POST', form.dataset.auth, Object.fromEntries(new FormData(form)));
      btn.disabled = false;
      if (r.ok) { location.href = '/'; return; }
      showMsg(errBox, errorText(r, 'Η ενέργεια απέτυχε.'));        // 401 / 422
    }));
  }

  /* ======================= Real-time (SSE) ======================= */
  const allChatViews = () => [...Popups.views.values(), Messenger.view].filter(Boolean);
  function convIdOf(data) {
    if (!data) return null;
    const v = data.conversation_id ?? data.conversation ?? data.conv_id;
    return v == null ? null : Number(v);
  }

  async function onSseEvent(kind, data) {
    const cid = convIdOf(data);
    if (kind === 'message') {
      // άγνωστο id -> ανανέωση όλων των ανοιχτών παραθύρων
      const targets = allChatViews().filter((v) => cid === null || v.id === cid);
      await Promise.all(targets.map((v) => v.refresh()));
      if (!targets.length) toast('Έχετε νέο μήνυμα.', 'primary');
    }
    await App.refreshState();                    // μετρητές, dropdowns, κατάσταση επαφής (renderSub)
    if (kind === 'contact_request') toast('Νέο αίτημα επαφής.', 'info');
    else if (kind === 'contact_accepted') toast('Το αίτημα επαφής έγινε αποδεκτό.', 'success');
    else if (kind === 'contact_declined') toast('Το αίτημα επαφής απορρίφθηκε.', 'secondary');
  }

  function connectSse() {
    if (ME === null || !('EventSource' in window)) return;
    const source = new EventSource('/notifications/stream');
    let wasDisconnected = false;
    for (const kind of SSE_EVENTS) {
      source.addEventListener(kind, (ev) => {
        let data = null;
        try { data = JSON.parse(ev.data); } catch { data = null; }
        onSseEvent(kind, data);
      });
    }
    source.addEventListener('error', () => { wasDisconnected = true; });   // το EventSource επανασυνδέεται μόνο του
    source.addEventListener('open', () => {
      if (!wasDisconnected) return;
      wasDisconnected = false;                   // συγχρονισμός για ό,τι χάθηκε στο διάστημα της διακοπής
      allChatViews().forEach((v) => v.refresh());
      App.refreshState();
    });
    window.addEventListener('beforeunload', () => source.close());
  }

  /* ======================= Διάφορα ======================= */
  function initLogout() {
    const btn = $('#logout-btn'); if (!btn) return;
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      await api('POST', '/logout');
      try { sessionStorage.removeItem(STORE_KEY); } catch { /* αγνόησε */ }
      location.href = '/';
    });
  }

  function initOpenChatButtons() {               // κουμπιά με data-open-chat="<id>" (π.χ. στη σελίδα post)
    document.addEventListener('click', (e) => {
      const b = e.target.closest('[data-open-chat]');
      if (b) openChat(Number(b.dataset.openChat));
    });
  }

  function initTooltips() {
    $$('[data-bs-toggle="tooltip"]').forEach((n) => new bootstrap.Tooltip(n));
  }

  /* ======================= Εκκίνηση ======================= */
  async function init() {
    initTooltips();
    initPostModal();
    initOpenChatButtons();
    initAuthForms();
    initLogout();
    if (PAGE === 'branch') initBranch();
    if (PAGE === 'post') initPost();
    if (PAGE === 'new_post') initNewPost();

    if (ME !== null) {
      Popups.init();
      Messenger.init();                          // πρώτα το Messenger, ώστε το Popups να γνωρίζει το ενεργό id
      App.on(() => Navbar.render());
      await App.refreshState();
      Popups.restore();
      connectSse();
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
 
