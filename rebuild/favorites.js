/* ============================================================
 * 收藏片段 / 导出记录 · 前端（页面组件 + 适配层）
 * 文案集中在 FAV_UI / EXP_UI，改名只动这里和 favorites-data.js。
 * 演示数据在 favorites-data.js（FAV_DEMO），组件不直接读它，
 * 一律经 FavoritesAPI / ExportsAPI 适配层，后端接入后只换这两个对象。
 * ============================================================ */

const FAV_UI = {
  name: '收藏片段',
  empty: {
    title: '还没有收藏任何片段',
    desc: '在提取结果的试听按钮旁，或剪辑室保存刀点之后，点「收藏这版」，好素材就会攒在这里。'
  },
  labels: {
    play: '试听', playEdit: '播放剪辑版', editor: '进入剪辑室', export: '导出', remove: '取消收藏',
    savedEdit: '已剪辑', lostMedia: '原媒体丢失', note: '收藏备注',
    tabs: { all: '全部', video: '视频', audio: '音频' },
    sortNew: '按收藏时间', sortDuration: '按时长'
  }
};

const EXP_UI = {
  name: '导出记录',
  empty: {
    title: '还没有导出过片段',
    desc: '完成一次导出后，这里会记下作品名、格式、时长、时间和保存位置，随时找回刚才交的那一版。'
  },
  labels: {
    openFolder: '打开文件夹', again: '重新导出', del: '删除记录',
    done: '已导出', missing: '文件已不存在', inProgress: '进行中', cancel: '取消',
    tabs: { all: '全部', video: '视频', audio: '音频' }
  }
};

/* ------------------------------------------------------------
 * 适配层 · 收藏（后端开发者按此契约实现）
 *
 * 收藏对象字段（与 mingle.js 的 clip 对象一致）：
 *   { key, run, id, title?, quote, timecode, duration, durationSec,
 *     startSec, endSec, first, last, mediaType('video'|'audio'),
 *     sourceMedia, index, favoriteAt, favoriteNote?,
 *     savedEdit?{version,label,startSec,endSec,first,last},
 *     mediaPresent, mediaLost? }
 *
 * 1) FavoritesAPI.list() -> Promise<favorites[]>
 *    约定：按收藏时间倒序；演示=读 mingle.favorites（工作台真实收藏）
 *    为空时用 FAV_DEMO；真实实现改走后端。
 * 2) FavoritesAPI.save(clip, extra?) -> Promise<void>
 *    extra: { note? }；收藏发生在剪辑室时必带当时保存的 savedEdit
 *    （剪辑范围 first/last 或 start/end + version）。
 * 3) FavoritesAPI.remove(key) -> Promise<void>
 *    key = run + ':' + id；重复收藏同一 clip 视为更新而非追加。
 * 4) playClip(fav) / openEditor(fav)：复用宿主 dockPlayTrack / roomURL，
 *    真实 url 存在时优先播真实媒体（previewURL 同款规则）。
 * 5) exportClip(fav)：真实接入走 /api/studio/{run}/{id}/bundle?media_only=true，
 *    文件写入成功后必须调用 ExportsAPI.record(...)（见下）。
 * ------------------------------------------------------------ */

/* ------------------------------------------------------------
 * 适配层 · 导出记录（追加式）
 *
 * 记录字段：
 *   { key, name, format('MP4'|'M4A'|'ZIP（带字幕）'), mediaType,
 *     durationLabel, exportedAt, dir, filename, present(true/false),
 *     sizeBytes?, source?{run,id} }
 *
 * 1) ExportsAPI.list() -> Promise<records[]>（时间倒序）
 *    每条渲染前真实实现应 stat(dir+filename)，文件不在则 present=false，
 *    「打开文件夹」禁用，记录保留并可删除。
 * 2) ExportsAPI.record(rec) -> Promise<void>
 *    ⚠ 只在客户端确认文件写入成功后调用——用户取消保存对话框
 *    或写入失败时不得留下「已导出」记录。
 * 3) ExportsAPI.openFolder(rec) -> void
 *    浏览器无法直接打开资源管理器；真实实现需后端提供
 *    POST /api/mingle/reveal { path }（带 X-Mingle-Token），
 *    由宿主调用 explorer /select,"<绝对路径>"。演示降级为复制路径。
 * 4) ExportsAPI.remove(key) -> Promise<void>（只删记录，不动文件）
 * 5) ExportsAPI.inProgress() -> Promise<jobs[]>
 *    批量导出（一次九个片段）启用后返回进行中任务：
 *    { key, name, pct, totalLabel }；每行提供「取消」。
 * ------------------------------------------------------------ */

