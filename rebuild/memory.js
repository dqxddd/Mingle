/* ============================================================
 * 记忆空间 · 前端（页面组件 + 适配层）
 * 名称集中定义在 MEMORY_UI，改名只动这里和 memory-data.js 文案。
 * 演示数据在 memory-data.js（MEMORY_DEMO），组件不直接读它，
 * 一律经 MemoryAPI 适配层，后端接入后替换四个方法即可。
 * ============================================================ */

const MEMORY_UI = {
  name: '记忆空间',
  placeholder: '试试问：之前提取的九个减少内耗的方法是什么？',
  askButton: '找回',
  homeLabel: '最近的记忆',
  demoBadge: '示例',
  backToHome: '← 全部记忆',
  editorStubTitle: '剪辑室（示例）',
  editorBack: '← 返回记忆空间',
  states: {
    empty: { title: '还没有可找回的记忆', desc: '完成一次高光提取、保存剪辑版本，或提交播报主题后，它们会自动出现在这里。' },
    loading: { title: '正在检索记忆…', desc: '按语义匹配你以前提取、剪辑和生成的内容。' },
    notfound: { title: '没有找到相关记忆', desc: '换个说法再试，比如素材名、片段里的一句话，或者节目期数。' },
    mediaLost: { title: '原媒体已丢失', desc: '文件不在素材目录里了。下面这些文字仍然可以阅读和复制。' }
  },
  labels: {
    playOriginal: '播放原声', playEdit: '播放已剪辑版本', editor: '进入剪辑室',
    sameGroup: '查看同组片段', viewSource: '查看出处', playEpisode: '播放本期',
    viewScript: '查看原稿', writing: '正在写稿', tts: '语音合成中',
    savedEdit: '已剪辑', recommended: '查看原推荐范围', lostMedia: '原媒体丢失'
  }
};

/* ------------------------------------------------------------
 * 适配层 · 四类接口（后端开发者按此契约实现）
 *
 * 1) searchMemory(query: string) -> Promise<{question, hits, total}>
 *    hits: [{ groupId, clipId|null, roundIndex|null, score }]
 *    约定：按相关度降序；只返回真实命中，不足就不补；
 *    clipId 非空 = 命中具体片段；roundIndex 非空 = 命中播客某轮文稿。
 *
 * 2) getMemory(groupId: string) -> Promise<MemoryGroup>
 *    MemoryGroup 必需字段：
 *      通用: id, kind('video'|'podcast'|'topic'), title, runId, createdAt
 *      video:   sourceMedia, mediaPresent,
 *               clips[{id, index, timecode, startSec, endSec, first, last, quote,
 *                      savedEdit?{version, label, startSec, endSec, first, last}}]
 *      podcast: status('writing'|'script_ready_tts'|'audio_ready'),
 *               hotspot{title, source}, versions[{id, label, ready, createdAt, durationLabel}],
 *               rounds[{speaker, text}]
 *      topic:   script, audioVersion{id, label, ready, durationLabel}
 *
 * 3) playMedia(ref) -> Promise<{kind, title, subtitle, url|null}>
 *    ref: { groupId, clipId?, versionId? }
 *    约定：url 非空时宿主用真实媒体接入播放器；为 null 走演示占位轨道。
 *    原媒体缺失时必须 reject(Error('原媒体已丢失，文字仍可查看'))。
 *
 * 4) openEditor(params) -> void（会离开当前页面）
 *    params: { runId, clipId, first, last, startSec?, endSec?, versionId? }
 *    真实实现：saveMemoryReturnState() 后 location.assign(roomURL(...))；
 *    演示实现：页内占位剪辑室，用于验证「返回仍定位在原片段」。
 * ------------------------------------------------------------ */

