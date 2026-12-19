/* ============================================================
 * 收藏片段 / 导出记录 · 演示数据（全部为示例，非真实记录）
 * 真实接入后由适配层（favorites.js · FavoritesAPI / ExportsAPI）
 * 改从后端与本地存储读取，本文件可整体删除，页面组件不直接引用它。
 * 字段契约见 favorites.js 顶部注释，与 mingle.js 的 clip 对象一致。
 * ============================================================ */
const FAV_DEMO = {
  demo: true,
  favorites: [
    {
      key: 'DEMO-run-neihao:c9', run: 'DEMO-run-neihao', id: 'c9',
      title: '收尾金句：不要在脑子里反复跟人吵架',
      quote: '找人复述：把内心独白变成对话，说出口的那一刻内耗就少了一半。',
      timecode: '24:12 — 24:41', duration: '0:29', durationSec: 29,
      startSec: 1452, endSec: 1481, first: 102, last: 104,
      mediaType: 'video', sourceMedia: '对谈：别让内耗拖垮你.mp4',
      index: 9, favoriteAt: '11-26 22:41', favoriteNote: '适合做收尾，剪掉了开头多余的「第九」',
      savedEdit: { version: 'v2', label: '已剪辑 · 11-26', startSec: 1450.8, endSec: 1481.5, first: 102, last: 104 },
      mediaPresent: true
    },
    {
      key: 'DEMO-run-neihao:c5', run: 'DEMO-run-neihao', id: 'c5',
      title: '最小动作打断空转',
      quote: '用最小动作打断空转：不想写论文，就先写两分钟，身体动起来系统才换档。',
      timecode: '12:33 — 12:58', duration: '0:25', durationSec: 25,
      startSec: 753, endSec: 778, first: 52, last: 54,
      mediaType: 'video', sourceMedia: '对谈：别让内耗拖垮你.mp4',
      index: 5, favoriteAt: '11-25 21:30',
      mediaPresent: true
    },
    {
      key: 'DEMO-run-neihao:c2', run: 'DEMO-run-neihao', id: 'c2',
      title: '把反刍换成书写',
      quote: '把反刍换成书写：十分钟把大脑倒空在纸上，剩下的交给明天。',
      timecode: '03:41 — 04:05', duration: '0:24', durationSec: 24,
      startSec: 221, endSec: 245, first: 15, last: 17,
      mediaType: 'video', sourceMedia: '对谈：别让内耗拖垮你.mp4',
      index: 2, favoriteAt: '11-25 21:12',
      mediaPresent: true
    },
    {
      key: 'DEMO-run-ep42:a3', run: 'DEMO-run-ep42', id: 'a3',
      title: '命名情绪，一句话讲透',
      quote: '把「我不舒服」说成「我在焦虑」，强度立刻降一档。',
      timecode: '04:15 — 04:26', duration: '0:11', durationSec: 11,
      startSec: 255, endSec: 266, first: 10, last: 11,
      mediaType: 'audio', sourceMedia: '原声早报 Ep.42 · 成品.wav',
      index: 3, favoriteAt: '11-26 09:20', favoriteNote: '下次做短视频开场用',
      mediaPresent: true
    },
    {
      key: 'DEMO-run-sleep:s2', run: 'DEMO-run-sleep', id: 's2',
      title: '生物钟比你更记仇',
      quote: '周末补觉别超过一小时，生物钟比你更记仇。',
      timecode: '17:02 — 17:31', duration: '0:29', durationSec: 29,
      startSec: 1022, endSec: 1051, first: 71, last: 74,
      mediaType: 'video', sourceMedia: '睡眠修复课.mp4',
      index: 2, favoriteAt: '10-12 08:02',
      mediaPresent: false
    }
  ],
  exports: [
    {
      key: 'exp-demo-1', name: '不要在脑子里反复跟人吵架（收尾版）',
      format: 'MP4', mediaType: 'video', durationLabel: '0:18', exportedAt: '今天 18:20',
      dir: 'output', filename: 'clip-c9-final.mp4', present: true, demo: true
    },
    {
      key: 'exp-demo-2', name: '原声早报 Ep.42 · 成品',
      format: 'M4A', mediaType: 'audio', durationLabel: '11:42', exportedAt: '11-26 09:15',
      dir: 'output', filename: 'ep42-final.m4a', present: true, demo: true
    },
    {
      key: 'exp-demo-3', name: '深度工作课 · 开场 30 秒',
      format: 'ZIP（带字幕）', mediaType: 'video', durationLabel: '0:30', exportedAt: '11-25 20:44',
      dir: 'output', filename: 'clip-f1-srt.zip', present: false, demo: true
    },
    {
      key: 'exp-demo-4', name: '睡眠修复课 · 第 2 段',
      format: 'M4A', mediaType: 'audio', durationLabel: '0:29', exportedAt: '10-11 21:03',
      dir: 'output', filename: 'clip-s2.m4a', present: true, demo: true
    }
  ],
  /* 批量导出（一次九个片段）启用后，进行中的任务放进这里；当前仅演示 */
  inProgress: [
    { key: 'batch-demo', name: '九个减少内耗的方法 · 批量 9 段', pct: 64, totalLabel: '9 段 · MP4' }
  ]
};