/* 真实存储在后端 sqlite（works.sqlite3）。demo 兜底只在后端不可达（纯前端开发）时
   启用：FavoritesAPI.list() / ExportsAPI.list() 决定 favState.demo / expState.demo，
   其余交互据此走演示或真实。 */
const FAV_STORE_KEY = 'mingle.favorites';  // 旧版工作台收藏的迁移源，迁移成功即清空
let favIndex = new Set();                  // 已收藏的 key，供结果页收藏按钮判断状态

function readLocal(key) {
  try { return JSON.parse(localStorage.getItem(key) || '[]'); } catch { return []; }
}
function clipKey(c) { return c.key || (c.run + ':' + c.id); }

function normalizeFav(c) {
  const fav = Object.assign({ mediaPresent: true, mediaType: 'video' }, c, {
    key: clipKey(c),
    title: c.title || (c.quote || '').slice(0, 18),
    mediaType: c.mediaType || 'video'
  });
  if (fav.mediaLost) fav.mediaPresent = false;
  return fav;
}

/* 旧版把收藏写在 localStorage，首连后端时迁一次（失败则下次再试，迁完清空）。 */
async function favMigrate() {
  const rows = readLocal(FAV_STORE_KEY);
  if (!rows.length || !window.request) return;
  try {
    for (const c of rows) {
      await request('/api/mingle/favorites', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clip: c, note: c.favoriteNote || null })
      });
    }
    localStorage.removeItem(FAV_STORE_KEY);
  } catch (e) { /* 网络失败：保留待下次迁移 */ }
}

const FavoritesAPI = {
  async list() {
    await favMigrate();
    let rows;
    try {
      rows = (await (await request('/api/mingle/favorites')).json()).map(normalizeFav);
      favState.demo = false;
    } catch (e) {
      favState.demo = true;
      rows = FAV_DEMO.favorites.map(normalizeFav);
    }
    favIndex = new Set(rows.map(function (c) { return c.key; }));
    return rows;
  },
  async save(clip, extra) {
    const key = clipKey(clip);
    const note = (extra && extra.note) || clip.favoriteNote || null;
    if (favState.demo || !window.request) {  // 演示模式：维持旧行为
      const rows = readLocal(FAV_STORE_KEY);
      const base = rows.length ? rows : FAV_DEMO.favorites.map(function (c) { return Object.assign({}, c); });
      const row = normalizeFav(Object.assign({}, clip, { favoriteAt: clip.favoriteAt || favNow(), favoriteNote: note }));
      const next = base.filter(function (c) { return clipKey(c) !== key; });
      next.unshift(row);
      try { localStorage.setItem(FAV_STORE_KEY, JSON.stringify(next.slice(0, 200))); } catch {}
      favState.removed.delete(key);
      renderFavorites();
      return;
    }
    const out = await (await request('/api/mingle/favorites', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ clip: clip, note: note })
    })).json();
    const row = normalizeFav(Object.assign({}, clip, { favoriteAt: out.favoriteAt || favNow(), favoriteNote: note }));
    favState.rows = [row].concat(favState.rows.filter(function (c) { return c.key !== key; }));
    favIndex.add(key);
    favState.removed.delete(key);
    renderFavorites();
  },
  async remove(key) {
    if (favState.demo || !window.request) {
      const rows = readLocal(FAV_STORE_KEY);
      if (rows.length && rows.some(function (f) { return clipKey(f) === key; })) {
        try { localStorage.setItem(FAV_STORE_KEY, JSON.stringify(rows.filter(function (c) { return clipKey(c) !== key; }))); } catch {}
      } else {
        favState.removed.add(key);
      }
      renderFavorites();
      return;
    }
    try { await request('/api/mingle/favorites/' + encodeURIComponent(key), { method: 'DELETE' }); }
    catch (e) { notifyError(e); return; }
    favIndex.delete(key);
    favState.removed.add(key);
    renderFavorites();
  }
};

