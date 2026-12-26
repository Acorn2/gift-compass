'use strict';
const $ = (q) => document.querySelector(q),
  $$ = (q) => [...document.querySelectorAll(q)];
const glyph = (name) => '<svg class="ico" aria-hidden="true"><use href="#' + name + '"/></svg>';
const esc = (s) =>
  String(s)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');

const { meta, gifts } = JSON.parse($('#data').textContent);
const labels = ['全部', ...new Set(gifts.map((g) => g.category))];
const letters = 'ABCD',
  notes = gifts.map((g) => g.note),
  featured = [0, 1, 2];
const data = gifts.map((g, i) => {
  const photos = $$('#photos-' + i + ' img').map((el) => el.src);
  return { ...g, photos, cat: labels.indexOf(g.category) };
});
function img(i, k = 0, cls = '') {
  const g = data[i];
  if (!g.photos.length) return '<span class="ghost">' + esc(g.name) + '<small>实物图待核</small></span>';
  return '<img class="' + cls + '" src="' + g.photos[k] + '" alt="' + esc(g.name) + '">';
}
const max = 4;
let cat = 0,
  picked = [],
  page = 'gallery',
  current = 0,
  fromPage = 'gallery',
  fromShare = 'gallery',
  sample = false,
  visible = [],
  slides = [],
  timer,
  shareList = [],
  messageChanged = false;
const positions = { gallery: 0, saved: 0, item: 0, share: 0 };

const all = data.map((g, i) => i),
  amount = (i) => data[i].amount;
const seal = $('#stampArt');
let mode = 'recommend',
  others = false,
  skipped = [];
const star =
  '<svg class="star" viewBox="0 0 22 22" aria-hidden="true"><path d="M10 1Q11 10 20 11Q11 12 10 21Q9 12 0 11Q9 10 10 1"/><path d="M18 0L19 3 22 4 19 5 18 8 17 5 14 4 17 3Z"/></svg>';
const squiggle =
  '<svg viewBox="0 0 142 10" fill="none" preserveAspectRatio="none" aria-hidden="true"><path d="M2 7Q67 -1 140 4M18 9Q67 3 102 6" stroke="currentColor" stroke-linecap="round" stroke-width="1.7"/></svg>';
const captionHeart =
  '<svg viewBox="0 0 56 35" fill="none" aria-hidden="true"><path d="M2 30Q18 27 26 17C42 -5 46 9 37 15L23 27C5 5 16 0 25 16Q32 28 54 22" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
function pickButton(i, small = false) {
  return (
    '<button data-do="pick" data-id="' +
    i +
    '" class="recpick ' +
    (small ? 'alt-choice' : 'pill filled') +
    '"></button>'
  );
}
function refreshPicks() {
  $$('.recpick').forEach((el) => {
    const on = picked.includes(+el.dataset.id),
      small = el.classList.contains('alt-choice');
    el.classList.toggle('picked', on);
    if (!small) el.classList.toggle('filled', !on);
    el.setAttribute('aria-pressed', String(on));
    el.innerHTML = glyph('heart') + (on ? '已选入' : small ? '选入卡片' : '选入礼物卡');
  });
}

