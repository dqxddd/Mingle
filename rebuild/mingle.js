const byId = id => document.getElementById(id);
const stages = ['source', 'transcript', 'selection', 'save'];
let activeRun = null, selectedClip = null, importing = false;
// 首次打开用 URL 片段传递本次会话令牌，不发送到 HTTP 日志。
const SESSION_TOKEN = (() => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  if (token) {
    history.replaceState(null, '', location.pathname + location.search);
    sessionStorage.setItem('mingle.token', token);
  }
  return token || sessionStorage.getItem('mingle.token') || '';
})();
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
async function request(path, options) {
  const opts=options?{...options}:{};
  opts.headers={...(opts.headers||{})};
  if(SESSION_TOKEN)opts.headers['X-Mingle-Token']=SESSION_TOKEN;
  const response = await fetch(path, opts);
  if (!response.ok) { if(response.status===403) throw Error('会话已过期——请关闭 Mingle 重新打开，再继续操作'); const data = await response.json().catch(()=>({})); throw Error(typeof data.detail==='string'?data.detail:`请求失败 (${response.status})`); }
  return response;
}
function notifyError(error) { showToast(error.message || String(error)); }
function dialog(title) {
  const box=document.createElement('dialog'); box.className='mingle-dialog';
  const header=document.createElement('header'), name=document.createElement('strong'), close=document.createElement('button');
  name.textContent=title; close.textContent='关闭';close.onclick=()=>box.close();header.append(name,close);box.append(header);document.body.append(box);
  box.onclose=()=>{box.querySelectorAll('video,audio').forEach(m=>m.pause());box.remove()};box.showModal();return box;
}
function setModeLabel(enabled) {
  byId('model-mode').textContent = enabled ? '百炼已启用 · 设置' : '本地模式 · 设置';
}
async function refreshMode() {
  const meta = await (await request('/api/meta')).json();
  setModeLabel(meta.cloud_enabled);
  return meta.cloud_enabled;
}
window.addEventListener('DOMContentLoaded', () => refreshMode().catch(notifyError));
async function openSettings() {
  let enabled;
  try { enabled = await refreshMode(); } catch (e) { notifyError(e); return; }
  const box = dialog('模型设置');
  box.classList.add('model-settings');
  const content = document.createElement('section');
  content.innerHTML = `
    <p class="mode-state">${enabled ? '本次运行已启用百炼' : '当前使用本地模式'}</p>
    <p>本地转写、关键词选段和导出无需密钥。启用百炼后，语义选段会发送转写文本与剪辑要求，播客会发送素材摘要与文稿，可能产生费用。</p>
    <label>个人百炼 API Key<input type="password" autocomplete="off" spellcheck="false" maxlength="512" placeholder="${enabled ? '输入新密钥以替换' : '仅本次运行有效'}"></label>
    <p>密钥不写入配置文件。关闭程序后需重新输入。切回本地模式不会中止已发出的请求。</p>
    <p role="alert"></p>
    <footer><button type="button" class="local">切回本地并清除</button><button type="button" class="cloud">${enabled ? '替换密钥' : '启用百炼'}</button></footer>`;
  box.append(content);
  const input = content.querySelector('input');
  const local = content.querySelector('.local'), cloud = content.querySelector('.cloud');
  local.hidden = !enabled;
  cloud.disabled = true;
  input.oninput = () => { cloud.disabled = !input.value.trim(); };
  box.addEventListener('close', () => { input.value = ''; });
  async function save(useCloud) {
    local.disabled = cloud.disabled = true;
    const options = useCloud ? {method:'PUT', headers:{'Content-Type':'text/plain'}, body: input.value.trim()} : {method:'DELETE'};
    input.value = '';
    try {
      const result = await (await request('/api/settings/cloud',options)).json();
      setModeLabel(result.cloud_enabled);
      box.close();
      showToast(useCloud ? '百炼已启用，首次调用时验证密钥' : '已清除密钥，切回本地模式');
    } catch (e) { content.querySelector('[role=alert]').textContent = e.message; }
    finally { local.disabled = false; }
  }
  local.onclick = () => save(false);
  cloud.onclick = () => save(true);
  input.focus();
}
function previewURL(c){if(c.exact)return `/api/studio/${c.run}/edit/preview?start=${c.start}&end=${c.end}`;return `/api/studio/${c.run}/preview/range?first=${c.first}&last=${c.last}`}
function roomURL(c){const q=new URLSearchParams({advanced:'true',work:c.run,clip:c.id,first:c.first,last:c.last,client:'mingle',embed:'1'});return '/room?'+q}
function mediaURL(c){return `/api/studio/${c.run}/${c.id}/bundle?media_only=true&original=${!c.adopted}`}
function makeClip(run,c,choice){if(!choice?.accepted)choice=null;const exact=choice?.start!=null;const start=exact?choice.start:c.start,end=exact?choice.end:c.end;return {...c,run,exact,start,end,first:choice?.first??c.first,last:choice?.last??c.last,adopted:Boolean(choice?.accepted),timecode:fmtSec(start)+' — '+fmtSec(end),duration:fmtSec(end-start)}}
let searchableRuns=[];
async function refreshLibrary(){
  const [media,index]=await Promise.all(['/api/media','/api/mingle/index'].map(async p=>(await request(p)).json()));
  searchableRuns=index;
  const clipsByFile=new Map(),runOrder=new Map(),nameCount=new Map();recentTasks.splice(0);let order=0;
  for(const row of index)nameCount.set(row.name,(nameCount.get(row.name)||0)+1);
  const pushedNames=new Set();
  for(const row of index){if(pushedNames.has(row.name))continue;pushedNames.add(row.name);const times=nameCount.get(row.name);recentTasks.push({...row,title:row.name,sub:row.instruction||'',duration:row.clips.length+' 段'+(times>1?' / 共 '+times+' 次提取':''),num:String(recentTasks.length+1).padStart(2,'0')});const clips=clipsByFile.get(row.name)||[];clips.push(...row.clips.map(c=>makeClip(row.id,c,c.choice)));clipsByFile.set(row.name,clips);if(!runOrder.has(row.name))runOrder.set(row.name,order);order++}
  LIBRARY_SAMPLES.splice(0,LIBRARY_SAMPLES.length,...media.map(m=>({name:m.filename,source:'local',mediaType:/\.(mp3|m4a|wav|aac)$/i.test(m.filename)?'audio':'video',duration:m.duration_label,addedAt:'本地',mtime:m.mtime||0,clips:clipsByFile.get(m.filename)||[],runOrder:runOrder.has(m.filename)?runOrder.get(m.filename):Number.MAX_SAFE_INTEGER})));
  // 选择动线：有提取记录的素材排最前（最近提取优先），没用过的按导入时间排后
  LIBRARY_SAMPLES.sort((a,b)=>(b.clips.length>0)-(a.clips.length>0)||a.runOrder-b.runOrder||b.mtime-a.mtime||a.name.localeCompare(b.name,'zh'));
  renderLibraryModal();renderLibraryPage();renderRecentTasks();if(homeSearchTerm)renderHomeSearch();
}
let historyExpanded=false;
function showHistory(){
  historyExpanded=!historyExpanded;
  const toggle=byId('recent-toggle'),list=byId('recent-list');
  toggle.textContent=historyExpanded?'收起':'全部记录';
  toggle.setAttribute('aria-expanded',String(historyExpanded));
  list.classList.toggle('expanded',historyExpanded);
  list.tabIndex=historyExpanded?0:-1;
  renderRecentTasks();list.scrollTop=0;
}
async function openRun(id,clipId){const data=await (await request('/api/studio/'+encodeURIComponent(id))).json();showRun(data,clipId);if(!isExtractorExpanded)expandExtractor()}
function showRun(data,clipId){activeRun=data;draftState.sourceTab='local';draftState.media={name:data.filename,mediaType:data.is_video?'video':'audio',duration:fmtSec(data.duration),source:'local'};draftState.prompt=data.request.instruction||data.request.topic||'';
  draftState.results=data.candidates.map(c=>({...makeClip(data.id,c,(data.choices||[]).find(x=>x.clip===c.id)),mediaType:draftState.media.mediaType}));selectedClip=draftState.results.find(c=>String(c.id)===String(clipId))||draftState.results[0];extractPhase='done';syncWorkspaceUI();scheduleDraftSave();updateRunAddress();}