const ExportsAPI = {
  async list() {
    try {
      const rows = await (await request('/api/mingle/exports')).json();
      expState.demo = false;
      return rows;
    } catch (e) {
      expState.demo = true;
      return FAV_DEMO.exports || [];
    }
  },
  async inProgress() { return []; },  // 批量导出（一次九个片段）启用后再提供真实任务
  async record(rec) {
    // 注意：不能用 expState.demo 挡——用户没打开过「导出记录」页时 demo 标记
    // 还是初始值，会把真实导出的记录静默吞掉。记录本身就是真实流程的一环：
    // 后端不可达时 request 抛错，由调用方（exportClipTo）提示。
    if (!window.request) return;  // 纯前端演示环境（无 api 服务）才不记
    await request('/api/mingle/exports', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rec)
    });
    if (expState.demo === false) expLoad().catch(function () {});  // 记录页加载过就顺手刷新
  },
  async openFolder(rec) {
    const path = (rec.dir || '') + '\\' + (rec.filename || '');
    if (window.nativeBridge) { nativeBridge.reveal(path); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(path).then(function () { showToast('路径已复制到剪贴板'); }, function () { showToast(path); });
    } else showToast(path);
  },
  async remove(key) {
    if (!expState.demo && window.request) {
      try { await request('/api/mingle/exports/' + encodeURIComponent(key), { method: 'DELETE' }); }
      catch (e) { notifyError(e); return; }
    }
    expState.removed.add(key);
    renderExports();
  }
};

function favNow() {
  const d = new Date(), p = function (n) { return String(n).padStart(2, '0'); };
  return (d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

/* ==================== 状态 ==================== */
const favState = { filter: 'all', sort: 'new', rows: [], forced: null, removed: new Set(), demo: true };
const expState = { filter: 'all', rows: [], jobs: [], forced: null, removed: new Set(), demo: true };

const escF = function (s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, function (ch) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
  });
};

const favIcon = {
  video: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2.5" y="6" width="13" height="12" rx="2"/><path stroke-linecap="round" stroke-linejoin="round" d="M15.5 10.5L21.5 7v10l-6-3.5z"/></svg>',
  audio: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/></svg>'
};
const playIco = '<svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';

/* ==================== 收藏片段 · 渲染 ==================== */
function favCard(c) {
  const L = FAV_UI.labels, lost = c.mediaPresent === false;
  const edit = c.savedEdit;
  const tc = c.timecode || '';
  const dur = c.duration || (c.durationSec ? fmtFavSec(c.durationSec) : '');
  return '<article class="fav-card' + (lost ? ' is-lost' : '') + '" data-fav="' + escF(c.key) + '">' +
    '<header class="fav-head">' +
      '<span class="fav-kind">' + (favIcon[c.mediaType] || favIcon.video) + '</span>' +
      '<span class="fav-title">' + escF(c.title) + '</span>' +
      (edit ? '<span class="fav-chip fav-chip-edit">' + L.savedEdit + ' ' + escF(edit.version || '') + '</span>' : '') +
      (lost ? '<span class="fav-chip fav-chip-lost">' + L.lostMedia + '</span>' : '') +
      '<span class="fav-when">' + escF(c.favoriteAt || '') + '</span>' +
    '</header>' +
    '<div class="fav-meta"><span class="fav-tc">' + escF(tc || dur) + '</span></div>' +
    '<p class="fav-quote">' + escF(c.quote) + '</p>' +
    (c.favoriteNote ? '<p class="fav-note">' + L.note + '：' + escF(c.favoriteNote) + '</p>' : '') +
    '<div class="fav-source">' + escF(c.sourceMedia || '未知素材') + (c.index ? ' · 第 ' + c.index + ' 段' : '') + '</div>' +
    '<div class="fav-actions">' +
      (lost ? '<button type="button" class="fav-btn" disabled title="原媒体丢失，文字仍可查看">' + L.play + '</button>'
            : '<button type="button" class="fav-btn fav-btn-play" onclick="favPlay(\'' + escF(c.key) + '\')">' + playIco + L.play + '</button>') +
      (lost ? '<button type="button" class="fav-btn" disabled>' + L.editor + '</button>'
            : '<button type="button" class="fav-btn" onclick="favOpenEditor(\'' + escF(c.key) + '\')">' + L.editor + '</button>') +
      (lost ? '' : '<button type="button" class="fav-btn" onclick="favExport(\'' + escF(c.key) + '\')">' + L.export + '</button>') +
      '<button type="button" class="fav-btn fav-btn-danger" onclick="favRemove(\'' + escF(c.key) + '\')">' + L.remove + '</button>' +
    '</div>' +
  '</article>';
}