function renderPicks() {
  const available = all.filter((id) => !skipped.includes(data[id].family));
  const families = new Set();
  featured.length = 0;
  for (const id of available) {
    const family = data[id].family;
    if (families.has(family)) continue;
    featured.push(id);
    families.add(family);
    if (featured.length === 3) break;
  }
  const i = featured[0],
    r = data[i],
    n = available.filter((id) => data[id].photos.length && !featured.includes(id)).length;
  const hasPhotos = available.some((id) => data[id].photos.length);
  $('.more-ideas').hidden = !hasPhotos;
  $('.top-links [data-do=wall]').hidden = !hasPhotos;
  $('.more-ideas p').textContent = n
    ? '再看看另外 ' + n + ' 件，每件都附了一句选它的理由。'
    : '在灵感墙中对照这次的选择。';
  const intro = esc(i === 0 ? meta.headline : r.name);
  const prefix = intro.match(/^(我会送[他她你]?(?:一[台本只张对份个套件条支块瓶盏盒])?|首选)/u);
  const offset = intro.endsWith(esc(r.name)) ? intro.length - esc(r.name).length : prefix?.[0].length || 0;
  const title = intro.slice(0, offset) + '<em>' + intro.slice(offset) + squiggle + '</em>';
  const why = i === 0 ? meta.reason : r.condition.replace(/[。，]$/, '') + '。' + r.why;
  const skip =
    featured.length > 1
      ? '<button class="skip" data-do="swap">已有同类，换一个 ' + glyph('arr') + '</button>'
      : '';
  const reset = skipped.length ? '<button class="skip" data-do="reset">恢复原推荐</button>' : '';
  $('#feature').innerHTML =
    '<div class="ritual"><button class="memo" data-do="detail" data-id="' +
    i +
    '" aria-label="查看详情">' +
    img(i) +
    '<span class="inscription">' +
    (meta.birthday ? 'A birthday to keep' : 'A little something') +
    captionHeart +
    '</span></button></div>' +
    '<div class="feature-copy"><p class="status" ' +
    (meta.status ? '' : 'hidden') +
    '>' +
    esc(meta.status) +
    '</p><div class="eyebrow"><strong>' +
    star +
    (skipped.length ? '调整后的首选' : '我的首选') +
    '</strong><i></i>' +
    esc(meta.context) +
    '</div>' +
    '<h1>' +
    title +
    '</h1><div class="item-meta"><b>' +
    esc([r.brand, r.model].filter(Boolean).join(' ') || r.name) +
    '</b><span class="value">' +
    r.price +
    '</span><small>' +
    r.type +
    '</small></div>' +
    '<p class="reason">' +
    esc(why) +
    '</p><div class="tip"><h3>' +
    (meta.birthday ? '生日那天' : '可以这样送') +
    '</h3><p>' +
    esc(r.give) +
    '</p></div>' +
    '<div class="budget"><span>' +
    esc(r.budget) +
    '</span><b>预计 ' +
    r.sum +
    '</b></div>' +
    '<div class="main-actions">' +
    pickButton(i) +
    '<button class="pill" data-do="detail" data-id="' +
    i +
    '">详情与出处 ' +
    glyph('right') +
    '</button>' +
    skip +
    reset +
    '</div></div>';
  $('.ritual').appendChild(seal);
  seal.hidden = false;
  $('.other-title').hidden = featured.length < 2;
  $('.other-title h2').textContent =
    featured.length === 3 ? '什么时候，我会改选这两件？' : '什么时候，我会改选这一件？';
  $('#twins').innerHTML = featured
    .slice(1)
    .map((id, k) => {
      const g = data[id];
      return (
        '<article class="alternate"><button class="alt-photo" data-do="detail" data-id="' +
        id +
        '">' +
        img(id) +
        '</button><div class="alt-text"><div class="intent"><i>0' +
        (k + 2) +
        '</i>' +
        esc(g.condition) +
        '</div><h3>' +
        esc(g.name) +
        '</h3><div class="alt-name">' +
        esc(g.brand) +
        '<b>' +
        g.price +
        '</b>' +
        g.type +
        '</div><p>' +
        esc(g.why) +
        '</p><div class="alt-actions">' +
        pickButton(id, true) +
        '<button class="see" data-do="detail" data-id="' +
        id +
        '">详情与出处 ' +
        glyph('out') +
        '</button></div></div></article>'
      );
    })
    .join('');
  $('#checklist').innerHTML =
    [...r.details, ...r.prep].map((t) => '<label><input type="checkbox"> ' + esc(t) + '</label>').join('') +
    '<p>' +
    esc(r.check) +
    '</p>';
  refreshPicks();
}
async function copyList() {
  try {
    await navigator.clipboard.writeText($('#checklist').innerText);
    notify('准备清单已复制。');
  } catch {
    notify('当前浏览器无法复制，请手动选取清单。');
  }
}
function changeMode(next, rest = false) {
  if (page !== 'gallery') show('gallery');
  mode = next;
  $('#editorial').hidden = next !== 'recommend';
  $('#collection').hidden = !$('#editorial').hidden;
  if (next === 'wall') {
    others = rest;
    cat = 0;
    $('#sorter').value = '0';
    gallery();
  }
  show('gallery');
  scrollTo(0, 0);
}