function updateRunAddress(){if(!activeRun)return;const q=new URLSearchParams({run:activeRun.id});if(selectedClip)q.set('clip',selectedClip.id);history.replaceState(null,'','/mingle?'+q)}
function showPlayer(url,type,title){const box=dialog(title),media=document.createElement(type==='audio'?'audio':'video');media.controls=true;media.src=url;box.append(media);media.play().catch(()=>{});}
function openPlayerByIndex(i){const m=LIBRARY_SAMPLES[i];showPlayer('/media/'+encodeURIComponent(m.name),m.mediaType,m.name)}
function openPlayerClip(i,j){const m=LIBRARY_SAMPLES[i];showPlayer(previewURL(m.clips[j]),m.mediaType,m.name)}
function sendSingleClipToEditor(i,j){location.assign(roomURL(LIBRARY_SAMPLES[i].clips[j]))}
function sendToEditorFromLibrary(i){const item=LIBRARY_SAMPLES[i];if(item.clips.length)sendSingleClipToEditor(i,0);else showToast('请先从此素材提取片段')}
function stored(key){try{return JSON.parse(localStorage.getItem('mingle.'+key)||'[]')}catch{return []}}
function record(key,c){const rows=stored(key).filter(r=>r.run!==c.run||r.id!==c.id);rows.unshift(c);localStorage.setItem('mingle.'+key,JSON.stringify(rows.slice(0,200)))}
function favorite(i,j){const item=LIBRARY_SAMPLES[i],c=item&&item.clips[j];if(!c)return;const payload={...c,sourceMedia:item.name,mediaType:item.mediaType,index:j+1};
  if(window.FavoritesAPI){FavoritesAPI.save(payload).then(()=>showToast('已收藏，可在「收藏片段」找回')).catch(notifyError)}
  else{record('favorites',payload);showToast('已收藏')}}
function showRecords(key,title){const box=dialog(title);const rows=stored(key);if(!rows.length)box.append('暂无记录');for(const c of rows){const row=document.createElement('p'),a=document.createElement('a');a.textContent=c.title||c.quote;a.href=roomURL(c);row.append(a);box.append(row)}}
async function acceptLocalFile(file){if(importing||extractPhase==='running')return;importing=true;const box=byId('media-dropzone');box.setAttribute('aria-busy','true');showToast('正在导入 '+file.name);byId('start-extract-btn').disabled=true;
  try{const form=new FormData();form.append('file',file);const m=await(await request('/api/upload',{method:'POST',body:form})).json();await refreshLibrary();pickFromLibrary(LIBRARY_SAMPLES.findIndex(item=>item.name===m.filename));showToast('素材已导入')}catch(e){notifyError(e)}finally{importing=false;box.removeAttribute('aria-busy');updateActionBarUI()}}
function parseVideoLink(){const raw=byId('video-link-input').value.trim(),match=raw.match(/https?:\/\/[^\s，。]+/i);let host='';try{host=new URL(match[0]).hostname}catch{}if(!/(^|\.)(bilibili\.com|b23\.tv|douyin\.com|iesdouyin\.com)$/i.test(host)){showLinkError('请粘贴 B 站或抖音链接或分享文案');return}clearLinkError();resetExtractionToIdle();draftState.media={name:match[0],source:'link',mediaType:'video',duration:'提取时读取',platform:host};draftState.linkInput=raw;syncWorkspaceUI();scheduleDraftSave()}
async function startExtraction(){if(importing||extractPhase==='running')return;const m=draftState.media,instruction=draftState.prompt.trim();if(!m||m.source!==draftState.sourceTab||!instruction)return;
  activeRun=null;selectedClip=null;draftState.results=[];extractPhase='running';activeStepIdx=0;renderResults();updateActionBarUI();extractStageLabel='';extractPillSync();const form=byId('ext-body');const inputs=Array.from(form.querySelectorAll('input,textarea,button')).filter(b=>!b.disabled);inputs.forEach(b=>b.disabled=true);
  try{const resp=await request('/api/studio/brief/progress',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source:m.source==='link'?draftState.linkInput:m.name,instruction})});const reader=resp.body.pipeThrough(new TextDecoderStream()).getReader();let pending='';
    while(true){const {done,value}=await reader.read();if(done)break;pending+=value;const lines=pending.split('\n');pending=lines.pop();for(const line of lines){const e=JSON.parse(line);if(e.error)throw Error(e.error);if(e.stage){if(e.stage==='transcript' && byId('sim-fail-checkbox').checked)throw Error('模拟异常：请重试');activeStepIdx=stages.indexOf(e.stage);renderPipelineSteps();byId('pipeline-row').title=e.label;extractStageLabel=e.label||EXTRACT_STAGE_LABEL[e.stage]||'';extractPillSync()}if(e.result){showRun(e.result);byId('results-section').scrollIntoView({block:'start'});refreshLibrary().catch(notifyError);if(!isExtractorExpanded)extractPending=true;extractPillSync();return}}}throw Error('提取连接中断，请重试');
  }catch(e){extractPhase='failed';showImportRecovery(e.message,m);updateActionBarUI();if(!isExtractorExpanded)extractPending=true;extractPillSync()}finally{inputs.forEach(b=>b.disabled=false);updateActionBarUI()}}