function fmtFavSec(s) {
  s = Math.max(0, Math.round(Number(s) || 0));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}

function renderFavorites() {
  const page = document.getElementById('favorites-page');
  if (!page) return;
  const box = document.getElementById('fav-grid');
  const stats = document.getElementById('fav-stats');
  let rows = favState.rows;

  if (favState.forced === 'empty') { box.innerHTML = favStatePanel('empty'); stats.textContent = ''; return; }
  rows = rows.filter(function (c) { return !favState.removed.has(c.key); });
  if (favState.filter !== 'all') rows = rows.filter(function (c) { return c.mediaType === favState.filter; });
  if (favState.sort === 'duration') rows = rows.slice().sort(function (a, b) { return (b.durationSec || 0) - (a.durationSec || 0); });

  const nv = rows.filter(function (c) { return c.mediaType === 'video'; }).length;
  stats.textContent = rows.length ? rows.length + ' 条 · 视频 ' + nv + ' · 音频 ' + (rows.length - nv) : '';
  if (!rows.length) { box.innerHTML = favStatePanel(favState.forced === 'loading' ? 'loading' : (favState.rows.length ? 'filtered' : 'empty')); return; }
  box.innerHTML = rows.map(favCard).join('');
}

function favStatePanel(key) {
  if (key === 'filtered') {
    return '<div class="fav-state"><div class="fav-state-title">当前筛选下没有收藏</div><p>切换「全部」看看其他类型。</p></div>';
  }
  const s = FAV_UI.empty;
  return '<div class="fav-state' + (key === 'loading' ? ' fav-state-loading' : '') + '">' +
    '<div class="fav-state-title">' + (key === 'loading' ? '正在读取收藏…' : escF(s.title)) + '</div>' +
    '<p>' + (key === 'loading' ? '收藏的是你亲自挑中、随时想再用的那几句。' : escF(s.desc)) + '</p></div>';
}

/* ==================== 收藏片段 · 交互 ==================== */
function favFind(key) { return favState.rows.find(function (c) { return c.key === key; }); }

async function favLoad() {
  favState.forced = favState.forced === 'empty' ? null : favState.forced;
  renderFavorites();
  try { favState.rows = await FavoritesAPI.list(); } catch (e) { favState.rows = []; notifyError(e); }
  renderFavorites();
  favInjectResultButtons();
}

function favPlay(key) {
  const c = favFind(key);
  if (!c) return;
  const edit = c.savedEdit;
  const useEdit = !!edit;
  // 注意 c.id 可能是 0（第一个候选片段）：不能用 && 当存在性判断，0 会被当成缺失
  const info = {
    title: (c.sourceMedia || '收藏片段').replace(/\.[^.]+$/, '') + ' (' + (useEdit ? (edit.label || '已剪辑') : c.timecode) + ')',
    subtitle: useEdit ? '收藏片段 · 剪辑版试听' : '收藏片段 · 原声试听',
    url: window.previewURL && c.run != null && c.id != null
      ? previewURL(useEdit ? Object.assign({}, c, { exact: true, start: edit.startSec, end: edit.endSec }) : c)
      : null
  };
  if (info.url && window.dockAudioPlay) { window.dockAudioPlay(info); return; }
  if (window.dockPlayTrack) { dockPlayTrack(info); return; }
  showToast('示例播放：' + info.title);
}

function favOpenEditor(key) {
  const c = favFind(key);
  if (!c) return;
  // 进入剪辑室是整页跳转，会中断后台提取；提取中先拦下
  if (typeof extractPhase !== 'undefined' && extractPhase === 'running') { showToast('提取还在后台进行，完成后再进入剪辑室'); return; }
  if (window.roomURL && !favState.demo) { location.assign(roomURL(c)); return; }
  showFavEditorStub(c);
}