function swapLead(reset = false) {
  if (reset) skipped = [];
  else skipped.push(data[featured[0]].family);
  picked = picked.filter((i) => !skipped.includes(data[i].family));
  if (!reset) notify('已排除这一类礼物，并更新已选卡片。');
  renderPicks();
  head();
  scrollTo(0, 0);
}
renderPicks();
function notify(t) {
  clearTimeout(timer);
  $('#toast').textContent = t;
  $('#toast').hidden = false;
  timer = setTimeout(() => ($('#toast').hidden = true), 2300);
}
function head() {
  refreshPicks();
  $$('.top-links button').forEach((el) =>
    el.setAttribute('aria-pressed', String(page === 'gallery' && el.dataset.do === mode)),
  );

  $('#count').textContent = picked.length;
  $('#showSaved').classList.toggle('has', picked.length > 0);
  $('#showSaved').setAttribute('aria-label', '查看已选的 ' + picked.length + ' 件礼物');
  $('#showShare').hidden = page === 'share';
  let tray = $('#tray');
  tray.hidden = !picked.length || page !== 'gallery' || mode !== 'wall';
  if (!tray.hidden)
    tray.innerHTML =
      '<div class="tray-pics">' +
      picked
        .map(
          (i) =>
            '<button data-do="pick" data-id="' +
            i +
            '" title="移除' +
            esc(data[i].name) +
            '" aria-label="移除' +
            esc(data[i].name) +
            '">' +
            img(i) +
            '<b>×</b></button>',
        )
        .join('') +
      '</div><button class="textbtn" data-do="saved">已选 ' +
      picked.length +
      ' / ' +
      max +
      '</button><button class="pill filled" data-do="share">制作礼物卡 ' +
      glyph('arr') +
      '</button>';
  $$('.sel').forEach((b) => {
    const i = +b.dataset.id,
      has = picked.includes(i);
    b.setAttribute('aria-pressed', String(has));
    b.setAttribute('aria-label', (has ? '取消选择' : '选入礼物卡') + ' · ' + data[i].name);
  });
  if (page === 'item') {
    let b = $('#selectItem'),
      on = picked.includes(current);
    b.setAttribute('aria-pressed', String(on));
    b.className = 'pill ' + (on ? 'picked' : 'filled');
    b.innerHTML = glyph('heart') + (on ? '已选入礼物卡 · 点击移除' : '选入礼物卡');
  }
}
function show(p, restore = false) {
  if (page !== p) {
    positions[page] = scrollY;
    if (page === 'gallery' && !history.state?.book) history.pushState({ book: true }, '');
    else if (p === 'gallery' && history.state?.book) history.back();
  }
  page = p;
  for (const s of $$('main>section')) s.hidden = s.id !== p;
  head();
  window.scrollTo(0, restore ? positions[p] : 0);
}