const MemoryAPI = {
  async searchMemory(query) {
    return Promise.resolve(demoSearch(query));
  },
  async getMemory(groupId) {
    const g = MEMORY_DEMO.groups.find(x => x.id === groupId);
    if (!g) throw Error('记忆不存在：' + groupId);
    return g;
  },
  async playMedia(ref) {
    const g = await this.getMemory(ref.groupId);
    if (g.kind === 'video' && g.mediaPresent === false) throw Error('原媒体已丢失，文字仍可查看');
    if (g.kind === 'podcast' && g.status !== 'audio_ready') throw Error('本期音频尚未就绪');
    if (g.kind === 'video') {
      const c = g.clips.find(x => x.id === ref.clipId);
      if (!c) throw Error('片段不存在');
      const edit = ref.versionId ? c.savedEdit : null;
      if (ref.versionId && !c.savedEdit) throw Error('该片段没有已保存的剪辑版本');
      return {
        kind: 'video', groupId: g.id, clipId: c.id,
        title: `${g.sourceMedia.replace(/\.[^.]+$/, '')} (${edit ? edit.label : c.timecode})`,
        subtitle: edit ? `已剪辑版本 ${edit.version}` : '记忆空间 · 原声试听',
        url: g.real ? '/api/studio/'+encodeURIComponent(g.runId)+'/edit/preview?'+new URLSearchParams({start:(edit||c).startSec,end:(edit||c).endSec}) : null, range: edit ? [edit.startSec, edit.endSec] : [c.startSec, c.endSec]
      };
    }
    if (g.kind === 'podcast') {
      const v = g.versions.filter(x => x.ready).find(x => x.id === ref.versionId) || g.versions.find(x => x.ready);
      if (!v) throw Error('没有可播放的音频版本');
      // 真实播客（后端接入）带 url，dockPlayTrack 会真正播放；演示组 url 为空走假播放提示
      return { kind: 'podcast', groupId: g.id, versionId: v.id, title: g.title, subtitle: `本期音频 · ${v.label} ${v.durationLabel}`, url: v.url || null };
    }
    const av = g.audioVersion;
    if (!av || !av.ready) throw Error('播报音频尚未生成');
    return { kind: 'topic', groupId: g.id, title: g.title, subtitle: `播报音频 · ${av.durationLabel}`, url: null };
  },
  openEditor(params) {
    saveMemoryReturnState();
    if (window.roomURL && MEMORY_DEMO.groups.some(g=>g.real && g.runId===params.runId)) {
      const url=new URL(window.roomURL({run:params.runId,id:params.clipId,first:params.first,last:params.last}),location.origin);url.searchParams.set('from','memory');if(params.note)url.searchParams.set('recommended','1');location.assign(url);
      return;
    }
    showEditorStub(params);
  }
};

/* ==================== 演示检索（替换区结束） ==================== */

/* 真实播客记忆：来自后端 /api/mingle/memory-broadcasts（真实生成过的播客）。
   注入到 MEMORY_DEMO.groups 最前面，检索/详情/播放全都按同一套数据流走。 */
async function loadMemoryGroups() {
  const [clips, broadcasts] = await Promise.all(['/api/mingle/memory-clips','/api/mingle/memory-broadcasts'].map(async path=>(await request(path)).json()));
  MEMORY_DEMO.groups.splice(0, MEMORY_DEMO.groups.length, ...clips, ...broadcasts.map(b=>({...b, real:true, demo:false})));
}

