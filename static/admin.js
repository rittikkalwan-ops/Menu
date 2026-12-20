const $ = s => document.querySelector(s);
const el = (t, c, ...k) => { const e = document.createElement(t); if (c) e.className = c; k.forEach(x => x != null && e.append(x)); return e; };
const inr = n => '₹' + Number(n).toLocaleString('en-IN');
const app = $('#app');
let csrf = '', menu = null, tab = 'menu';

function toast(m, bad) {
  const t = $('#toast'); t.textContent = m; t.className = 'show' + (bad ? ' bad' : '');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = '', 3200);
}
async function api(path, { method = 'GET', json, form } = {}) {
  const o = { method, headers: {}, credentials: 'same-origin' };
  if (method !== 'GET') o.headers['X-CSRF-Token'] = csrf;
  if (json) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(json); }
  if (form) o.body = form;
  const r = await fetch(path, o), d = await r.json().catch(() => ({}));
  if (r.status === 401 && !path.endsWith('/login')) { showLogin(); throw new Error('Please sign in again'); }
  if (!r.ok) throw new Error(d.error || 'Request failed');
  return d;
}
const act = async (fn, ok) => { try { await fn(); if (ok) toast(ok); await refresh(); } catch (e) { toast(e.message, true); } };
const btn = (label, fn, c = 'btn') => { const b = el('button', c, label); b.type = 'button'; b.onclick = fn; return b; };
function field(label, input) { const l = el('label', 'field', el('span', '', label), input); return l; }
function input(type, name, val, extra = {}) { const i = el('input'); i.type = type; i.name = name; if (val != null) i.value = val; Object.assign(i, extra); return i; }

/* ---------- login ---------- */
function showLogin() {
  app.replaceChildren();
  const u = input('text', 'username', '', { autocomplete: 'username', required: true }), p = input('password', 'password', '', { autocomplete: 'current-password', required: true });
  const f = el('form', 'card login', el('h1', '', 'Owner sign in'), field('Username', u), field('Password', p), el('button', 'btn gold', 'Sign in'));
  f.onsubmit = async e => {
    e.preventDefault();
    try { csrf = (await api('/api/admin/login', { method: 'POST', json: { username: u.value, password: p.value } })).csrf; await refresh(); }
    catch (x) { toast(x.message, true); }
  };
  app.append(f);
}

/* ---------- shell ---------- */
async function refresh() { menu = await api('/api/admin/menu'); shell(); }
function shell() {
  app.replaceChildren();
  const bar = el('header', 'bar', el('b', '', menu.restaurant.name), el('a', 'btn sm', 'View public menu'), btn('Sign out', async () => { await api('/api/admin/logout', { method: 'POST' }).catch(() => { }); csrf = ''; showLogin(); }, 'btn sm'));
  bar.children[1].href = '/'; bar.children[1].target = '_blank';
  const tabs = el('nav', 'tabs');
  [['menu', 'Menu'], ['offers', 'Offers'], ['brand', 'Restaurant'], ['qr', 'QR code']].forEach(([k, l]) =>
    tabs.append(btn(l, () => { tab = k; shell(); }, 'tab' + (tab === k ? ' on' : ''))));
  app.append(bar, tabs, { menu: menuTab, offers: offersTab, brand: brandTab, qr: qrTab }[tab]());
  if (tab === 'qr') loadQr();
}