function tile(i) {
  const g = data[i];
  return (
    '<article class="tile"><button class="open" data-do="detail" data-id="' +
    i +
    '"><span class="photo">' +
    img(i) +
    '</span><span class="hook">' +
    esc(g.hook) +
    '</span><span class="info"><strong>' +
    esc(g.brand || g.type) +
    '</strong><span class="price">' +
    g.price +
    '</span></span><span class="name">' +
    esc(g.name) +
    '</span></button><button class="sel" data-do="pick" data-id="' +
    i +
    '">' +
    glyph('heart') +
    '</button></article>'
  );
}
function gallery() {
  const active = all.filter((i) => !skipped.includes(data[i].family) && data[i].photos.length);
  const n = active.filter((i) => !featured.includes(i)).length;
  if (!n) others = false;
  $('#wallNote').textContent = !active.length
    ? '本轮没有已核实的实物图，请回到推荐查看待核方向。'
    : (others ? '另外 ' + n : '全部 ' + active.length) + ' 件 · 参考价与预算口径见详情';
  $('#range').hidden = !n;
  $('#range').textContent = others ? '查看全部 ' + active.length + ' 件 →' : '只看其余 ' + n + ' 件 →';
  const ids = active.filter((i) => !others || !featured.includes(i));
  $('#cats').innerHTML = labels
    .map((n, i) =>
      i && !ids.some((id) => data[id].cat === i)
        ? ''
        : '<button data-do="cat" data-id="' +
          i +
          '" aria-pressed="' +
          (i === cat) +
          '">' +
          esc(n) +
          '</button>',
    )
    .join('');
  visible = ids.filter((i) => !cat || cat === data[i].cat);
  const sort = +$('#sorter').value;
  if (sort) visible.sort((a, b) => sort * (amount(a) - amount(b)));
  $('#wall').innerHTML = visible.map(tile).join('');
  head();
}
$('#sorter').onchange = gallery;
window.addEventListener('popstate', () => {
  if (page !== 'gallery') show('gallery', true);
});
history.scrollRestoration = 'manual';
function toggle(i) {
  if (picked.includes(i)) picked = picked.filter((k) => k !== i);
  else if (picked.length === max) {
    notify('一张卡最多选 4 件。点已选的爱心，就能换一件。');
    return;
  } else picked.push(i);
  if (page === 'saved') saved(true);
  else head();
}
function detail(i, change = false) {
  if (!change) {
    fromPage = page;
    slides = (page === 'saved' ? picked : mode === 'recommend' ? featured : visible).slice();
  }
  current = i;
  const g = data[i];
  $('#item').innerHTML =
    '<div class="subnav"><button class="textbtn" data-do="back">' +
    glyph('back') +
    (fromPage === 'saved' ? '我的已选' : mode === 'recommend' ? '返回推荐' : '返回灵感墙') +
    '</button><div class="pager" ' +
    (slides.length === 1 ? 'hidden' : '') +
    '><button class="round" data-do="prev" aria-label="上一件">' +
    glyph('left') +
    '</button>' +
    (slides.indexOf(i) + 1) +
    ' / ' +
    slides.length +
    '<button class="round" data-do="next" aria-label="下一件">' +
    glyph('right') +
    '</button></div></div>' +
    '<div class="detail"><div><figure class="hero-photo">' +
    img(i, 0, 'cover') +
    '</figure><div class="thumbs">' +
    (g.photos.length > 1
      ? g.photos
          .map(
            (p, k) =>
              '<button data-do="photo" data-id="' +
              k +
              '" aria-label="图片 ' +
              (k + 1) +
              '" aria-pressed="' +
              (k === 0) +
              '">' +
              img(i, k) +
              '</button>',
          )
          .join('')
      : '') +
    '</div></div>' +
    '<div class="description"><p class="maker">' +
    esc(g.brand) +
    '</p><h1>' +
    esc(g.name) +
    '</h1><p class="muted">' +
    esc(g.model) +
    '</p><div class="amount"><strong>' +
    g.price +
    '</strong><span>' +
    esc(g.type + ' ' + g.date) +
    ' · 仅供参考</span></div>' +
    '<button class="pill" id="selectItem" data-do="pick" data-id="' +
    i +
    '"></button>' +
    '<div class="insight"><h3>' +
    esc(g.condition) +
    '</h3><p>' +
    esc(g.why) +
    '</p><h3>可以这样送</h3><p>' +
    esc(g.give) +
    '</p><h3>先确认一下</h3><p>' +
    esc(g.check) +
    '</p>' +
    '<h3>预计 ' +
    g.sum +
    '</h3><ul>' +
    [...g.details, ...g.prep].map((t) => '<li>' + esc(t) + '</li>').join('') +
    '</ul></div>' +
    (notes[i] ? '<div class="speak">“' + esc(notes[i]) + '”</div>' : '') +
    '<div class="sources"><span>' +
    (g.refs.length ? '原始出处' : '尚无逐件核验的出处') +
    '</span>' +
    g.refs
      .map(([title, url]) =>
        url
          ? '<a target="_blank" rel="noopener noreferrer" href="' +
            esc(url) +
            '">' +
            esc(title) +
            glyph('out') +
            '</a>'
          : '<span>' + esc(title) + '</span>',
      )
      .join('') +
    '</div></div></div>';
  show('item');
}
function photo(k) {
  const main = $('.hero-photo img');
  main.src = data[current].photos[k];
  main.className = k ? '' : 'cover';
  $$('.thumbs button').forEach((b, j) => b.setAttribute('aria-pressed', String(j === k)));
}
function saved(refresh = false) {
  const y = scrollY;
  $('#saved').innerHTML =
    '<div class="subnav"><button class="textbtn" data-do="home">' +
    glyph('back') +
    '继续挑选</button></div><div class="saved-head"><div><h1>我的已选 · ' +
    picked.length +
    '</h1><p class="muted">每件都是备选，最后让对方挑一件。最多选 4 件。</p></div>' +
    (picked.length
      ? '<button class="pill filled" data-do="share">' + glyph('send') + '制作礼物卡</button>'
      : '') +
    '</div>' +
    (picked.length
      ? '<div class="wall">' + picked.map(tile).join('') + '</div>'
      : '<div class="empty"><p>在推荐页或灵感墙点爱心，把喜欢的礼物放在这里。</p><button class="pill filled" data-do="share">先看一张示例卡 ' +
        glyph('arr') +
        '</button></div>');
  show('saved');
  if (refresh) scrollTo(0, y);
}
function chooseShare(repaint = false) {
  if (!repaint) {
    fromShare = page;
    sample = !picked.length;
  }
  shareList = (sample ? featured : picked).slice();
  if (!shareList.length) {
    show('gallery', true);
    return;
  }
  $('#adopt').hidden = !sample;
  $('#shareIntro').textContent = sample
    ? '这是推荐礼物的分享示例。可以直接修改，也可以回去自己选。'
    : '称呼、署名和每件礼物的留言都能修改。保存后，把图片发给对方就好。';
  $('#edit').innerHTML = shareList
    .map(
      (i, k) =>
        '<div class="editrow">' +
        img(i) +
        '<div><strong>' +
        letters[k] +
        ' · ' +
        esc(data[i].name) +
        '</strong><input class="lineinput" aria-label="给' +
        esc(data[i].name) +
        '的留言" data-note="' +
        i +
        '" maxlength="35" value="' +
        esc(notes[i]) +
        '"></div><button data-do="cut" data-id="' +
        i +
        '" aria-label="从礼物卡移除' +
        esc(data[i].name) +
        '">' +
        glyph('x') +
        '</button></div>',
    )
    .join('');

  if (!messageChanged) $('#message').value = meta.message.slice(0, 58);
  if (!repaint) show('share');
  head();
  draw();
}
function move(delta) {
  detail(slides[(slides.indexOf(current) + delta + slides.length) % slides.length], true);
}
function back() {
  if (page === 'share') {
    if (fromShare === 'item') {
      detail(current, true);
      scrollTo(0, positions.item);
    } else if (fromShare === 'saved') saved();
    else show('gallery', true);
  } else if (page === 'item' && fromPage === 'saved') saved();
  else show('gallery', true);
}
function goHome() {
  show('gallery', true);
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('button[data-do]');
  if (!b) return;
  const n = +b.dataset.id;
  switch (b.dataset.do) {
    case 'home':
      goHome();
      break;
    case 'recommend':
      changeMode('recommend');
      break;
    case 'wall':
      changeMode('wall');
      break;
    case 'more':
      changeMode('wall', true);
      break;
    case 'range':
      changeMode('wall', !others);
      break;
    case 'reset':
      swapLead(true);
      break;
    case 'copyList':
      copyList();
      break;
    case 'swap':
      swapLead();
      break;
    case 'cat':
      cat = n;
      gallery();
      break;
    case 'pick':
      toggle(n);
      break;
    case 'detail':
      detail(n);
      break;
    case 'photo':
      photo(n);
      break;
    case 'saved':
      saved();
      break;
    case 'next':
      move(1);
      break;
    case 'prev':
      move(-1);
      break;
    case 'back':
    case 'return':
      back();
      break;
    case 'share':
      chooseShare();
      break;
    case 'adopt':
      picked = featured.slice();
      sample = false;
      chooseShare(true);
      break;
    case 'cut':
      picked = shareList.filter((i) => i !== n);
      sample = false;
      chooseShare(true);
      break;
    case 'save':
      exportCard(false);
      break;
    case 'copy':
      exportCard(true);
      break;
    case 'top':
      window.scrollTo({ top: 0, behavior: 'smooth' });
      break;
  }
});
document.addEventListener('keydown', (e) => {
  if (e.target.matches('input,textarea,select')) return;
  if (e.key === 'Escape') back();
  if (page === 'item' && ['ArrowLeft', 'ArrowRight'].includes(e.key)) move(e.key === 'ArrowLeft' ? -1 : 1);
});
$('#share').addEventListener('input', (e) => {
  const el = e.target;
  if (el.hasAttribute('data-note')) notes[+el.dataset.note] = el.value;
  if (el.id === 'message') messageChanged = true;
  draw();
});