function demoSearch(qRaw) {
  const q = (qRaw || '').trim();
  const tokens = q.replace(/[，。？！、,.?!;；:\s]+/g, ' ')
    .split(/(?:的|了|吗|呢|吧|是|在|和|与|我|你|之前|上次|以前|那个|这期|哪期|什么|怎么|怎样|如何|还有|以及|大概|好像|聊|讲)/)
    .filter(t => t.length >= 2);
  const hits = [];
  for (const g of MEMORY_DEMO.groups) {
    const units = [{ text: g.title + ' ' + (g.sourceMedia || '')+' '+(g.instruction||''), ref: null }];
    (g.clips || []).forEach(c => units.push({ text: c.quote, ref: c.id }));
    (g.rounds || []).forEach((r, i) => units.push({ text: r.speaker + '：' + r.text, ref: 'r' + i }));
    if (g.script) units.push({ text: g.script, ref: null });
    let best = 0, bestRef = null, strong = false;
    for (const u of units) {
      let s = 0, hit = false;
      for (const tk of tokens) {
        if (u.text.includes(tk)) { s += tk.length; hit = true; continue; }
        const seen = new Set();
        for (let i = 0; i + 2 <= tk.length; i++) { const gram = tk.slice(i, i + 2); if (u.text.includes(gram)) seen.add(gram); }
        if (seen.size >= 3) { s += seen.size; hit = true; }
      }
      if (hit && s > best) { best = s; bestRef = u.ref; strong = true; }
    }
    if (!strong) continue;
    if (/播客|节目|这期|哪期|怎么讲|是怎么讲/.test(q) && g.kind === 'podcast') best += 4;
    if (/九个|9个/.test(q) && g.clips && g.clips.length === 9) { best += 6; bestRef = null; }
    if (/文稿|原稿/.test(q) && (g.rounds || g.script)) best += 2;
    hits.push({
      groupId: g.id,
      clipId: !/全部|分别|[一二三四五六七八九十0-9]+个(?:方法|办法|步骤)/.test(q) && bestRef && /^[cs]\d/.test(bestRef) ? bestRef : null,
      roundIndex: bestRef && /^r\d/.test(bestRef) ? +bestRef.slice(1) : null,
      score: best
    });
  }
  hits.sort((a, b) => b.score - a.score);
  return { question: q, hits, total: hits.length };
}

/* ==================== 视图状态与返回定位 ==================== */
const MEM_RETURN_KEY = 'mingle.memory.return.v1';
const memState = { mode: 'home', query: '', hits: null, expanded: new Set(), activeClip: null, forcedState: null };

function saveMemoryReturnState() {
  if (memState.mode !== 'results') { try { sessionStorage.removeItem(MEM_RETURN_KEY); return; } catch { return; } }
  try {
    sessionStorage.setItem(MEM_RETURN_KEY, JSON.stringify({
      mode: memState.mode, query: memState.query, hits: memState.hits,
      expanded: [...memState.expanded], activeClip: memState.activeClip,
      scroll: (document.getElementById('mem-scroll') || {}).scrollTop || 0
    }));
  } catch {}
}

function restoreMemoryReturnState() {
  try {
    const raw = sessionStorage.getItem(MEM_RETURN_KEY);
    if (!raw) return false;
    const s = JSON.parse(raw);
    if (s.mode !== 'results' || !s.hits) return false;
    Object.assign(memState, { mode: 'results', query: s.query, hits: s.hits, expanded: new Set(s.expanded), activeClip: s.activeClip, forcedState: null });
    sessionStorage.removeItem(MEM_RETURN_KEY);
    renderMemory();
    const scroll = document.getElementById('mem-scroll');
    if (memState.activeClip && scroll) {
      const row = scroll.querySelector(`[data-clip="${memState.activeClip}"]`);
      if (row) { row.scrollIntoView({ block: 'center' }); row.classList.add('mem-flash'); setTimeout(() => row.classList.remove('mem-flash'), 1400); return true; }
    }
    scroll.scrollTop = s.scroll || 0;
    return true;
  } catch { return false; }
}

/* ==================== 渲染 ==================== */
const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
const memIcon = {
  video: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2.5" y="6" width="13" height="12" rx="2"/><path stroke-linecap="round" stroke-linejoin="round" d="M15.5 10.5L21.5 7v10l-6-3.5z"/></svg>',
  podcast: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="9" y="3" width="6" height="11" rx="3"/><path stroke-linecap="round" d="M5.5 11a6.5 6.5 0 0013 0M12 17.5V21"/></svg>',
  topic: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M4 19V5a2 2 0 012-2h9l5 5v11a2 2 0 01-2 2H6a2 2 0 01-2-2zM14 3v6h6"/></svg>'
};

function groupMetaLine(g) {
  const kindName = { video: '提取任务', podcast: '播客节目', topic: '播报主题' }[g.kind];
  const count = g.kind === 'video' ? `${g.clips.length} 段` : g.kind === 'podcast' ? `${g.rounds.length} 轮文稿` : '主题文稿';
  return `${kindName} · ${count}${g.createdAt ? ' · '+esc(g.createdAt) : ''}`;
}