function retryExtraction(){byId('sim-fail-checkbox').checked=false;startExtraction()}
async function fetchHotspotsByPlatform(id){return id==='all'?Object.values(MOCK_HOTSPOT_DB).flat().sort((a,b)=>a.rank-b.rank):MOCK_HOTSPOT_DB[id]||[]}
async function refreshHotspots(force=true){try{const data=await(await request('/api/hotspots'+(force?'?refresh=true':''))).json();Object.keys(MOCK_HOTSPOT_DB).forEach(k=>delete MOCK_HOTSPOT_DB[k]);for(const p of data.platforms){const platformId=p.id==='bilibili-hot-search'?'bilibili':p.id;MOCK_HOTSPOT_DB[platformId]=p.items.map((i,n)=>({id:platformId+'-'+n,title:i.title,platformId,rank:i.rank,tagLabel:'热榜',time:p.name,summary:i.summary||`该话题位列${p.name}第 ${i.rank} 名。`,url:i.url}))}lastHotUpdatedText=new Date(data.updated*1000).toLocaleTimeString();for(const id of ['hot-home-updated','hot-exp-updated'])byId(id).textContent=(data.source==='stale'?'缓存于 ':'更新于 ')+lastHotUpdatedText;await selectHotPlatform(currentSiteId);if(homeSearchTerm)renderHomeSearch()}catch(e){setFocusStories([]);byId('hot-list').textContent='热榜暂不可用，可点击刷新';byId('hot-home-updated').textContent='获取失败';var hp=document.getElementById('hot-live-pill');if(hp)hp.hidden=true}}
window.addEventListener('DOMContentLoaded',async()=>{setFocusStories([]);initEqBars();isPlaying=false;restoreDockQueue();renderPlayer();extractPillInit();const loadParams=new URLSearchParams(location.search);if(loadParams.has('run'))expandExtractorInstant();LIBRARY_SAMPLES.length=0;recentTasks.length=0;for(const k of Object.keys(MOCK_HOTSPOT_DB))delete MOCK_HOTSPOT_DB[k];loadDraftFromStorage();draftState.results=[];initHeroTimelineTicks();renderScenarios();syncWorkspaceUI();refreshHotspots(false);try{await refreshLibrary();const params=new URLSearchParams(location.search);if(params.has('run')){restoreReturnScroll();await openRun(params.get('run'),params.get('clip'))}}catch(e){notifyError(e)}});
function openRecentTask(i){openRun(recentTasks[i].id).catch(notifyError)}
// 统一导出入口：弹系统另存对话框（宿主通道）→ 后端渲染写盘 → 写盘成功才记导出记录。
// 浏览器/开发环境没有宿主通道，退回 <a download> 由浏览器下载。
async function exportClipTo(c,opts){
  opts=opts||{};
  if(!c||!c.run||!window.request)return;
  const audio=(opts.mediaType||c.mediaType)==='audio';
  const base=String(opts.name||c.title||(c.quote||'').slice(0,16)||'片段').replace(/[\\/:*?"<>|]/g,'_');
  const ext=opts.zip?'.zip':(audio?'.m4a':'.mp4');
  if(!window.nativeBridge){const a=document.createElement('a');a.href=opts.zip?mediaURL(c).replace('media_only=true','media_only=false'):mediaURL(c);a.download=base+ext;a.click();return}
  const path=await nativeBridge.saveAs('导出'+(opts.zip?'ZIP（带字幕）':audio?'音频片段':'视频片段'),
    (opts.zip?'ZIP 压缩包 (*.zip)|*.zip|':audio?'M4A 音频 (*.m4a)|*.m4a|MP4 视频 (*.mp4)|*.mp4|':'MP4 视频 (*.mp4)|*.mp4|M4A 音频 (*.m4a)|*.m4a|')+'所有文件 (*.*)|*.*',
    base+ext);
  if(!path){showToast('已取消导出');return}
  showToast('正在渲染导出…');
  try{
    const res=await(await request('/api/studio/'+encodeURIComponent(c.run)+'/'+encodeURIComponent(c.id)+'/export-file',
      {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path,media_only:!opts.zip,original:!c.adopted})})).json();
    showToast('已导出：'+res.filename);
  }catch(e){notifyError(e);showToast('导出失败，未记入导出记录')}
}
function exportClip(i){exportClipTo(draftState.results[i])}
/* 素材删除：先确认，后端校验路径后删文件；对应提取记录保留 */
async function deleteMedia(idx){const item=LIBRARY_SAMPLES[idx];if(!item)return;
  if(!confirm('删除素材「'+item.name+'」？\n对应的提取记录会保留，但将无法再试听或重新导出。'))return;
  try{await request('/api/media/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:item.name})});
    LIBRARY_SAMPLES.splice(idx,1);renderLibraryPage();showToast('已删除素材 '+item.name);
  }catch(e){notifyError(e)}}
/* 批量导出：选一个文件夹，当前任务的所有候选逐段写入（重名自动加后缀） */
async function batchExportRun(){
  const rs=draftState.results||[];if(!rs.length){showToast('还没有可导出的片段');return}
  if(extractPhase==='running'){showToast('提取还在后台进行，完成后再导出');return}
  if(!window.nativeBridge||!nativeBridge.selectFolder){showToast('批量导出需要在 Mingle 客户端中使用');return}
  const dir=await nativeBridge.selectFolder('选择批量导出保存的文件夹');
  if(!dir){showToast('已取消批量导出');return}
  showToast('正在批量导出 '+rs.length+' 段…');
  try{const res=await(await request('/api/studio/'+encodeURIComponent(rs[0].run)+'/export-batch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dir,clip_ids:rs.map(c=>c.id)})})).json();
    for(const f of res.files){await ExportsAPI.record({name:f.name,format:f.format,mediaType:rs[0].mediaType||'video',durationLabel:f.durationLabel,dir:res.dir,filename:f.filename,source:{run:rs[0].run,id:String(f.clipId)}})}
    showToast('批量导出完成：'+res.files.length+' 段已保存到所选文件夹');
  }catch(e){notifyError(e);showToast('批量导出未完成，已写入的文件保留')}
}
const dockAudio=new Audio();
function playDock(){
  const t=tracks[trackIndex];if(!t?.url){isPlaying=false;renderPlayer();showToast('此条目暂无音源');return}
  if(dockAudio.getAttribute('src')!==t.url){
    dockAudio.src=t.url;
    const position=Number(t.current)||0;
    dockAudio.onloadedmetadata=()=>{if(position>0&&position<dockAudio.duration-.25)dockAudio.currentTime=position;dockAudio.onloadedmetadata=null};
  }
  persistDockQueue();dockAudio.play().catch(notifyError)
}
function sendClipToPlayer(i){const c=draftState.results[i];if(!c)return;selectedClip=c;updateRunAddress();tracks.unshift({title:c.title,artist:draftState.media.name,duration:tcToSec(c.duration),current:0,playbackMode:'single',url:previewURL(c)});trackIndex=0;playDock()}
// 收藏页试听入口（favorites.js favPlay）走这里：info={title,subtitle,url}
function dockPlayTrack(info){if(!info||!info.url){showToast('此条目暂无音源');return}tracks.unshift({title:info.title,artist:info.subtitle||'',duration:tcToSec(info.durationLabel||info.duration||'')||0,current:0,url:info.url});trackIndex=0;playDock()}
dockAudio.ontimeupdate=()=>{const t=tracks[trackIndex];if(t?.url===dockAudio.getAttribute('src')){t.current=dockAudio.currentTime;t.duration=dockAudio.duration||t.duration;renderPlayer()}};
dockAudio.onplay=()=>{isPlaying=true;renderPlayer()};dockAudio.onpause=()=>{isPlaying=false;renderPlayer()};
function prevTrack(){trackIndex=(trackIndex+tracks.length-1)%tracks.length;dockAudio.pause();playDock()}
function isSinglePreview(track){
  if(!track)return false;
  // Recognize preview entries saved before playbackMode was introduced.
  return track.playbackMode==='single'||/^\/api\/studio\/[^/]+\/(?:edit\/preview|preview\/range)(?:\?|$)/.test(track.url||'');
}
function nextTrack(){trackIndex=(trackIndex+1)%tracks.length;dockAudio.pause();playDock()}
function togglePlay(){if(playerState.item){setPlaying(realMedia.paused);return}if(dockAudio.paused)playDock();else dockAudio.pause()}
const realMedia=document.createElement('video');realMedia.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none';byId('pl-video-scene').append(realMedia);
const prototypeClose=closePlayer,prototypeNav=switchNav,prototypeSpeed=cycleSpeed,prototypeSeek=seekFromEvent,prototypeMarker=markerSeek;
closePlayer=function(){realMedia.pause();prototypeClose()};
function mountMedia(m,c){dockAudio.pause();const info=c?{...m,duration:c.duration,clips:[]}:m;realMedia.src=c?previewURL(c):'/media/'+encodeURIComponent(m.name);realMedia.playbackRate=1;openPlayer(info,0,null)}
openPlayerByIndex=function(i){mountMedia(LIBRARY_SAMPLES[i])};openPlayerClip=function(i,j){mountMedia(LIBRARY_SAMPLES[i],LIBRARY_SAMPLES[i].clips[j])};
function setPlaying(on){if(!playerState.item)return;if(on)realMedia.play().catch(notifyError);else realMedia.pause()}
realMedia.onloadedmetadata=()=>{playerState.dur=realMedia.duration;byId('pl-dur').textContent=fmtSec(realMedia.duration)};
realMedia.ontimeupdate=()=>{if(!playerState.item)return;playerState.cur=realMedia.currentTime;updatePlayerUI()};
for(const event of ['play','pause','ended'])realMedia.addEventListener(event,()=>{playerState.playing=!realMedia.paused&&!realMedia.ended;byId('player-view').classList.toggle('is-playing',playerState.playing);scheduleControlsHide()});
cycleSpeed=function(){prototypeSpeed();realMedia.playbackRate=playerState.speed};seekFromEvent=function(e){prototypeSeek(e);realMedia.currentTime=playerState.cur};markerSeek=function(i){prototypeMarker(i);realMedia.currentTime=playerState.cur};
const originalMute=toggleMute,originalVolume=setVolume;toggleMute=function(){originalMute();realMedia.muted=playerState.muted};setVolume=function(v){originalVolume(v);realMedia.volume=Number(v)/Number(byId('pl-vol')?.max||100);realMedia.muted=playerState.muted};
let editorClip=null;
function hlEnsureFrame(){let c=editorClip||selectedClip;if(!c){const row=recentTasks.find(r=>r.clips.length);if(row)c=makeClip(row.id,row.clips[0],row.clips[0].choice)}if(!c){byId('ew-load-text').textContent='请先提取高光片段';return}let frame=hlBridge.frame;if(!frame){frame=document.createElement('iframe');frame.title='剪辑工作台';frame.allow='autoplay; fullscreen';frame.onload=()=>{if(frame.contentWindow.location.pathname==='/mingle'){const params=new URL(frame.contentWindow.location.href).searchParams;location.assign('/mingle?'+params);return}hlMarkReady()};byId('editor-stage').append(frame);hlBridge.frame=frame}const url=roomURL(c);if(frame.getAttribute('src')!==url)frame.src=url;hlShowChip(c.title)}
function reloadEditorFrame(){if(hlBridge.frame)hlBridge.frame.contentWindow.location.reload();else hlEnsureFrame()}
sendSingleClipToEditor=function(i,j){editorClip=LIBRARY_SAMPLES[i].clips[j];openEditorWorkbench(LIBRARY_SAMPLES[i].name)};
switchNav=function(btn){realMedia.pause();document.documentElement.classList.remove('return-run');prototypeNav(btn)};

// Keep the card on the exact shortlist shown by the current platform and search.
const focusCard=document.querySelector('.focus-card');
const focusTitle=focusCard.querySelector('.focus-title'), focusSummary=focusCard.querySelector('.focus-summary');
let focusStories=[], focusIndex=0, focusTimer, focusVersion=0, focusAnimations=[], reportStory=null;
function paintFocusStory(){
  const story=focusStories[focusIndex];
  focusTitle.textContent=story?.title||'暂无热点';focusSummary.textContent=story?.summary||'';
  focusCard.querySelector('.focus-badge').textContent=story?`#${focusIndex+1} 深度焦点`:'深度焦点';
  focusCard.querySelectorAll('button').forEach(button=>button.disabled=!story);
}
function scheduleFocus(){
  clearTimeout(focusTimer);
  if(focusStories.length>1 && !document.hidden && !focusCard.matches(':hover,:focus-within') && !reportStory)
    focusTimer=setTimeout(advanceFocus,6000);
}
function setFocusStories(items){
  ++focusVersion;clearTimeout(focusTimer);focusAnimations.forEach(a=>a.cancel());focusAnimations=[];
  const previous=focusStories[focusIndex];focusStories=items;
  focusIndex=Math.max(0,items.findIndex(i=>i.platformId===previous?.platformId && i.title===previous.title));
  paintFocusStory();scheduleFocus();
}
async function advanceFocus(){
  if(focusStories.length<2)return;
  const version=focusVersion,reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const elements=[focusTitle,focusSummary];
  const animate=(el,frames,duration,delay=0)=>el.animate(frames,{duration,delay,fill:'both',easing:'ease-in-out'});
  try{
    if(!reduce){focusAnimations=elements.map(el=>animate(el,[{opacity:1},{opacity:0}],190));await Promise.all(focusAnimations.map(a=>a.finished))}
    if(version!==focusVersion)return;
    focusIndex=(focusIndex+1)%focusStories.length;paintFocusStory();focusAnimations.forEach(a=>a.cancel());
    if(!reduce){focusAnimations=elements.map((el,i)=>animate(el,[{opacity:0,transform:'translateY(4px)'},{opacity:1,transform:'none'}],280,i*145));await Promise.all(focusAnimations.map(a=>a.finished))}
  }catch(e){if(e.name!=='AbortError')throw e}finally{if(version===focusVersion){focusAnimations.forEach(a=>a.cancel());focusAnimations=[];scheduleFocus()}}
}
for(const event of ['mouseenter','mouseleave','focusin','focusout'])focusCard.addEventListener(event,()=>queueMicrotask(scheduleFocus));
document.addEventListener('visibilitychange',scheduleFocus);
function openFocusReportModal(){
  reportStory=focusStories[focusIndex];if(!reportStory)return;scheduleFocus();
  const body=document.querySelector('#report-modal-backdrop .report-body');body.replaceChildren();
  const title=document.createElement('h3'),summary=document.createElement('p');title.textContent=reportStory.title;summary.textContent=reportStory.summary;body.append(title,summary);
  byId('report-modal-backdrop').classList.add('open');
}
function closeFocusReportModal(){byId('report-modal-backdrop').classList.remove('open');reportStory=null;scheduleFocus()}
function copyFocusReport(){if(reportStory)copyTextFallback(reportStory.title+'\n'+reportStory.summary)}
function useFocusTopicInExtractor(){if(!reportStory)return;const title=reportStory.title;closeFocusReportModal();draftState.prompt=`围绕「${title}」，从素材中找出相关原声。`;resetExtractionToIdle();syncWorkspaceUI();scheduleDraftSave();expandExtractor()}
// Serialize submissions so completed broadcasts enter the dock in click order.
const podcastJobs=new Map();
let broadcastWork=Promise.resolve();
const dockCard=document.querySelector('.player-card');
const dockInfo=dockCard.querySelector('.player-info');
dockInfo.tabIndex=0;dockInfo.setAttribute('role','button');dockInfo.setAttribute('aria-label','展开播放器');dockInfo.setAttribute('aria-expanded','false');
const dockStatus=document.createElement('div');dockStatus.className='dock-status';dockStatus.setAttribute('role','status');dockStatus.hidden=true;
dockCard.insertBefore(dockStatus,dockCard.querySelector('.player-controls'));
let expandedDock=null;
// One snapshot per home page. A full navigation destroys the Audio element and job map.
const dockStoreKey='mingle.dock.queue.v1';let restoringDock=true,departed=false,lastCheckpoint=0;
function persistDockQueue(){
  if(restoringDock||departed)return;
  const playable=tracks.filter(t=>typeof t.url==='string'&&t.url.startsWith('/api/'));
  const jobs=[...podcastJobs.values()].map(({body,error,detail})=>({body,error,detail}));
  try{localStorage.setItem(dockStoreKey,JSON.stringify({tracks:playable,index:playable.indexOf(tracks[trackIndex]),jobs}))}
  catch(e){console.warn('播放器队列未能保存',e.name)}
}
function restoreDockQueue(){
  let saved;try{saved=JSON.parse(localStorage.getItem(dockStoreKey)||'null')}catch{}
  try{
    const playlist=(Array.isArray(saved?.tracks)?saved.tracks:[]).filter(t=>typeof t?.url==='string'&&t.url.startsWith('/api/'));
    if(playlist.length){tracks.splice(0,tracks.length,...playlist);trackIndex=Math.max(0,Math.min(Number(saved.index)||0,tracks.length-1))}
    for(const job of Array.isArray(saved?.jobs)?saved.jobs:[]){
      if(!job?.body?.title)continue;
      const key=JSON.stringify(job.body);if(playlist.some(t=>t.broadcast===key))continue;
      if(job.error)podcastJobs.set(key,{...job,stage:'生成失败，点击播放器重试'});
      else enqueuePodcast(job.body);
    }
  }finally{restoringDock=false;paintJobs()}
}
dockAudio.addEventListener('timeupdate',()=>{if(Date.now()-lastCheckpoint>2000){lastCheckpoint=Date.now();persistDockQueue()}});
dockAudio.addEventListener('pause',persistDockQueue);
window.addEventListener('pagehide',()=>{persistDockQueue();departed=true});
window.addEventListener('pageshow',()=>{departed=false});

function paintJobs(){
  persistDockQueue();
  const jobs=[...podcastJobs.values()];const current=jobs.find(j=>!j.error)||jobs[0];
  dockStatus.hidden=!current;
  if(current){dockStatus.textContent=current.stage+' · '+current.body.title+(jobs.length>1?'（另有 '+(jobs.length-1)+' 条）':'');dockStatus.dataset.busy=String(!current.error);dockStatus.title=dockStatus.textContent}
  syncHotQueue();if(expandedDock)renderDockList();
}
function podcastBody(story){return {title:story.title,summary:story.summary||'',source:getPlatformMeta(story.platformId).name,mode:'dialogue',host_voice:'Cherry',guest_voice:'Ethan'}}
function addFocusToPlayer(){const story=focusStories[focusIndex];if(story)enqueuePodcast(podcastBody(story))}
function queueHotStory(id){const story=findHotItemById(id);if(story)enqueuePodcast(podcastBody(story))}
function queueCaption(id){
  const story=findHotItemById(id);if(!story)return '加入播报队列';
  const key=JSON.stringify(podcastBody(story)),job=podcastJobs.get(key);
  if(job)return job.error?'重新加入队列':job.stage;
  return tracks.some(track=>track.broadcast===key)?'已加入播放器':'加入播报队列';
}
function syncHotQueue(){document.querySelectorAll('[data-podcast-id]').forEach(b=>{b.textContent=queueCaption(b.dataset.podcastId)})}
function enqueuePodcast(body){
  const identity=JSON.stringify(body),existing=tracks.findIndex(t=>t.broadcast===identity);
  if(existing>=0){showToast('这条热点已在播放器中');if(dockAudio.paused){trackIndex=existing;playDock()}return}
  if(podcastJobs.has(identity)&&!podcastJobs.get(identity).error){showToast('这条热点已在生成队列中');return}
  const job={body,stage:'等待生成',error:false};podcastJobs.set(identity,job);paintJobs();
  broadcastWork=broadcastWork.then(async()=>{
    const options={method:'POST',headers:{'Content-Type':'application/json'},body:identity};
    job.stage='正在解析话题、撰写文稿';paintJobs();
    await (await request('/api/broadcasts/script',options)).json();
    job.stage='正在合成播客音频';paintJobs();
    const data=await(await request('/api/broadcasts',options)).json();
    const first=!tracks.some(t=>t.url),current=tracks[trackIndex];
    for(let i=tracks.length-1;i>=0;i--)if(!tracks[i].url)tracks.splice(i,1);
    tracks.push({broadcast:identity,title:body.title,artist:body.source+' · 双人对谈',current:0,duration:data.duration,url:data.url});
    trackIndex=first?tracks.length-1:Math.max(0,tracks.indexOf(current));
    podcastJobs.delete(identity);paintJobs();
    if(first||(dockAudio.ended&&!isSinglePreview(current)&&trackIndex===tracks.length-2)){trackIndex=tracks.length-1;playDock()}else renderPlayer();
    showToast('播客已加入播放器');
  }).catch(e=>{job.error=true;job.stage='生成失败，点击播放器重试';job.detail=e.message;paintJobs()});
}
function renderDockList(){
  if(!expandedDock)return;
  const list=expandedDock.querySelector('.expanded-list');list.replaceChildren();
  for(const job of podcastJobs.values()){
    const row=document.createElement('div'),label=document.createElement('span'),detail=document.createElement('small');label.textContent=job.body.title;detail.textContent=job.error?job.detail:job.stage;row.append(label,detail);
    if(job.error){const retry=document.createElement('button');retry.textContent='重试';retry.onclick=()=>enqueuePodcast(job.body);row.append(retry)}list.append(row);
  }
  tracks.forEach((t,i)=>{if(!t.url)return;const btn=document.createElement('button');btn.textContent=(i===trackIndex?'●  ':'')+t.title;btn.onclick=()=>{trackIndex=i;playDock();renderDockList()};list.append(btn)});
  if(!list.childElementCount)list.textContent='从热点卡片点「加入播报」，即可在这里收听。';
  syncDockPlayback();
}
function syncDockPlayback(){
  if(!expandedDock)return;const track=tracks[trackIndex],usable=Boolean(track?.url);
  expandedDock.querySelector('h2').textContent=usable?track.title:([...podcastJobs.values()][0]?.body.title||'播放器');
  const play=expandedDock.querySelector('[data-play]'),seek=expandedDock.querySelector('input');play.textContent=dockAudio.paused?'播放':'暂停';play.disabled=!usable;
  const duration=Number.isFinite(dockAudio.duration)?dockAudio.duration:0;seek.max=duration||1;seek.disabled=!duration;seek.value=dockAudio.currentTime||0;
  expandedDock.querySelector('output').textContent=fmtSec(dockAudio.currentTime||0)+' / '+fmtSec(duration);
}
function expandDock(){
  if(expandedDock)return;const box=document.createElement('dialog');expandedDock=box;box.className='expanded-dock';box.setAttribute('aria-label','播客播放器');
  box.innerHTML='<header><span>播客播放器</span><button data-close aria-label="收起播放器">收起 ⌄</button></header><h2></h2><input type="range" min="0" step="0.1" aria-label="播放位置"><output></output><nav><button data-prev>上一条</button><button data-play></button><button data-next>下一条</button></nav><h3>播放队列</h3><div class="expanded-list"></div>';
  document.body.append(box);box.showModal();dockInfo.setAttribute('aria-expanded','true');renderDockList();
  const rect=dockCard.getBoundingClientRect(),end=box.getBoundingClientRect();const origin=`translate(${rect.left-end.left}px,${rect.bottom-end.bottom}px) scale(${rect.width/end.width},${rect.height/end.height})`;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;let closing=false;
  if(!reduced)box.animate([{transform:origin,opacity:.4},{transform:'none',opacity:1}],{duration:290,easing:'cubic-bezier(.2,.8,.2,1)'});
  async function collapse(){if(closing)return;closing=true;if(!reduced)await box.animate([{transform:'none',opacity:1},{transform:origin,opacity:.15}],{duration:180,easing:'ease-in'}).finished;box.close()}
  box.oncancel=e=>{e.preventDefault();collapse()};box.onclose=()=>{expandedDock=null;dockInfo.setAttribute('aria-expanded','false');box.remove();dockInfo.focus()};box.querySelector('[data-close]').onclick=collapse;
  box.querySelector('[data-prev]').onclick=()=>{if(tracks.some(t=>t.url))prevTrack();renderDockList()};box.querySelector('[data-next]').onclick=()=>{if(tracks.some(t=>t.url))nextTrack();renderDockList()};box.querySelector('[data-play]').onclick=()=>{if(dockAudio.paused)playDock();else dockAudio.pause()};box.querySelector('input').oninput=e=>{dockAudio.currentTime=Number(e.target.value)};
}
dockCard.addEventListener('click',e=>{if(!e.target.closest('button'))expandDock()});dockInfo.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();expandDock()}};
for(const evt of ['loadedmetadata','timeupdate','pause','play','ended'])dockAudio.addEventListener(evt,syncDockPlayback);
dockAudio.onended=()=>{if(isSinglePreview(tracks[trackIndex])){isPlaying=false;renderPlayer();persistDockQueue();return}const next=tracks.findIndex((t,i)=>i>trackIndex&&t.url);if(next>=0){trackIndex=next;playDock()}else{isPlaying=false;renderPlayer()}};

function showImportRecovery(message,media){
  const row=byId('retry-row'),hint=row.querySelector('.status-hint');hint.textContent=message;
  row.querySelectorAll('[data-recovery]').forEach(b=>b.remove());
  let host='';try{host=new URL(media.name).hostname}catch{}
  if(media.source!=='link'||!/(^|\.)(douyin\.com|iesdouyin\.com)$/i.test(host))return;
  function action(text,fn){const b=document.createElement('button');b.type='button';b.className='replace-btn';b.dataset.recovery='1';b.textContent=text;b.onclick=fn;row.append(b);return b}
  action('选择本地视频',()=>{switchSourceTab('local');byId('media-file-input').click()});
}
// favorites.js 等后加载脚本里用 window.X 判断能力，这里把需要跨脚本用的入口挂上去。
// （函数声明是脚本级词法绑定，不在 window 上，直接判 window.X 会全部落空。）
window.request=request;window.previewURL=previewURL;window.roomURL=roomURL;window.mediaURL=mediaURL;
window.makeClip=makeClip;window.draftState=draftState;window.exportClipTo=exportClipTo;
window.dockPlayTrack=dockPlayTrack;

/* ---- 素材选择弹窗：搜索 + 类型筛选 + 用过优先排序 ---- */
const libModalState = {q:'', type:'all'};
function hotPillSync(){const pill=document.getElementById('hot-live-pill');if(!pill)return;pill.hidden=!currentHotList||!currentHotList.length;}
function libModalType(btn){
  libModalState.type = btn.dataset.type;
  document.querySelectorAll('.lib-mtab').forEach(b => b.classList.toggle('active', b === btn));
  renderLibraryModal();
}

/* ---- 后台提取状态胶囊 ----
 * 提取慢时可以返回工作台/去其他页面，SSE 在页面后台继续跑；
 * 顶栏胶囊常驻显示阶段，完成后变成强调色一键返回按钮。
 * 注入点与 window-controls.js 相同（各页头），保证任何页面都可见。 */
const EXTRACT_STAGE_LABEL = { source: '准备素材', transcript: '转写', selection: '筛选片段', save: '保存结果' };
let extractPending = false;   // 提取结束时用户不在提取器里 → 胶囊显示一键返回
let extractStageLabel = '';
function extractPillSync() {
  document.querySelectorAll('.extract-pill').forEach(function (pill) {
    if (extractPhase === 'running') {
      const stage = extractStageLabel || EXTRACT_STAGE_LABEL[stages[activeStepIdx]] || '准备中';
      pill.className = 'extract-pill is-running';
      pill.innerHTML = '<span class="extract-spin"></span><span>正在提取 · ' + escapeText(stage) + '</span>';
      pill.hidden = false;
    } else if (extractPending && extractPhase === 'done') {
      pill.className = 'extract-pill is-done';
      pill.innerHTML = '<span>✓ 提取完成 · 查看结果</span>';
      pill.hidden = false;
    } else if (extractPending && extractPhase === 'failed') {
      pill.className = 'extract-pill is-done is-failed';
      pill.innerHTML = '<span>⚠ 提取失败 · 查看详情</span>';
      pill.hidden = false;
    } else {
      pill.hidden = true;
    }
  });
}
function extractPillInit() {
  document.querySelectorAll('.top-header,.ext-header,.hot-exp-header,.top-bar,.studio-top-bar').forEach(function (header) {
    const pill = document.createElement('button');
    pill.type = 'button';
    pill.className = 'extract-pill';
    pill.hidden = true;
    pill.title = '点击回到提取视图';
    pill.onclick = function () {
      const hadPending = extractPending;
      if (extractPending) extractPending = false;
      extractPillSync();
      if (!isExtractorExpanded) expandExtractor();
      if (hadPending && extractPhase === 'done') {
        setTimeout(function () {
          const rs = byId('results-section');
          if (rs && isExtractorExpanded) rs.scrollIntoView({ block: 'start', behavior: 'smooth' });
        }, 400);
      }
    };
    const actions = header.querySelector('.native-window-actions');
    if (actions) header.insertBefore(pill, actions); else header.append(pill);
  });
  extractPillSync();
}
// 结果页「剪这一段」/收藏页「进入剪辑室」是整页跳转，会中断后台提取，提取中先拦下
/* 跳走前记住结果区滚动位置：从剪辑室返回时恢复原位，而不是甩回页面顶部 */
function findScrollParent(el){for(let p=el&&el.parentElement;p&&p!==document.body;p=p.parentElement){const s=getComputedStyle(p);if(/(auto|scroll)/.test(s.overflowY)&&p.scrollHeight>p.clientHeight+2)return p}return document.scrollingElement}
function saveReturnScroll(){try{const rs=byId('results-section'),c=findScrollParent(rs);const pos=c&&c!==document.scrollingElement?c.scrollTop:(window.scrollY||0);sessionStorage.setItem('mingle.returnScroll',JSON.stringify({pos,ts:Date.now()}))}catch(e){}}
function restoreReturnScroll(){try{
  const s=JSON.parse(sessionStorage.getItem('mingle.returnScroll')||'null');
  sessionStorage.removeItem('mingle.returnScroll');
  if(!s)return;
  // 恢复时机交给 renderResults：内容插入的同一帧同步设 scrollTop，
  // 不存在「先画 0 位置再跳」的中间帧；3 秒没被消费就放弃
  window.__pendingReturnScroll = s.pos;
  setTimeout(()=>{window.__pendingReturnScroll = null}, 3000);
}catch(e){}}
function applyPendingReturnScroll(){
  if(window.__pendingReturnScroll == null) return;
  const list = document.getElementById('results-list');
  if(!list || !list.children.length) return;   // 结果还没渲染出来，不消费
  const pos = window.__pendingReturnScroll;
  window.__pendingReturnScroll = null;
  const t = document.querySelector('.ext-body');
  if(t) t.scrollTop = pos;
  // 结果区随返回轻缓浮现（配合 early CSS 的零闪现首帧）
  if(list.animate) list.animate(
    [{opacity: 0, transform: 'translateY(10px)'}, {opacity: 1, transform: 'none'}],
    {duration: 240, easing: 'cubic-bezier(0.22, 1, 0.36, 1)'});
}
/* 从剪辑室返回的加载路径：跳过 hero morph 动画，首帧即提取器全屏
   （首帧零闪现由 head 早期 CSS html.return-run 完成，这里同步 JS 状态） */
function expandExtractorInstant(){
  if(isExtractorExpanded||isMorphing)return;
  const overlay=document.getElementById('extractor-overlay');
  const heroCard=document.getElementById('hero-card');
  const homeShell=document.getElementById('home-shell');
  const slot=document.getElementById('expanded-title-slot');
  const morphTitle=document.getElementById('morph-title');
  overlay.classList.remove('is-animating');
  overlay.style.left='0px';overlay.style.top='0px';
  overlay.style.width='100%';overlay.style.height='100%';
  overlay.style.borderRadius='0px';
  overlay.style.visibility='visible';
  overlay.classList.add('is-visible');
  overlay.setAttribute('aria-hidden','false');
  if(heroCard)heroCard.classList.add('is-hidden-for-morph');
  if(homeShell)homeShell.classList.add('is-dimmed');
  document.querySelectorAll('.ext-chrome').forEach(el=>el.classList.add('revealed'));
  const extBody=document.getElementById('ext-body');if(extBody)extBody.classList.add('revealed');
  if(slot)slot.style.opacity='1';
  if(morphTitle)morphTitle.style.display='none';
  isExtractorExpanded=true;isMorphing=false;
  if(typeof syncWorkspaceUI==='function')syncWorkspaceUI();
}
function clipToEditor(i) {
  const c = draftState.results[i];
  if (!c) return;
  if (extractPhase === 'running') { showToast('提取还在后台进行，完成后再进入剪辑室'); return; }
  saveReturnScroll();
  location.assign(roomURL(c));
}

const queryBox=byId('home-search'),hitsBox=byId('home-hits');
function searchText(value){return String(value||'').normalize('NFKC').toLocaleLowerCase().replace(/\s+/g,' ').trim()}
function matchesHome(...fields){const text=searchText(fields.join(' '));return homeSearchTerm.split(' ').every(word=>text.includes(word))}
function renderHomeSearch(){
  hitsBox.replaceChildren();hitsBox.hidden=!homeSearchTerm;if(hitsBox.hidden)return;
  function group(label,matches,describe,open){
    if(!matches.length)return;
    const heading=document.createElement('strong');heading.textContent=label+' · '+matches.length;hitsBox.append(heading);
    for(const item of matches){const button=document.createElement('button');button.type='button';button.textContent=describe(item);button.onclick=()=>{queryBox.value='';onHomeSearch('');switchNav(document.querySelector('.nav-item[data-nav="工作台"]'));Promise.resolve(open(item)).catch(notifyError)};hitsBox.append(button)}
  }
  const topics=Object.values(MOCK_HOTSPOT_DB).flat().filter(t=>matchesHome(t.title,t.summary,getPlatformMeta(t.platformId).name));
  group('热点',topics,t=>getPlatformMeta(t.platformId).short+' · '+t.title,async t=>{await selectHotPlatform(t.platformId);expandHotOverlay();openHotDetail(null,t.id)});
  const records=searchableRuns.map(r=>{const hit=r.clips.find(c=>matchesHome(r.name,r.instruction,c.title,c.quote,c.text));return {r,hit}}).filter(({r,hit})=>matchesHome(r.name,r.instruction)||hit);
  group('提取记录',records,({r,hit})=>r.name+' · '+(r.instruction||hit?.title||'提取任务'),({r,hit})=>openRun(r.id,hit?.id));
  if(!hitsBox.children.length)hitsBox.textContent='没有找到匹配的热点或提取记录';
}
function onHomeSearch(value){homeSearchTerm=searchText(value);renderRecentTasks();renderHomeHotList();renderHomeSearch()}
queryBox.addEventListener('focus',()=>{if(homeSearchTerm)renderHomeSearch()});
queryBox.addEventListener('keydown',e=>{if(e.isComposing||e.keyCode===229)return;if(e.key==='Enter'){e.preventDefault();hitsBox.querySelector('button')?.click()}else if(e.key==='ArrowDown'){e.preventDefault();hitsBox.querySelector('button')?.focus()}else if(e.key==='Escape'){queryBox.value='';onHomeSearch('')}});
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.search-pill'))hitsBox.hidden=true});
