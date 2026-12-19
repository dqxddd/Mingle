/* ============================================================
 * 记忆空间 · 演示数据（全部为示例，非真实任务）
 * 真实接入后由适配层（memory.js · MemoryAPI）改从后端读取，
 * 本文件可整体删除，页面组件不直接引用它。
 * ============================================================ */
const MEMORY_DEMO = {
  demo: true,
  groups: [
    {
      id: 'mem-video-neihao9',
      kind: 'video',                       // 已完成的提取任务
      title: '九个减少内耗的方法',
      sourceMedia: '对谈：别让内耗拖垮你.mp4',
      runId: 'DEMO-run-neihao',            // 示例任务 ID（真实接入 = /api/mingle/index 的 run id）
      createdAt: '2026-11-25 21:04',
      clipCount: 9,
      mediaPresent: true,
      clips: [
        { id: 'c1', index: 1, timecode: '01:12 — 01:36', startSec: 72,  endSec: 96,  first: 4,  last: 6,  quote: '给情绪起名字——命名即降权。你能说出它叫什么，它就没那么大了。' },
        { id: 'c2', index: 2, timecode: '03:41 — 04:05', startSec: 221, endSec: 245, first: 15, last: 17, quote: '把反刍换成书写：十分钟把大脑倒空在纸上，剩下的交给明天。' },
        { id: 'c3', index: 3, timecode: '06:18 — 06:47', startSec: 378, endSec: 407, first: 26, last: 29, quote: '列「可控 / 不可控」两张清单，只划掉前者，后者的名字从桌上拿走。',
          savedEdit: { version: 'v1', label: '已剪辑 · 11-25', startSec: 376.4, endSec: 405.2, first: 26, last: 28 } },
        { id: 'c4', index: 4, timecode: '09:02 — 09:28', startSec: 542, endSec: 568, first: 38, last: 40, quote: '给自己设一个「担心时间」，其他时间担心来了就挂起，晚上统一处理。' },
        { id: 'c5', index: 5, timecode: '12:33 — 12:58', startSec: 753, endSec: 778, first: 52, last: 54, quote: '用最小动作打断空转：不想写论文，就先写两分钟，身体动起来系统才换档。' },
        { id: 'c6', index: 6, timecode: '15:47 — 16:09', startSec: 947, endSec: 969, first: 66, last: 68, quote: '减少选择就是减少内耗：早餐、穿搭、通勤路线，给琐事定死默认值。' },
        { id: 'c7', index: 7, timecode: '18:20 — 18:51', startSec: 1100, endSec: 1131, first: 78, last: 81, quote: '身体先于大脑：散步九分钟，比坐在原地想九小时更管用。' },
        { id: 'c8', index: 8, timecode: '21:05 — 21:30', startSec: 1265, endSec: 1290, first: 90, last: 92, quote: '降低标准：完成版比完美版更接近目标，先交付一个丑的第一版。' },
        { id: 'c9', index: 9, timecode: '24:12 — 24:44', startSec: 1452, endSec: 1484, first: 102, last: 105, quote: '找人复述：把内心独白变成对话，说出口的那一刻内耗就少了一半。',
          savedEdit: { version: 'v2', label: '已剪辑 · 11-26', startSec: 1450.8, endSec: 1481.5, first: 102, last: 104 } }
      ]
    },
    {
      id: 'mem-ep42',
      kind: 'podcast',
      title: '原声早报 Ep.42 · 精神内耗怎么破',
      runId: 'DEMO-run-ep42',
      createdAt: '2026-11-26 08:30',
      status: 'audio_ready',               // writing | script_ready_tts | audio_ready
      hotspot: { title: '「精神内耗」相关讨论热度上升', source: '微博 · 热点榜 #7' },
      versions: [
        { id: 'v2', label: '重生成 · 第 2 版', ready: true,  createdAt: '11-26 09:12', durationLabel: '11:42' },
        { id: 'v1', label: '初版 · 第 1 版',   ready: true,  createdAt: '11-26 08:58', durationLabel: '12:05' }
      ],
      rounds: [
        { speaker: '主持人', text: '早上好。今天聊一个老话题，但后台问得最多：精神内耗。先请搭档给个定义。' },
        { speaker: '搭档',   text: '内耗不是懒，是大脑两套系统在打架——想做的和不敢做的互相消耗，电量全花在原地。' },
        { speaker: '主持人', text: '我们上期拆过九个方法，听众催着要音频版。今天挑三个最常被问的：命名情绪、担心时间、最小动作。' },
        { speaker: '搭档',   text: '命名情绪最便宜也最快。心理学叫 affect labeling，把「我不舒服」说成「我在焦虑」，强度立刻降一档。' },
        { speaker: '主持人', text: '担心时间是给焦虑排班表，到点再担心，平时挂起。' },
        { speaker: '搭档',   text: '最小动作是换挡杆。别谈计划，先做两分钟，身体动起来，反刍就断了。' }
      ]
    },
    {
      id: 'mem-ep45',
      kind: 'podcast',
      title: '原声早报 Ep.45 · 拖延的心理账本',
      runId: 'DEMO-run-ep45',
      createdAt: '2026-11-27 09:02',
      status: 'script_ready_tts',          // 文稿完成，语音合成中
      hotspot: { title: '「拖延症自救」话题热度回升', source: '抖音 · 热榜 #12' },
      versions: [],
      rounds: [
        { speaker: '主持人', text: '拖延不是时间管理问题，是情绪管理问题——我们在躲的是任务带来的感受。' },
        { speaker: '搭档',   text: '心理账本这个比喻好：每拖一次，利息记在焦虑上，本金越滚越大。' },
        { speaker: '主持人', text: '所以解法不是列计划，是把第一笔还款变小：五分钟版本的任务。' }
      ]
    },
    {
      id: 'mem-topic-sleep',
      kind: 'video',
      title: '睡眠修复课 · 5 段高光',
      sourceMedia: '睡眠修复课.mp4',
      runId: 'DEMO-run-sleep',
      createdAt: '2026-10-11 19:40',
      clipCount: 2,
      mediaPresent: false,                 // 演示「原媒体丢失」：文字仍在，媒体不可播
      clips: [
        { id: 's1', index: 1, timecode: '08:15 — 08:39', startSec: 495, endSec: 519, first: 33, last: 35, quote: '睡前一小时调暗灯光，体温下降才是入睡信号，不是困意。' },
        { id: 's2', index: 2, timecode: '17:02 — 17:31', startSec: 1022, endSec: 1051, first: 71, last: 74, quote: '周末补觉别超过一小时，生物钟比你更记仇。' }
      ]
    },
    {
      id: 'mem-topic-focus',
      kind: 'topic',                       // 用户主动加入播报的主题/文稿/音频
      title: '我提交的播报主题：深度工作的四个前提',
      runId: 'DEMO-run-focus',
      createdAt: '2026-11-24 22:15',
      status: 'audio_ready',
      script: '主题来自素材库《深度工作课》。四个前提：固定时段、物理隔离、任务拆到可开始、允许无聊。建议配 6-8 分钟口播，主持人开场用「你有多久没有连续专注一小时？」。',
      audioVersion: { id: 'v1', label: '播报音频 · 11-24', ready: true, durationLabel: '07:12' }
    }
  ]
};