function sourceLineVideo(g, c) {
  return `${esc(g.sourceMedia)} · 第 ${c.index} 段 · <span class="mem-tc">${esc(c.timecode)}</span>`;
}

function clipRow(g, c, opts) {
  const lost = g.mediaPresent === false;
  const active = opts.activeClip === c.id;
  const edit = c.savedEdit;
  return `
  <div class="mem-clip${active ? ' active' : ''}${lost ? ' is-lost' : ''}" data-clip="${c.id}">
    <div class="mem-clip-top">
      <span class="mem-clip-idx">第 ${c.index} 段</span>
      <span class="mem-tc">${esc(c.timecode)}</span>
      ${edit ? `<span class="mem-chip mem-chip-edit" title="存在已保存的剪辑版本">${MEMORY_UI.labels.savedEdit} ${esc(edit.version)}</span>` : ''}
      ${lost ? `<span class="mem-chip mem-chip-lost">${MEMORY_UI.labels.lostMedia}</span>` : ''}
    </div>
    <p class="mem-clip-quote">${esc(c.quote)}</p>
    <div class="mem-clip-source">${opts.inResults ? `<button type="button" class="mem-link" onclick="memViewSource('${g.id}','${c.id}')">${sourceLineVideo(g, c)}</button>` : sourceLineVideo(g, c)}</div>
    <div class="mem-clip-actions">
      ${lost ? `<button type="button" class="mem-btn" disabled title="原媒体丢失，文字仍可查看">${MEMORY_UI.labels.playOriginal}</button>`
      : `<button type="button" class="mem-btn mem-btn-play" onclick="memPlayClip('${g.id}','${c.id}',false)">
           <svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>${MEMORY_UI.labels.playOriginal}</button>`}
      ${edit && !lost ? `<button type="button" class="mem-btn mem-btn-play" onclick="memPlayClip('${g.id}','${c.id}',true)">${MEMORY_UI.labels.playEdit}</button>` : ''}
      ${lost ? `<button type="button" class="mem-btn" disabled>${MEMORY_UI.labels.editor}</button>`
      : `<button type="button" class="mem-btn" onclick="memOpenEditor('${g.id}','${c.id}')">${MEMORY_UI.labels.editor}</button>`}
      ${edit && !lost ? `<button type="button" class="mem-btn mem-ghost" onclick="memOpenEditorRange('${g.id}','${c.id}')">${MEMORY_UI.labels.recommended}</button>` : ''}
    </div>
  </div>`;
}

function episodeBody(g, hitRound) {
  const statusChip = g.status === 'writing' ? `<span class="mem-chip mem-chip-warn">${MEMORY_UI.labels.writing}</span>`
    : g.status === 'script_ready_tts' ? `<span class="mem-chip mem-chip-warn">${MEMORY_UI.labels.tts}</span>` : '';
  const readyVer = g.versions.filter(v => v.ready);
  return `
    <div class="mem-ep-meta">
      ${g.hotspot ? `<span class="mem-link" title="本期选题来源">${esc(g.hotspot.title)} · ${esc(g.hotspot.source)}</span>` : ''}${statusChip}
    </div>
    <div class="mem-clip-actions">
      ${g.status === 'audio_ready' ? readyVer.map(v => `<button type="button" class="mem-btn mem-btn-play" onclick="memPlayEpisode('${g.id}','${v.id}')">${MEMORY_UI.labels.playEpisode} · ${esc(v.label)} ${esc(v.durationLabel)}</button>`).join('')
      : `<button type="button" class="mem-btn" disabled>${MEMORY_UI.labels.playEpisode}</button>`}
      ${g.status === 'writing' ? `<button type="button" class="mem-btn" disabled>${MEMORY_UI.labels.viewScript}</button>`
      : `<button type="button" class="mem-btn" onclick="memExpand('${g.id}')">${MEMORY_UI.labels.viewScript}</button>`}
    </div>
    ${g.versions.length > 1 ? `<p class="mem-note">重新生成的版本以最新可播版本为准，历史版本可单独播放。</p>` : ''}
    <div class="mem-rounds">
      ${g.rounds.map((r, i) => `<p class="mem-round${hitRound === i ? ' active' : ''}" data-round="${i}"><span class="mem-speaker">${esc(r.speaker)}</span>${esc(r.text)}</p>`).join('')}
    </div>`;
}