function favExport(key) {
  const c = favFind(key);
  if (!c) return;
  if (favState.demo || !window.exportClipTo) { showToast('演示：真实接入后走导出流程'); return; }
  exportClipTo(c, { name: c.title || (c.quote || '').slice(0, 16), mediaType: c.mediaType });
}

function favRemove(key) {
  FavoritesAPI.remove(key);
  showToast('已取消收藏');
}

function favFilter(tab, btn) {
  favState.filter = tab;
  document.querySelectorAll('#fav-tabs .fav-tab').forEach(function (el) { el.classList.toggle('active', el === btn); });
  renderFavorites();
}

function favToggleSort() {
  favState.sort = favState.sort === 'new' ? 'duration' : 'new';
  document.getElementById('fav-sort').textContent = favState.sort === 'new' ? FAV_UI.labels.sortNew : FAV_UI.labels.sortDuration;
  renderFavorites();
}

function favForceState(key) {
  favState.forced = key;
  if (key === 'loading') { renderFavorites(); setTimeout(function () { if (favState.forced === 'loading') { favState.forced = null; favLoad(); } }, 900); return; }
  if (key === 'lost') {
    boxWithLost();
    return;
  }
  if (key === null) favState.removed.clear();
  renderFavorites();
}
function boxWithLost() {
  const box = document.getElementById('fav-grid');
  box.innerHTML = favState.rows.filter(function (c) { return !favState.removed.has(c.key); })
    .map(function (c) { return favCard(Object.assign({}, c, { mediaPresent: false })); }).join('');
  document.getElementById('fav-stats').textContent = '';
}

/* 剪辑室/结果页的收藏入口（演示占位，真实接入见交接说明） */
function showFavEditorStub(c) {
  const page = document.getElementById('favorites-page');
  let stub = document.getElementById('fav-editor-stub');
  if (!stub) {
    stub = document.createElement('div');
    stub.id = 'fav-editor-stub';
    page.append(stub);
  }
  const rows = [['run', c.run], ['clip', c.id], ['first', c.first], ['last', c.last]]
    .filter(function (p) { return p[1] != null; })
    .map(function (p) { return '<tr><td>' + p[0] + '</td><td class="fav-tc">' + escF(p[1]) + '</td></tr>'; }).join('');
  stub.innerHTML = '<div class="fav-stub-card"><h3>剪辑室（示例）</h3>' +
    '<p class="fav-note">真实接入时此处为剪辑室页面（/room），携带下列参数；保存刀点后应提供「收藏这版」，连同当时剪辑范围记入收藏。</p>' +
    '<table class="fav-params"><tbody>' + rows + '</tbody></table>' +
    '<button type="button" class="fav-btn fav-btn-play" onclick="favStubBack()">← 返回收藏片段</button>' +
    '<button type="button" class="fav-btn" onclick="favStubBack();favDemoFavorite(\'' + escF(c.key) + '\')">收藏这版（演示）</button></div>';
  document.getElementById('fav-scroll').style.display = 'none';
  stub.hidden = false;
}
function favStubBack() {
  const stub = document.getElementById('fav-editor-stub');
  if (stub) stub.hidden = true;
  document.getElementById('fav-scroll').style.display = '';
}
function favDemoFavorite(key) {
  const c = favFind(key);
  if (!c) return;
  if (favState.removed.has(c.key)) favState.removed.delete(c.key);
  FavoritesAPI.save(Object.assign({}, c, { favoriteAt: favNow() })).then(function () { showToast('已收藏这版'); });
}

