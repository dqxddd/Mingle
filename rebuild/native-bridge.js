/* 桌面宿主通道：save-as（系统另存对话框）与 reveal（资源管理器定位）。
 *
 * 宿主 MingleWindow 的 WebMessageReceived 里处理：
 *   save-as|<req>|<encodeURIComponent(title)>|<encodeURIComponent(filter)>|<encodeURIComponent(filename)>
 *   reveal|<path>
 * 回包：
 *   save-as-reply|<req>|<路径或空串>（用户取消时空串）
 *
 * 字段一律 encodeURIComponent，因为 SaveFileDialog 的 filter 自带 '|' 分隔符。
 * 浏览器/开发环境没有 chrome.webview：window.nativeBridge 为 null，
 * 调用方自行退回 <a download> 下载。
 */
(function () {
  // The desktop host receives messages on the top-level WebView. Share its reply channel with the same-origin editor.
  if (window !== window.top) {
    try { if (window.top.location.origin === location.origin && window.top.nativeBridge) {
      window.nativeBridge = window.top.nativeBridge; return;
    } } catch (_) {}
  }
  const native = (window.chrome && window.chrome.webview) || null;
  if (!native || !native.postMessage) { window.nativeBridge = null; return; }
  const PREFIX = 'save-as-reply|';
  const pending = new Map();
  let seq = 0;
  native.addEventListener('message', function (e) {
    const data = e.data;
    if (typeof data !== 'string' || data.indexOf(PREFIX) !== 0) return;
    const rest = data.slice(PREFIX.length);
    const sep = rest.indexOf('|');
    if (sep < 0) return;
    const resolve = pending.get(rest.slice(0, sep));
    if (resolve) { pending.delete(rest.slice(0, sep)); resolve(rest.slice(sep + 1)); }
  });
  window.nativeBridge = {
    saveAs: function (title, filter, filename) {
      return new Promise(function (resolve) {
        const req = 'r' + (++seq);
        pending.set(req, resolve);
        native.postMessage(['save-as', req,
          encodeURIComponent(title || ''), encodeURIComponent(filter || ''),
          encodeURIComponent(filename || '')].join('|'));
        // 对话框被极端情况吞掉时兜底，别让页面永久挂起
        setTimeout(function () {
          if (pending.has(req)) { pending.delete(req); resolve(''); }
        }, 300000);
      });
    },
    reveal: function (path) { native.postMessage('reveal|' + String(path || '')); },
    /* 选择文件夹：返回所选目录路径，取消返回空串 */
    selectFolder: function (title) {
      return new Promise(function (resolve) {
        const req = 'f' + (++seq);
        pending.set(req, resolve);
        native.postMessage(['select-folder', req, encodeURIComponent(title || '')].join('|'));
        setTimeout(function () { if (pending.has(req)) { pending.delete(req); resolve(''); } }, 300000);
      });
    }
  };
})();