function topicBody(g) {
  return `
    <p class="mem-script">${esc(g.script)}</p>
    <div class="mem-clip-actions">
      ${g.audioVersion && g.audioVersion.ready ? `<button type="button" class="mem-btn mem-btn-play" onclick="memPlayEpisode('${g.id}')">${MEMORY_UI.labels.playEpisode} · ${esc(g.audioVersion.durationLabel)}</button>` : `<button type="button" class="mem-btn" disabled>${MEMORY_UI.labels.writing}</button>`}
    </div>`;
}

function groupCard(g, opts) {
  const expanded = opts.expanded || !!opts.clipId || !!opts.roundIndex;
  const body = g.kind === 'video'
    ? (opts.clipId ? g.clips.filter(c => c.id === opts.clipId).map(c => clipRow(g, c, opts)).join('')
        : g.clips.map(c => clipRow(g, c, opts)).join(''))
    : g.kind === 'podcast' ? episodeBody(g, opts.roundIndex) : topicBody(g);
  return `
  <article class="mem-group${expanded ? ' is-open' : ''}" data-group="${g.id}">
    <header class="mem-group-head" role="button" tabindex="0" onclick="memExpand('${g.id}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();memExpand('${g.id}')}">
      <span class="mem-group-kind">${memIcon[g.kind] || ''}</span>
      <span class="mem-group-title">${esc(g.title)}${opts.onlyOne && g.kind === 'video' ? `<span class="mem-note-inline">（命中 1 / ${g.clips.length} 段）</span>` : ''}</span>
      <span class="mem-group-meta">${groupMetaLine(g)}</span>
      <span class="mem-group-caret">${expanded ? '▾' : '▸'}</span>
    </header>
    ${expanded ? `<div class="mem-group-body">${body}
      ${opts.clipId && g.kind === 'video' ? `<button type="button" class="mem-btn" onclick="memShowSameGroup('${g.id}')">${MEMORY_UI.labels.sameGroup}</button>` : ''}
    </div>` : ''}
  </article>`;
}

function statePanel(key, extra) {
  const s = MEMORY_UI.states[key];
  return `<div class="mem-state"><div class="mem-state-title">${esc(s.title)}</div><p>${esc(s.desc)}</p>${extra || ''}</div>`;
}

function renderMemory() {
  const home = document.getElementById('mem-home');
  const results = document.getElementById('mem-results');
  const stub = document.getElementById('mem-editor-stub');
  if (!home) return;
  stub.hidden = true;
  if (memState.forcedState === 'empty') {
    home.hidden = false; results.hidden = true;
    document.getElementById('mem-list').innerHTML = statePanel('empty');
    document.getElementById('mem-count').textContent = '';
    return;
  }
  if (memState.forcedState === 'mediaLost') {
    home.hidden = false; results.hidden = true;
    const g = MEMORY_DEMO.groups.find(x => x.mediaPresent === false);
    document.getElementById('mem-list').innerHTML = statePanel('mediaLost') + (g ? groupCard(g, { expanded: true, inResults: false, activeClip: memState.activeClip }) : '');
    document.getElementById('mem-count').textContent = '';
    return;
  }
  if (memState.mode === 'results') {
    home.hidden = true; results.hidden = false;
    const box = document.getElementById('mem-result-list');
    if (memState.forcedState === 'loading') { box.innerHTML = statePanel('loading'); document.getElementById('mem-qmeta').textContent = `关于「${esc(memState.query)}」`; return; }
    const hits = memState.hits ? memState.hits.hits : [];
    document.getElementById('mem-qmeta').textContent = `关于「${esc(memState.query)}」 · 找到 ${hits.length} 条`;
    if (!hits.length) { box.innerHTML = statePanel('notfound'); return; }
    box.innerHTML = hits.filter(h=>MEMORY_DEMO.groups.some(g=>g.id===h.groupId)).map(h => {
      const g = MEMORY_DEMO.groups.find(x => x.id === h.groupId);
      return groupCard(g, { expanded: true, clipId: h.clipId, roundIndex: h.roundIndex, onlyOne: !!h.clipId, inResults: true, activeClip: memState.activeClip });
    }).join('');
    return;
  }
  home.hidden = false; results.hidden = true;
  const groups = MEMORY_DEMO.groups;
  document.getElementById('mem-count').textContent = `${groups.length} 组 · ${groups.reduce((n, g) => n + (g.clips ? g.clips.length : 1), 0)} 条`;
  document.getElementById('mem-list').innerHTML = groups.map(g => groupCard(g, {
    expanded: memState.expanded.has(g.id), inResults: false, activeClip: memState.activeClip
  })).join('');
}