/* ---------- menu tab ---------- */
function menuTab() {
  const wrap = el('main', 'wrap');
  wrap.append(btn('+ Add category', () => { const n = prompt('Category name'); if (n) act(() => api('/api/admin/categories', { method: 'POST', json: { name: n } }), 'Category added'); }, 'btn gold'));
  if (!menu.categories.length) wrap.append(el('p', 'muted', 'No categories yet. Add one to start building your menu.'));
  menu.categories.forEach((c, i) => {
    const head = el('div', 'chead', el('h2', '', c.name),
      btn('↑', () => act(() => api(`/api/admin/categories/${c.id}/move`, { method: 'POST', json: { dir: 'up' } })), 'btn sm'),
      btn('↓', () => act(() => api(`/api/admin/categories/${c.id}/move`, { method: 'POST', json: { dir: 'down' } })), 'btn sm'),
      btn('Rename', () => { const n = prompt('Category name', c.name); if (n) act(() => api('/api/admin/categories/' + c.id, { method: 'PUT', json: { name: n } }), 'Renamed'); }, 'btn sm'),
      btn('Delete', () => { if (confirm(`Delete "${c.name}" and its ${c.dishes.length} dish(es)? This cannot be undone.`)) act(() => api('/api/admin/categories/' + c.id, { method: 'DELETE' }), 'Category deleted'); }, 'btn sm danger'),
      btn('+ Dish', () => dishDialog(null, c.id), 'btn sm gold'));
    head.children[1].disabled = i === 0; head.children[2].disabled = i === menu.categories.length - 1;
    const card = el('section', 'card', head);
    c.dishes.forEach(d => {
      const th = el('div', 'thumb sm'); if (d.image_id) { const im = el('img'); im.src = '/img/' + d.image_id; im.alt = ''; th.append(im); } else th.append(el('span', 'mono sm', d.name[0].toUpperCase()));
      const price = d.offer_price != null ? `${inr(d.offer_price)} (was ${inr(d.price)})` : inr(d.price);
      const sw = el('label', 'switch', input('checkbox', 'available', null, { checked: d.available }), el('span', '', d.available ? 'Available' : 'Sold out'));
      sw.firstChild.onchange = e => act(() => api('/api/admin/dishes/' + d.id, { method: 'PUT', json: { available: e.target.checked ? 1 : 0 } }), 'Availability updated');
      card.append(el('div', 'row', th, el('div', 'grow', el('b', '', d.name), el('div', 'muted', (d.veg ? '🟢 Veg · ' : '🔴 Non-veg · ') + price)), sw,
        btn('Edit', () => dishDialog(d, c.id), 'btn sm'),
        btn('Delete', () => { if (confirm(`Delete "${d.name}"?`)) act(() => api('/api/admin/dishes/' + d.id, { method: 'DELETE' }), 'Dish deleted'); }, 'btn sm danger')));
    });
    if (!c.dishes.length) card.append(el('p', 'muted pad', 'No dishes in this category yet.'));
    wrap.append(card);
  });
  return wrap;
}

function dishDialog(d, catId) {
  const dlg = el('dialog', 'card'), isNew = !d; d = d || { veg: true, available: true };
  const cat = el('select'); cat.name = 'category_id';
  menu.categories.forEach(c => { const o = el('option', '', c.name); o.value = c.id; if (c.id === catId) o.selected = true; cat.append(o); });
  const veg = el('select'); veg.name = 'veg'; [['1', 'Vegetarian'], ['0', 'Non-vegetarian']].forEach(([v, l]) => { const o = el('option', '', l); o.value = v; if (String(+d.veg) === v) o.selected = true; veg.append(o); });
  const desc = el('textarea'); desc.name = 'description'; desc.rows = 3; desc.maxLength = 400; desc.value = d.description || '';
  const file = input('file', 'image', null, { accept: 'image/*' }), rm = input('checkbox', 'remove_image', null);
  const prev = el('div', 'thumb'); if (d.image_id) { const im = el('img'); im.src = '/img/' + d.image_id; prev.append(im); }
  file.onchange = () => { if (file.files[0]) { prev.replaceChildren(Object.assign(el('img'), { src: URL.createObjectURL(file.files[0]) })); } };
  const form = el('form', 'stack', el('h2', '', isNew ? 'Add dish' : 'Edit dish'),
    field('Category', cat), field('Name', input('text', 'name', d.name || '', { required: true, maxLength: 80 })), field('Description', desc),
    el('div', 'two', field('Price (₹)', input('number', 'price', d.price ?? '', { required: true, min: 0, max: 100000, step: 1 })),
      field('Offer price (₹, optional)', input('number', 'offer_price', d.offer_price ?? '', { min: 0, max: 100000, step: 1 }))),
    field('Type', veg), el('label', 'switch', input('checkbox', 'available', null, { checked: d.available }), el('span', '', 'Available today')),
    field('Photo (JPG/PNG/WEBP, max 8 MB)', file), prev,
    d.image_id ? el('label', 'switch', rm, el('span', '', 'Remove current photo')) : null,
    el('div', 'actions', btn('Cancel', () => dlg.close(), 'btn'), el('button', 'btn gold', 'Save')));
  form.onsubmit = async e => {
    e.preventDefault();
    const fd = new FormData(form); fd.set('available', form.available.checked ? '1' : '0'); fd.set('remove_image', rm.checked ? '1' : '0');
    if (!file.files[0]) fd.delete('image');
    if (!fd.get('offer_price')) fd.set('offer_price', '');
    try { await api(isNew ? '/api/admin/dishes' : '/api/admin/dishes/' + d.id, { method: isNew ? 'POST' : 'PUT', form: fd }); dlg.close(); toast('Dish saved'); await refresh(); }
    catch (x) { toast(x.message, true); }
  };
  dlg.append(form); dlg.onclose = () => dlg.remove(); document.body.append(dlg); dlg.showModal();
}