/* ==================== 导出记录 · 渲染 ==================== */
function expRow(r) {
  const L = EXP_UI.labels;
  return '<div class="exp-row' + (r.present === false ? ' is-missing' : '') + '" data-exp="' + escF(r.key) + '">' +
    '<span class="fav-kind">' + (favIcon[r.mediaType] || favIcon.video) + '</span>' +
    '<div class="exp-main">' +
      '<div class="exp-name">' + escF(r.name) +
        (r.demo ? '<span class="fav-chip exp-demo-chip">示例</span>' : '') +
        (r.present === false ? '<span class="fav-chip fav-chip-lost">' + L.missing + '</span>' : '') +
      '</div>' +
      '<div class="exp-path" title="' + escF((r.dir || '') + '\\' + (r.filename || '')) + '">' + escF(r.dir || '') + '\\' + escF(r.filename || '') + '</div>' +
    '</div>' +
    '<span class="exp-meta">' + escF(r.format) + '</span>' +
    '<span class="exp-meta fav-tc">' + escF(r.durationLabel || '') + '</span>' +
    '<span class="exp-meta">' + escF(r.exportedAt || '') + '</span>' +
    '<div class="exp-actions">' +
      (r.present === false ? '<button type="button" class="fav-btn" disabled>' + L.openFolder + '</button>'
                           : '<button type="button" class="fav-btn fav-btn-play" onclick="expOpen(\'' + escF(r.key) + '\')">' + L.openFolder + '</button>') +
      (r.source ? '<button type="button" class="fav-btn" onclick="expAgain(\'' + escF(r.key) + '\')">' + L.again + '</button>' : '') +
      '<button type="button" class="fav-btn fav-btn-danger" onclick="expRemove(\'' + escF(r.key) + '\')">' + L.del + '</button>' +
    '</div>' +
  '</div>';
}

function renderExports() {
  const box = document.getElementById('exp-list');
  const stats = document.getElementById('exp-stats');
  const prog = document.getElementById('exp-progress');
  if (!box) return;
  let rows = expState.rows.filter(function (r) { return !expState.removed.has(r.key); });
  if (expState.forced === 'missing') {
    rows = rows.map(function (r) { return Object.assign({}, r, { present: false }); });
  }
  if (expState.filter !== 'all') rows = rows.filter(function (r) { return r.mediaType === expState.filter; });
  stats.textContent = rows.length ? rows.length + ' 条' : '';
  const jobs = expState.forced === 'progress' ? [{ key: 'demo', name: '九个减少内耗的方法 · 批量 9 段', pct: 64, totalLabel: '9 段 · MP4' }]
    : (expState.forced === 'missing' || expState.forced === 'empty' ? [] : expState.jobs);
  prog.innerHTML = jobs.map(function (j) {
    return '<div class="exp-prog"><span class="exp-prog-label">' + EXP_UI.labels.inProgress + '</span>' +
      '<span class="exp-prog-name">' + escF(j.name) + '</span>' +
      '<span class="exp-prog-bar"><i style="width:' + (j.pct || 0) + '%"></i></span>' +
      '<span class="exp-meta fav-tc">' + (j.pct || 0) + '% · ' + escF(j.totalLabel || '') + '</span>' +
      '<button type="button" class="fav-btn fav-btn-danger" onclick="showToast(\'演示：真实接入后取消并删除临时文件\')">' + EXP_UI.labels.cancel + '</button></div>';
  }).join('');
  prog.hidden = !jobs.length;
  if (expState.forced === 'empty') { box.innerHTML = expStatePanel('empty'); stats.textContent = ''; return; }
  if (!rows.length) { box.innerHTML = expStatePanel(expState.rows.length ? 'filtered' : 'empty'); return; }
  box.innerHTML = rows.map(expRow).join('');
}

function expStatePanel(key) {
  if (key === 'filtered') {
    return '<div class="fav-state"><div class="fav-state-title">当前筛选下没有记录</div><p>切换「全部」看看其他类型。</p></div>';
  }
  const s = EXP_UI.empty;
  return '<div class="fav-state"><div class="fav-state-title">' + escF(s.title) + '</div><p>' + escF(s.desc) + '</p></div>';
}

/* ==================== 导出记录 · 交互 ==================== */
function expFind(key) { return expState.rows.find(function (r) { return r.key === key; }); }

async function expLoad() {
  try { expState.rows = await ExportsAPI.list(); } catch (e) { expState.rows = []; notifyError(e); }
  try { expState.jobs = await ExportsAPI.inProgress(); } catch { expState.jobs = []; }
  renderExports();
}

