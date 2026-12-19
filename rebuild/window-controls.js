// Installed by the native host for its top-level local pages only.
if (window === window.top) document.addEventListener('DOMContentLoaded', () => {
  const native = window.chrome.webview;
  if (!native) return;
  const actions = [['minimize','最小化','M3 8h10'],['maximize','最大化','M3.5 3.5h9v9h-9z'],['close','关闭','M4 4l8 8M12 4l-8 8']];
  const headers = document.querySelectorAll('.top-header,.ext-header,.hot-exp-header,.top-bar,.studio-top-bar');
  const style = document.createElement('style');
  style.textContent = `.native-header{padding-inline-end:calc(var(--original-end) + 102px)!important}.native-window-actions{position:absolute;right:8px;top:50%;transform:translateY(-50%);display:flex;gap:2px;align-items:center;color:inherit}.native-window-actions button{display:grid;place-items:center;width:32px;height:32px;border:0;border-radius:var(--r-sm,6px);background:transparent;color:inherit;opacity:.65;cursor:default;padding:0}.native-window-actions button:hover,.native-window-actions button:focus-visible{opacity:1;background:#85858b26}.native-window-actions button:last-child:hover{color:white;background:#c84242}.native-window-actions svg{width:13px;height:13px;fill:none;stroke:currentColor;stroke-width:1.35;pointer-events:none}`;
  document.head.append(style);
  for (const header of headers) {
    const computed = getComputedStyle(header);
    header.style.setProperty('--original-end',computed.paddingInlineEnd);
    if(computed.position==='static')header.style.position='relative';
    header.classList.add('native-header');
    const group=document.createElement('div');group.className='native-window-actions';group.setAttribute('role','group');group.setAttribute('aria-label','窗口操作');
    for(const [action,name,path] of actions){
      const button=document.createElement('button');button.type='button';button.title=name;button.setAttribute('aria-label',name);button.dataset.action=action;
      button.innerHTML=`<svg viewBox="0 0 16 16" aria-hidden="true"><path d="${path}"/></svg>`;
      button.onclick=()=>native.postMessage(action);group.append(button);
    }
    header.append(group);
    const interactive='button,a,input,select,textarea,label,[role=button],[tabindex],.native-window-actions';
    let down=null;
    header.addEventListener('pointerdown',e=>{down=e.button===0&&!e.target.closest(interactive)?[e.clientX,e.clientY]:null});
    header.addEventListener('pointermove',e=>{if(down&&e.buttons===1&&Math.hypot(e.clientX-down[0],e.clientY-down[1])>=3){down=null;native.postMessage('drag')}});
    header.addEventListener('pointerup',()=>{down=null});
    header.addEventListener('dblclick',e=>{if(!e.target.closest(interactive))native.postMessage('maximize')});
  }
  native.addEventListener('message',e=>{if(!['maximized','normal'].includes(e.data))return;const full=e.data==='maximized';for(const b of document.querySelectorAll('.native-window-actions [data-action=maximize]')){b.title=full?'还原':'最大化';b.setAttribute('aria-label',b.title);b.querySelector('path').setAttribute('d',full?'M6 3h7v7M3 6h7v7H3z':actions[1][2])}});
  native.postMessage('sync');
},{once:true});