/* ---------- offers ---------- */
function offersTab() {
  const wrap = el('main', 'wrap'), t = input('text', 'title', '', { placeholder: 'Offer title, e.g. Lunch Combo ₹199', maxLength: 80, required: true }), de = input('text', 'details', '', { placeholder: 'Details (optional)', maxLength: 200 });
  const add = el('form', 'card stack', el('h2', '', 'New offer'), t, de, el('button', 'btn gold', 'Add offer'));
  add.onsubmit = e => { e.preventDefault(); act(() => api('/api/admin/offers', { method: 'POST', json: { title: t.value, details: de.value } }), 'Offer added'); };
  wrap.append(add);
  menu.offers.forEach(o => {
    const sw = el('label', 'switch', input('checkbox', 'active', null, { checked: o.active }), el('span', '', o.active ? 'Showing' : 'Hidden'));
    sw.firstChild.onchange = e => act(() => api('/api/admin/offers/' + o.id, { method: 'PUT', json: { active: e.target.checked ? 1 : 0 } }), 'Offer updated');
    wrap.append(el('div', 'card row', el('div', 'grow', el('b', '', o.title), el('div', 'muted', o.details)), sw,
      btn('Edit', () => { const n = prompt('Title', o.title); if (!n) return; const x = prompt('Details', o.details); act(() => api('/api/admin/offers/' + o.id, { method: 'PUT', json: { title: n, details: x ?? o.details } }), 'Offer updated'); }, 'btn sm'),
      btn('Delete', () => { if (confirm('Delete this offer?')) act(() => api('/api/admin/offers/' + o.id, { method: 'DELETE' }), 'Offer deleted'); }, 'btn sm danger')));
  });
  return wrap;
}

/* ---------- restaurant branding ---------- */
function brandTab() {
  const r = menu.restaurant, file = input('file', 'logo', null, { accept: 'image/*' }), rm = input('checkbox', 'remove_logo', null);
  const prev = el('div', 'thumb logo'); if (r.logo) { const im = el('img'); im.src = '/img/' + r.logo; prev.append(im); }
  file.onchange = () => { if (file.files[0]) prev.replaceChildren(Object.assign(el('img'), { src: URL.createObjectURL(file.files[0]) })); };
  const f = el('form', 'card stack', el('h2', '', 'Restaurant details'), field('Restaurant name', input('text', 'name', r.name, { required: true, maxLength: 60 })),
    field('Tagline', input('text', 'tagline', r.tagline, { maxLength: 120 })), field('Logo (square image works best)', file), prev,
    r.logo ? el('label', 'switch', rm, el('span', '', 'Remove current logo')) : null,
    el('label', 'switch', input('checkbox', 'diet_filter', null, { checked: r.diet_filter }), el('span', '', 'Show All / Veg / Non-Veg buttons on the menu (turn off for a pure-veg restaurant)')), el('button', 'btn gold', 'Save'));
  f.onsubmit = e => {
    e.preventDefault(); const fd = new FormData(f); fd.set('remove_logo', rm.checked ? '1' : '0'); fd.set('diet_filter', f.diet_filter.checked ? '1' : '0'); if (!file.files[0]) fd.delete('logo');
    act(() => api('/api/admin/settings', { method: 'PUT', form: fd }), 'Saved');
  };
  return el('main', 'wrap', f);
}

/* ---------- QR ---------- */
function qrTab() {
  return el('main', 'wrap', el('section', 'card stack center', el('h2', '', 'Your menu QR code'),
    el('div', 'warn', ''), el('img', 'qr'), el('code', '', '…'),
    el('div', 'actions', el('a', 'btn gold', 'Download PNG (print)'), el('a', 'btn', 'Download SVG (vector)')),
    el('p', 'muted', 'The QR encodes only your menu address, never the menu content. Editing dishes, prices or offers never changes it, so printed codes keep working. It only stops working if the website address itself changes.')));
}
async function loadQr() {
  const { url } = await api('/api/admin/qr-info'), c = document.querySelector('.qr').parentElement;
  c.querySelector('img').src = '/api/admin/qr.png?t=' + Date.now(); c.querySelector('code').textContent = url;
  const [a, b] = c.querySelectorAll('a'); a.href = '/api/admin/qr.png?download=1'; b.href = '/api/admin/qr.svg?download=1';
  const h = new URL(url).hostname, w = c.querySelector('.warn');
  if (/^(localhost|127\.|0\.0\.0\.0|192\.168\.|10\.)/.test(h)) w.textContent = '⚠ This address only works on your own computer/network. Do NOT print this QR. Deploy the site, open the dashboard at the live address, then download the QR.';
  else if (url.startsWith('http:')) w.textContent = '⚠ This address is not HTTPS. Set PUBLIC_URL to your https address before printing.';
  else w.hidden = true;
}

api('/api/admin/me').then(d => { csrf = d.csrf; return refresh(); }).catch(showLogin);