const images = data.map((g, i) => $('#photos-' + i + ' img'));
const paper = document.createElement('canvas'),
  ctx = paper.getContext('2d', { alpha: false, willReadFrequently: true });
let revision = 0;
const red = '#ac2e38',
  black = '#392c22',
  muted = '#655044',
  cream = '#fff9ed',
  ser = '"Songti SC","STSong","Noto Serif CJK SC",serif',
  it = '"Baskerville","Times New Roman",serif';
function txt(t, x, y, font, color = black, align = 'left', maxWidth = 420) {
  ctx.fillStyle = color;
  ctx.font = font;
  ctx.textAlign = align;
  ctx.fillText(t, x, y, maxWidth);
}
function split(text, font, w) {
  ctx.font = font;
  const rows = [];
  let line = '';
  for (const c of Array.from(text.trim().replace(/\s+/g, ' '))) {
    if (line && ctx.measureText(line + c).width > w && !/[，。！？、；：]/.test(c)) {
      rows.push(line);
      line = '';
    }
    line += c;
  }
  if (line) rows.push(line);
  return rows;
}
function line(x, y, a, b, col, width = 1) {
  ctx.strokeStyle = col;
  ctx.lineWidth = width;
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(a, b);
  ctx.stroke();
}
function shape(d, width = 1.8, color = red) {
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.stroke(new Path2D(d));
}
function stamp(x, y) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(0.16);
  ctx.strokeStyle = red;
  for (const r of [41, 37, 27]) {
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.stroke();
  }
  const chars = meta.birthday ? 'HAPPY BIRTHDAY' : 'WITH LOVE';
  for (let j = 0; j < chars.length; j++) {
    ctx.save();
    ctx.rotate((j - (chars.length - 1) / 2) * 0.198);
    txt(chars[j], 0, -29, 'bold 7.7px ' + it, red, 'center');
    ctx.restore();
  }
  txt('♡   FOR YOU   ♡', 0, 20, 'bold 5.5px ' + it, red, 'center');
  shape(
    'M-16 -1Q0 -8 16 -1L16 10Q0 16 -16 10ZM-16 0Q-12 7 -8 1Q-4 8 0 1Q4 8 8 1Q12 7 16 0M-2 -5V-11H2V-5M0 -13Q-5 -14 1 -20Q6 -14 0 -13M-14 -15v7m-3-3h6m24-4v7m-3-3h6',
    1.4,
  );
  for (let i = 0; i < 3; i++) shape('M-86 ' + (-2 + i * 6) + 'q12 -8 27 0t28 0', 1.15);
  ctx.restore();
}
function framed(im, x, y, w, h, angle) {
  if (!im) {
    txt('♡', x + w / 2, y + h / 2, '42px ' + ser, red, 'center');
    return;
  }
  ctx.save();
  ctx.translate(x + w / 2, y + h / 2);
  ctx.rotate(angle);
  ctx.shadowColor = '#46281442';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 4;
  ctx.fillStyle = '#fff';
  ctx.fillRect(-w / 2 - 5, -h / 2 - 5, w + 10, h + 10);
  ctx.shadowColor = 'transparent';
  const r = Math.max(w / im.naturalWidth, h / im.naturalHeight),
    sw = w / r,
    sh = h / r;
  ctx.drawImage(im, (im.naturalWidth - sw) / 2, (im.naturalHeight - sh) / 2, sw, sh, -w / 2, -h / 2, w, h);
  ctx.restore();
}
async function draw() {
  const ver = ++revision,
    items = shareList.slice(),
    one = items.length === 1;
  $('#downloadCard').disabled = $('#copy').disabled = true;
  try {
    await Promise.all(items.map((i) => images[i]?.decode()));
  } catch {
    notify('有图片无法打开，请换一件再试。');
    return;
  }
  if (ver !== revision) return;
  const intro = split($('#message').value, '16px ' + ser, 406),
    start = 126 + Math.max(1, intro.length) * 24;
  const rowHeight = items.length === 2 ? 175 : 149;
  const h = start + (one ? 403 : items.length * rowHeight) + 119;
  paper.width = 1440;
  paper.height = h * 3;
  ctx.scale(3, 3);
  ctx.fillStyle = cream;
  ctx.fillRect(0, 0, 480, h);
  let seed = 937;
  const rnd = () => {
    seed = (seed * 48271) % 2147483647;
    return seed / 2147483647;
  };
  ctx.fillStyle = '#8744230c';
  for (let i = 0; i < 22000; i++) ctx.fillRect(rnd() * 480, rnd() * h, 0.7, 0.65);
  ctx.save();
  ctx.translate(36, 47);
  ctx.rotate(-0.06);
  txt('To', 0, 0, 'italic 22px ' + it, red);
  txt($('#dear').value.trim() || '你', 34, 0, '600 18px ' + ser, red, 'left', 200);
  shape('M0 7Q44 3 110 7', 1.3);
  ctx.restore();
  stamp(403, 61);
  txt(one ? '想送你这一份。' : '想拆哪一份？', 34, 98, '700 32px ' + ser, black, 'left', 333);
  intro.forEach((s, i) => txt(s, 36, 128 + i * 24, '16px ' + ser, muted, 'left', 406));
  line(35, start, 445, start, '#d6c0ac');
  if (one) {
    const i = items[0];
    framed(images[i], 86, start + 24, 308, 272, -0.033);
    txt(data[i].name, 240, start + 339, '700 23px ' + ser, black, 'center', 400);
    split(notes[i], '16px ' + ser, 380).forEach((s, k) =>
      txt(s, 240, start + 367 + 23 * k, '16px ' + ser, muted, 'center', 386),
    );
  } else
    items.forEach((i, k) => {
      const y = start + k * rowHeight,
        cy = y + rowHeight / 2;
      framed(images[i], 42, cy - 53, 116, 106, k % 2 ? 0.044 : -0.055);
      const msg = split(notes[i], '15px ' + ser, 251),
        ty = cy + 6 - msg.length * 12;
      txt(letters[k], 187, ty, 'italic 27px ' + it, red);
      shape('M185 ' + (ty + 6) + 'q10 -4 22 -4', 1.5);
      txt(data[i].name, 218, ty, '700 18px ' + ser, black, 'left', 225);
      msg.forEach((s, j) => txt(s, 188, ty + 28 + j * 22, '15px ' + ser, muted, 'left', 255));
      if (k < items.length - 1) {
        ctx.setLineDash([3, 4]);
        line(35, y + rowHeight, 445, y + rowHeight, '#d6c0ac');
        ctx.setLineDash([]);
      }
    });
  const bottom = h - 119;
  line(35, bottom, 445, bottom, '#d6c0ac');
  const options = letters.slice(0, items.length).split('');
  const last = options.pop();
  txt(
    one ? '希望你喜欢这份心意。' : '回我 ' + options.join('、') + ' 或 ' + last + ' 就好。',
    36,
    bottom + 36,
    '600 16px ' + ser,
    black,
    'left',
    342,
  );
  if (!one) txt('想留点惊喜，也可以回我「你挑吧」。', 36, bottom + 63, '16px ' + ser, black, 'left', 330);
  ctx.save();
  ctx.translate(382, bottom + 25);
  ctx.rotate(-0.12);
  shape(
    'M28 20C20 2 10 1 5 6-2 17 18 22 28 20ZM31 20C37 6 50-2 56 7 64 20 32 22 31 20ZM26 22C13 25 20 39 3 42M31 22C34 32 35 45 54 40M27 18Q30 16 34 18L33 23Q27 26 26 21Z',
    2.1,
  );
  ctx.restore();
  const signature = $('#from').value.trim();
  if (signature) txt('— ' + signature, 441, h - 26, 'italic 21px ' + it, red, 'right', 234);
  $('#postcard').src = paper.toDataURL('image/jpeg', 0.96);
  $('#downloadCard').disabled = $('#copy').disabled = false;
}
async function exportCard(copy) {
  if ($('#downloadCard').disabled) return;
  if (copy) {
    try {
      await navigator.clipboard.write([
        new ClipboardItem({ 'image/png': new Promise((resolve) => paper.toBlob(resolve, 'image/png')) }),
      ]);
      notify('已复制礼物卡，可以粘贴到聊天里。');
    } catch {
      notify('当前浏览器不支持复制，请保存图片后分享。');
    }
    return;
  }
  const a = document.createElement('a');
  a.download = '给你的礼物卡.png';
  a.href = paper.toDataURL('image/png');
  document.body.appendChild(a);
  a.click();
  a.remove();
}
if (!window.ClipboardItem || !navigator.clipboard?.write) $('#copy').hidden = true;

const audit = $('#audit');
$('.research').append(audit);
window.addEventListener('beforeprint', () => document.body.append(audit));
window.addEventListener('afterprint', () => $('.research').append(audit));
gallery();
document.body.classList.add('active');