function expOpen(key) {
  const r = expFind(key);
  if (r) ExportsAPI.openFolder(r);
}
function expAgain(key) {
  const r = expFind(key);
  if (!r) return;
  if (expState.demo || !window.makeClip || !r.source || !r.source.run) { showToast('演示：按原参数重新导出「' + r.name + '」'); return; }
  (async function () {
    try {
      const data = await (await request('/api/studio/' + encodeURIComponent(r.source.run))).json();
      const cand = (data.candidates || []).find(function (c) { return String(c.id) === String(r.source.id); });
      if (!cand) throw Error('找不到原始片段，素材可能已删除');
      exportClipTo(makeClip(r.source.run, cand, (data.choices || []).find(function (x) { return x.clip === cand.id; })),
        { name: r.name, mediaType: r.mediaType, zip: Boolean(r.format && r.format.indexOf('ZIP') >= 0) });
    } catch (e) { notifyError(e); }
  })();
}
function expRemove(key) {
  ExportsAPI.remove(key);
  showToast('已删除记录（不影响文件）');
}
function expFilter(tab, btn) {
  expState.filter = tab;
  document.querySelectorAll('#exp-tabs .fav-tab').forEach(function (el) { el.classList.toggle('active', el === btn); });
  renderExports();
}
function expForceState(key) {
  expState.forced = key;
  if (key === null) expState.removed.clear();
  renderExports();
}

/* ==================== 结果页收藏入口注入 ==================== */
/* 在「发送至左下角试听」旁补「收藏这版」；renderResults 重绘后需再调一次
   （真实接入时把按钮直接写进 renderResults 模板即可）。 */
function favInjectResultButtons() {
  const list = document.getElementById('results-list');
  if (!list) return;
  list.querySelectorAll('.clip-card').forEach(function (card, idx) {
    const actions = card.querySelector('.clip-actions');
    if (!actions || actions.querySelector('[data-fav-inject]')) return;
    const clip = (window.draftState && draftState.results) ? draftState.results[idx] : null;
    const key = clip ? clipKey(clip) : '';
    const saved = favIndex.has(key);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'clip-btn' + (saved ? ' clip-btn-faved' : '');
    btn.setAttribute('data-fav-inject', '1');
    btn.textContent = saved ? '♥ 已收藏' : '♡ 收藏这版';
    btn.onclick = function () {
      if (!clip) { showToast('请先完成一次提取'); return; }
      if (saved) { FavoritesAPI.remove(key).then(function () { favInjectResultButtons(); showToast('已取消收藏'); }); return; }
      FavoritesAPI.save(clip, { note: '来自提取结果页' }).then(function () { favInjectResultButtons(); showToast('已收藏，可在「收藏片段」找回'); });
    };
    const playBtn = actions.querySelector('.clip-btn');
    if (playBtn) playBtn.after(btn); else actions.append(btn);
  });
}

/* ==================== 页面切换钩子 ==================== */
function openFavoritesView() {
  const title = document.getElementById('home-page-title');
  if (title) title.textContent = FAV_UI.name;
  favLoad();
  favInjectResultButtons();
}
function openExportsView() {
  const title = document.getElementById('home-page-title');
  if (title) title.textContent = EXP_UI.name;
  expLoad();
}

/* ==================== 初始化 ==================== */
function favoritesInit() {
  const navFav = document.querySelector('.nav-item[data-nav="收藏片段"]');
  if (navFav) {
    navFav.dataset.nav = FAV_UI.name;
    const span = navFav.querySelector('span');
    if (span) span.textContent = FAV_UI.name;
  }
  const navExp = document.querySelector('.nav-item[data-nav="导出队列"]');
  if (navExp) {
    navExp.dataset.nav = EXP_UI.name;
    const span = navExp.querySelector('span');
    if (span) span.textContent = EXP_UI.name;
    const svg = navExp.querySelector('svg');
    if (svg) svg.innerHTML = '<path stroke-linecap="round" stroke-linejoin="round" d="M12 8v4l3 2"/><circle cx="12" cy="12" r="8.5"/>';
  }
  const t = document.getElementById('fav-sort');
  if (t) t.textContent = FAV_UI.labels.sortNew;
  // 预热收藏索引：结果页「收藏这版」按钮需要知道哪些已收藏（顺带迁移旧 localStorage 收藏）
  if (window.request) FavoritesAPI.list().catch(function () {});
}
document.addEventListener('DOMContentLoaded', favoritesInit);