/* ==================== 交互 ==================== */
function memExpand(groupId) {
  if (memState.mode === 'home') { memState.expanded.has(groupId) ? memState.expanded.delete(groupId) : memState.expanded.add(groupId); }
  else { memState.expanded.add(groupId); const h = (memState.hits || { hits: [] }).hits.find(x => x.groupId === groupId); if (h) { h.clipId = null; h.roundIndex = null; } }
  renderMemory();
}
function memShowSameGroup(groupId) { memExpand(groupId); }
function memViewSource(groupId, clipId) {
  memState.activeClip = clipId;
  const h = (memState.hits || { hits: [] }).hits.find(x => x.groupId === groupId);
  if (h) h.clipId = null;
  memState.expanded.add(groupId);
  renderMemory();
  const row = document.querySelector(`#mem-result-list [data-clip="${clipId}"]`);
  if (row) { row.scrollIntoView({ block: 'center' }); row.classList.add('mem-flash'); setTimeout(() => row.classList.remove('mem-flash'), 1400); }
}
async function memPlayClip(groupId, clipId, useEdit) {
  try {
    const info = await MemoryAPI.playMedia({ groupId, clipId, versionId: useEdit ? 'saved' : null });
    dockPlayTrack(info);
  } catch (e) { showToast(e.message || String(e)); }
}
async function memPlayEpisode(groupId, versionId) {
  try {
    const info = await MemoryAPI.playMedia({ groupId, versionId });
    dockPlayTrack(info);
  } catch (e) { showToast(e.message || String(e)); }
}
function dockPlayTrack(info) {
  // 注意：本文件比 client.js（mingle.js）晚加载，这里的函数声明会覆盖
  // mingle.js 里的同名真实现。带真实音源的调用（收藏页试听等）必须走
  // 播放器，否则点了也没有声音；演示数据维持原来的假播放提示。
  if (info && info.url && typeof playDock === 'function') {
    tracks.unshift({ title: info.title, artist: info.subtitle || '',
      duration: (typeof tcToSec === 'function' ? tcToSec(info.durationLabel || info.duration || '') : 0) || 0,
      current: 0, url: info.url });
    trackIndex = 0; playDock();
    return;
  }
  if (typeof tracks === 'undefined' || typeof renderPlayer !== 'function') { showToast(`示例播放：${info.title}`); return; }
  tracks.unshift({ title: info.title, artist: info.subtitle, duration: 24, current: 0 });
  trackIndex = 0; isPlaying = true; renderPlayer();
  showToast(`已发送至左下角播放器：${info.subtitle}`);
}
function memOpenEditor(groupId, clipId) {
  const g = MEMORY_DEMO.groups.find(x => x.id === groupId);
  const c = g.clips.find(x => x.id === clipId);
  memState.activeClip = clipId;
  MemoryAPI.openEditor({ runId: g.runId, clipId: c.clipId??c.id, first: c.savedEdit?.first??c.first, last: c.savedEdit?.last??c.last, startSec: c.savedEdit?.startSec??c.startSec, endSec: c.savedEdit?.endSec??c.endSec });
}
function memOpenEditorRange(groupId, clipId) {
  const g = MEMORY_DEMO.groups.find(x => x.id === groupId);
  const c = g.clips.find(x => x.id === clipId);
  memState.activeClip = clipId;
  MemoryAPI.openEditor({ runId: g.runId, clipId: c.clipId??c.id, first: c.first, last: c.last, startSec: c.startSec, endSec: c.endSec, note: '原推荐范围' });
}

