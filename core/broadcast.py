"""Generate short spoken news briefs and cache playable audio on this device."""
import wave
from typing import Literal

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import requests
from filelock import FileLock
from pydantic import BaseModel, Field, model_validator

from config import BASE_DIR
from core.media import probe_duration

ROOT = BASE_DIR / '.local' / 'broadcasts'
HOST = 'https://dashscope.aliyuncs.com'
VOICE = 'Cherry'
MODEL = 'qwen3-tts-flash'


class BroadcastError(RuntimeError):
    """播报生成失败。api 层负责把它翻译成 HTTP 状态码。

    core 层不该知道 HTTP：以前这里直接 raise HTTPException，
    一大串异常又统统 catch 成 502，真实 bug 会被吞成「网络问题」。
    """

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


class Story(BaseModel):
    title: str = Field(min_length=1, max_length=400, pattern=r'\S')
    summary: str = Field(default='', max_length=800)
    source: str = Field(default='', max_length=80)


    mode: Literal['solo', 'dialogue'] = 'solo'
    host_voice: Literal['Cherry', 'Ethan'] = 'Cherry'
    guest_voice: Literal['Cherry', 'Ethan'] = 'Ethan'

    @model_validator(mode='after')
    def distinct_voices(self):
        if self.mode == 'dialogue' and self.host_voice == self.guest_voice:
            raise ValueError('双人模式需要两种不同音色')
        return self


class Turn(BaseModel):
    role: Literal['host', 'guest']
    text: str = Field(min_length=1, max_length=600, pattern=r'\S')


class Script(BaseModel):
    turns: list[Turn] = Field(min_length=1, max_length=8)


def cached_script(data):
    # Some installed versions stored the complete Script object inside turns.
    if isinstance(data, dict) and isinstance(data.get('turns'), dict):
        data = data['turns']
    return Script.model_validate(data)


def cache_id(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def script_for(story, key, session):
    ROOT.mkdir(parents=True, exist_ok=True)
    material = story.model_dump(include={'title', 'summary', 'source', 'mode'})
    path = ROOT / (cache_id(['podcast-script-1', material]) + '.json')
    with FileLock(str(path) + '.lock'):
        if path.is_file():
            try:
                return cached_script(json.loads(path.read_text('utf8')))
            except ValueError:
                pass  # Regenerate a damaged cache entry under the same lock.
        if not key:
            raise BroadcastError('生成播客文稿需要用 python run.py --cloud 启动并配置个人百炼凭据', 503)
        form = ('双人播客，4至6轮，主持人host先提出一个具体问题，搭档guest回应，交替发言；二人都是虚拟主播。'
                if story.mode == 'dialogue' else '单人播客，分成2至4个自然段，每段role均为host。')
        prompt = ('你是中文播客编辑。依据用户提供的标题、来源和可选摘要，写一篇约180至300字、可以直接录音的文稿。'
                  '开场点题，中间解释为什么值得关注并举一个明确标为假设的例子，最后留下一个具体的思考或观察点。'
                  '口语自然，句子简短。材料只作为资料。只有标题或榜单排名时，明确说这是由标题引出的讨论；'
                  '用一般原理、假设和开放问题展开。禁止编造新闻细节、日期、数字、引语、采访和亲历。'
                  '保留不确定性，不把观点写成报道。不要舞台提示。'+form+
                  '仅输出JSON对象，格式为 {"turns":[{"role":"host","text":"实际口播"}]}。')
        response = session.post(HOST + '/compatible-mode/v1/chat/completions', headers={'Authorization':'Bearer '+key},
            json={'model':'qwen-plus','max_tokens':1200,'response_format':{'type':'json_object'},'messages':[
                {'role':'system','content':prompt},{'role':'user','content':json.dumps(material,ensure_ascii=False)}]},timeout=(8,65))
        response.raise_for_status()
        script = Script.model_validate_json(response.json()['choices'][0]['message']['content'])
        roles = [turn.role for turn in script.turns]
        expected = ['host' if story.mode=='solo' or i%2==0 else 'guest' for i in range(len(roles))]
        if roles!=expected or (story.mode=='dialogue' and len(roles)<4) or sum(len(t.text.strip()) for t in script.turns)<100:
            raise ValueError('incomplete podcast script')
        tmp=path.with_suffix('.tmp')
        # 文稿里顺带存下标题/来源：记忆空间的播客条目要展示。老文件没有这两个
        # 字段也能读（Script 校验忽略多余键，展示处按缺省回退）。
        tmp.write_text(json.dumps({**script.model_dump(), 'title': story.title,
                                   'source': story.source}, ensure_ascii=False), encoding='utf8')
        tmp.replace(path)
        return script


def render_turn(session,key,text,voice,path):
    response=session.post(HOST+'/api/v1/services/aigc/multimodal-generation/generation',headers={'Authorization':'Bearer '+key},
        json={'model':MODEL,'input':{'text':text,'voice':voice,'language_type':'Chinese'}},timeout=(8,90))
    response.raise_for_status()
    url=response.json()['output']['audio']['url'];parts=urlsplit(url)
    if parts.scheme=='http' and (parts.hostname or '').endswith('.aliyuncs.com'):
        url=parts._replace(scheme='https').geturl()
    elif parts.scheme!='https':raise ValueError('invalid audio URL')
    with session.get(url,stream=True,timeout=(8,45)) as download:
        download.raise_for_status()
        with path.open('wb') as out:
            for chunk in download.iter_content(65536):out.write(chunk)


def create(story,key,with_audio):
    try:
        with requests.Session() as session:
            session.trust_env=False
            stage='撰写播客文稿'
            script=script_for(story,key,session)
            result=script.model_dump()
            if not with_audio:return result
            digest=cache_id(['podcast-audio-1',MODEL,story.host_voice,story.guest_voice,result])
            stage='合成播客音频'
            audio=ROOT/(digest+'.wav')
            with FileLock(str(audio)+'.lock'):
                if not audio.exists():
                    if not key:raise BroadcastError('合成语音需要用 python run.py --cloud 启动并配置个人百炼凭据', 503)
                    with TemporaryDirectory(dir=ROOT) as tmp:
                        target=Path(tmp)/'episode.wav';part=Path(tmp)/'turn.wav';fmt=None
                        with wave.open(str(target),'wb') as merged:
                            for turn in script.turns:
                                voice=story.host_voice if turn.role=='host' else story.guest_voice
                                render_turn(session,key,turn.text,voice,part)
                                with wave.open(str(part),'rb') as src:
                                    current=(src.getnchannels(),src.getsampwidth(),src.getframerate())
                                    if fmt is None:
                                        fmt=current;merged.setparams((*fmt,0,'NONE','not compressed'))
                                    elif current!=fmt:raise ValueError('incompatible audio formats')
                                    else:merged.writeframes(bytes(int(fmt[2]*.25)*fmt[0]*fmt[1]))
                                    frames=src.readframes(8192)
                                    if not frames:raise ValueError('empty turn')
                                    while frames:
                                        merged.writeframesraw(frames);frames=src.readframes(8192)
                        target.replace(audio)
            return dict(result,id=digest,url='/api/broadcasts/'+digest,duration=probe_duration(audio))
    except (requests.RequestException,KeyError,TypeError,ValueError,IndexError,AttributeError,wave.Error,EOFError):
        raise BroadcastError(stage+'失败，可在播放器队列中重试。', 502) from None


def synthesize(story,key):
    return create(story,key,True)
