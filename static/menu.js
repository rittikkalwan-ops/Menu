const $ = s => document.querySelector(s);
const el = (t, c, ...k) => { const e = document.createElement(t); if (c) e.className = c; k.forEach(x => x != null && e.append(x)); return e; };
const inr = n => '₹' + Number(n).toLocaleString('en-IN');
let data, diet = 'all', term = '';

async function load() {
  try { data = await (await fetch('/api/menu')).json(); } catch { $('#list').textContent = 'Could not load the menu. Please refresh.'; return; }
  const r = data.restaurant;
  document.title = r.name + ' · Menu';
  buildDiet(r.diet_filter);
  $('#rname').textContent = r.name; $('#tagline').textContent = r.tagline;
  const logo = $('#logo'); logo.replaceChildren();
  if (r.logo) { const i = el('img'); i.src = '/img/' + r.logo; i.alt = r.name + ' logo'; logo.append(i); }
  else logo.append(el('span', 'mono', (r.name.trim()[0] || '★').toUpperCase()));
  const o = $('#offers'); o.replaceChildren();
  o.hidden = !data.offers.length;
  data.offers.forEach(x => o.append(el('div', 'offer', el('b', '', '✦ ' + x.title), el('span', '', x.details))));
  render();
}

function buildDiet(on) {
  const old = document.querySelector('.vegtoggle'); if (!old) return;
  if (!on) { diet = 'all'; old.remove(); return; }
  const seg = el('div', 'diet');
  [['all', 'All'], ['veg', 'Veg'], ['nonveg', 'Non-Veg']].forEach(([k, l]) => {
    const b = el('button', 'dbtn' + (k === 'all' ? ' on' : ''), k === 'all' ? null : el('i', 'dot ' + (k === 'veg' ? 'v' : 'nv')), l);
    b.type = 'button';
    b.onclick = () => { diet = k; seg.querySelectorAll('.dbtn').forEach(x => x.classList.toggle('on', x === b)); render(); };
    seg.append(b);
  });
  old.replaceWith(seg);
}

function dishCard(d) {
  const media = el('div', 'thumb');
  if (d.image_id) { const i = el('img'); i.loading = 'lazy'; i.alt = d.name; i.src = '/img/' + d.image_id; media.append(i); }
  else media.append(el('span', 'mono sm', d.name[0].toUpperCase()));
  const price = el('div', 'price');
  if (d.offer_price != null) price.append(el('b', '', inr(d.offer_price)), el('s', '', inr(d.price)));
  else price.append(el('b', '', inr(d.price)));
  const title = el('h3', '', el('i', 'dot ' + (d.veg ? 'v' : 'nv'), ''), d.name);
  title.firstChild.title = d.veg ? 'Vegetarian' : 'Non-vegetarian';
  const info = el('div', 'info', title, el('p', 'desc', d.description), price);
  if (d.offer_price != null && d.available) info.append(el('span', 'badge', 'OFFER'));
  if (!d.available) info.append(el('span', 'badge out', 'SOLD OUT'));
  return el('article', 'dish' + (d.available ? '' : ' off'), media, info);
}

function render() {
  const t = term.toLowerCase(), list = $('#list'), chips = $('#chips');
  list.replaceChildren(); chips.replaceChildren();
  let shown = 0;
  data.categories.forEach(c => {
    const ds = c.dishes.filter(d => (diet === 'all' || (diet === 'veg') === d.veg) && (!t || (d.name + ' ' + d.description).toLowerCase().includes(t)));
    if (!ds.length) return; shown++;
    const sec = el('section', 'cat', el('h2', '', c.name)); sec.id = 'c' + c.id;
    ds.forEach(d => sec.append(dishCard(d))); list.append(sec);
    const b = el('button', 'chip', c.name); b.onclick = () => sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    chips.append(b);
  });
  if (!shown) list.append(el('p', 'muted center', data.categories.length ? 'No dishes match your search.' : 'The menu is being updated. Please check back soon.'));
}

$('#q').addEventListener('input', e => { term = e.target.value; render(); });
load();