async function memAsk() {
  const input = document.getElementById('mem-query');
  const q = (input.value || '').trim();
  if (!q) { input.focus(); return; }
  memState.query = q; memState.mode = 'results'; memState.forcedState = 'loading'; memState.activeClip = null;
  renderMemory();
  try {
    const result = await MemoryAPI.searchMemory(q);
    await new Promise(ok => setTimeout(ok, 420));
    memState.hits = result; memState.forcedState = null;
    const firstClip = result.hits.find(h => h.clipId);
    memState.activeClip = firstClip ? firstClip.clipId : null;
    renderMemory();
    document.getElementById('mem-scroll').scrollTop = 0;
  } catch (e) { memState.forcedState = null; showToast(e.message || String(e)); renderMemory(); }
}
function memBackHome() {
  memState.mode = 'home'; memState.query = ''; memState.hits = null; memState.forcedState = null; memState.activeClip = null;
  try { sessionStorage.removeItem(MEM_RETURN_KEY); } catch {}
  renderMemory();
}
function memForceState(key) {
  if (key === 'notfound') { memState.mode = 'results'; memState.query = '上次聊天气的那期节目'; memState.hits = { question: memState.query, hits: [], total: 0 }; memState.forcedState = null; renderMemory(); return; }
  memState.forcedState = key; memState.mode = 'home';
  renderMemory();
}

/* ==================== 剪辑室占位（演示返回定位；真实接入走 openEditor 导航） ==================== */
function showEditorStub(params) {
  const stub = document.getElementById('mem-editor-stub');
  const rows = Object.entries(params).filter(([, v]) => v !== undefined && v !== null)
    .map(([k, v]) => `<tr><td>${esc(k)}</td><td class="mem-tc">${esc(String(v))}</td></tr>`).join('');
  stub.innerHTML = `
    <div class="mem-stub-card">
      <h3>${MEMORY_UI.editorStubTitle}</h3>
      <p class="mem-note">真实接入时此处为剪辑室页面（/room），并携带下列参数；返回后记忆空间恢复原问题、展开项与定位。</p>
      <table class="mem-params"><tbody>${rows}</tbody></table>
      <button type="button" class="mem-btn mem-btn-play" onclick="memStubBack()">${MEMORY_UI.editorBack}</button>
    </div>`;
  document.getElementById('mem-home').hidden = true;
  document.getElementById('mem-results').hidden = true;
  stub.hidden = false;
}
function memStubBack() {
  document.getElementById('mem-editor-stub').hidden = true;
  if (!restoreMemoryReturnState()) renderMemory();
}

/* ==================== 入口与导航接线 ==================== */
async function openMemoryView() {
  const title = document.getElementById('home-page-title');
  if (title) title.textContent = MEMORY_UI.name;
  try{await loadMemoryGroups()}catch(e){document.getElementById('mem-list').textContent='读取记忆失败，请重新进入。';return}
  if (restoreMemoryReturnState()) return;
  renderMemory();
}
function memoryInit() {
  document.querySelectorAll('.nav-item[data-memory="1"]').forEach(btn => {
    btn.dataset.nav = MEMORY_UI.name;
    const span = btn.querySelector('span');
    if (span) span.textContent = MEMORY_UI.name;
  });
  const input = document.getElementById('mem-query');
  if (input) {
    input.placeholder = MEMORY_UI.placeholder;
    input.addEventListener('keydown', e => { if (e.key === 'Enter') memAsk(); });
    document.getElementById('mem-ask-btn').textContent = MEMORY_UI.askButton;
    document.getElementById('mem-ask-label').textContent = MEMORY_UI.name;
    document.getElementById('mem-home-label').textContent = MEMORY_UI.homeLabel;
    document.getElementById('mem-back-home').textContent = MEMORY_UI.backToHome;
  }
}
document.addEventListener('DOMContentLoaded',()=>{memoryInit();if(new URLSearchParams(location.search).get('view')==='memory')document.querySelector('.nav-item[data-memory]').click()});
