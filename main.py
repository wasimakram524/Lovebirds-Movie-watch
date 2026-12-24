import json, time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

app = FastAPI()
rooms = {}  # kept in memory only; cleared when the server restarts

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Watch Together</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#111;color:#eee;font:16px system-ui,sans-serif;max-width:720px;margin:auto;height:100dvh;display:flex;flex-direction:column}
input,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #444;background:#1c1c1c;color:#eee;min-width:0}
button{background:#e5484d;border:0;font-weight:600}
.row{display:flex;gap:6px;padding:6px}.row input{flex:1}
#yt{width:100%;height:100%}[hidden]{display:none!important}#video{aspect-ratio:16/9;width:100%;background:#000;flex:none}#video iframe,#local{width:100%;height:100%}
#log{flex:1;overflow-y:auto;padding:6px 10px;min-height:0}#log p{margin:4px 0;overflow-wrap:anywhere}
#join{position:fixed;inset:0;background:#111;display:flex;flex-direction:column;justify-content:center;gap:10px;padding:30px;z-index:5}
#status{padding:0 10px;font-size:13px;color:#999}
</style></head><body>
<div id="join"><h2>Watch Together</h2><input id="name" placeholder="Your name" maxlength="20"><button id="go">Join room</button></div>
<div id="video"><div id="yt"><div id="player"></div></div><video id="local" controls playsinline hidden></video></div>
<div class="row"><input id="url" placeholder="Paste YouTube link"><button id="load">Play</button><button id="share">Invite</button></div>
<div class="row"><label for="file">Phone video:</label><input id="file" type="file" accept="video/*"></div>
<div id="status">Connecting...</div>
<div id="log"></div>
<form class="row" id="chat"><input id="msg" placeholder="Message" maxlength="500" autocomplete="off"><button>Send</button></form>
<script>
const $=id=>document.getElementById(id);
let room=new URLSearchParams(location.search).get('room');
if(!room){room=Array.from(crypto.getRandomValues(new Uint8Array(8)),b=>b.toString(16).padStart(2,'0')).join('');history.replaceState(null,'','?room='+room)}
let ws,player,ready=false,name='',shared={video:null,playing:false,pos:0},at=Date.now(),quiet=0,lastT=0,lastTick=Date.now();
const now=()=>shared.pos+(shared.playing?(Date.now()-at)/1000:0);
const send=o=>{if(ws&&ws.readyState===1)ws.send(JSON.stringify(o))};
function line(who,text){const p=document.createElement('p'),b=document.createElement('b');b.textContent=who+': ';p.append(b,text);$('log').append(p);$('log').scrollTop=1e9}
const local=()=>$('local');
let myFile=null,asked='';
const isFile=()=>!!shared.video&&shared.video.startsWith('file:');
function show(file){$('yt').hidden=file;local().hidden=!file;if(file){if(ready)player.pauseVideo()}else local().pause()}
function apply(){
 if(!shared.video)return;
 quiet=Date.now()+1500;const t=now();lastT=t;lastTick=Date.now();
 show(isFile());
 if(isFile()){
  const want=shared.video.slice(5);
  if(myFile!==want){local().pause();if(asked!==want){asked=want;line('App','Choose your copy of: '+want)}return}
  if(Math.abs(local().currentTime-t)>1)local().currentTime=t;
  if(shared.playing)local().play().catch(()=>line('App','Tap play on the video.'));else local().pause();
  return}
 if(!ready)return;
 if(player.getVideoData().video_id!==shared.video){
  player[shared.playing?'loadVideoById':'cueVideoById']({videoId:shared.video,startSeconds:t});return}
 if(Math.abs(player.getCurrentTime()-t)>1)player.seekTo(t,true);
 shared.playing?player.playVideo():player.pauseVideo();
}
function connect(){
 ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/'+room);
 ws.onopen=()=>{$('log').textContent='';send({type:'hello',name})};
 ws.onmessage=e=>{const m=JSON.parse(e.data);
  if(m.type==='chat')line(m.name,m.text);
  else if(m.type==='full'){ws.onclose=null;$('status').textContent='This room already has two people.'}
  else if(m.type==='people')$('status').textContent=m.count>1?m.count+' people in the room':'Waiting for your partner. Tap Invite.';
  else if(m.type==='state'){shared=m;at=Date.now();apply()}};
 ws.onclose=()=>{$('status').textContent='Reconnecting...';setTimeout(connect,2000)};
}
function control(playing,pos){shared={...shared,playing,pos};at=Date.now();send({type:'control',playing,pos})}
function changed(){
 setTimeout(()=>{
  if(Date.now()<quiet||!shared.video||isFile()||player.getVideoData().video_id!==shared.video)return;
  const s=player.getPlayerState(),t=player.getCurrentTime();
  if(s===2&&shared.playing)control(false,t);
  else if(s===1&&!shared.playing)control(true,t);
  else if(s===1&&Math.abs(t-now())>2){quiet=Date.now()+1500;player.seekTo(now(),true)}
 },300);
}
setInterval(()=>{
 if(!ready||!shared.video||isFile())return;
 const t=player.getCurrentTime(),d=(Date.now()-lastTick)/1000,s=player.getPlayerState();
 const expected=lastT+(s===1?d:0);
 if(Date.now()>quiet&&(s===1||s===2)&&Math.abs(t-expected)>2.5)control(s===1,t);
 lastT=t;lastTick=Date.now();
},1000);
const mine=()=>isFile()&&myFile===shared.video.slice(5)&&Date.now()>quiet;
local().onplay=()=>{if(mine()&&!shared.playing)control(true,local().currentTime)};
local().onpause=()=>{if(mine()&&shared.playing&&!local().ended)control(false,local().currentTime)};
local().onseeked=()=>{if(mine()&&Math.abs(local().currentTime-now())>1.5)control(shared.playing,local().currentTime)};
local().onloadedmetadata=()=>apply();
local().onerror=()=>line('App','This phone cannot play that file. Try an MP4.');
$('file').onchange=()=>{const f=$('file').files[0];if(!f)return;const n=f.name.slice(0,150);
 myFile=n;quiet=Date.now()+1500;show(true);local().src=URL.createObjectURL(f);
 if(shared.video!=='file:'+n)send({type:'load',video:'file:'+n,paused:true})};
setInterval(()=>send({type:'ping'}),240000);
window.onYouTubeIframeAPIReady=()=>{player=new YT.Player('player',{playerVars:{playsinline:1,rel:0},events:{
 onReady:()=>{ready=true;apply()},onStateChange:changed,
 onError:()=>line('App','This video cannot be played here. Try another link.')}})};
$('go').onclick=()=>{name=$('name').value.trim()||'Guest';$('join').style.display='none';connect();
 const s=document.createElement('script');s.src='https://www.youtube.com/iframe_api';document.body.append(s)};
$('load').onclick=()=>{const m=$('url').value.match(/(?:youtu\.be\/|[?&]v=|shorts\/|live\/|embed\/)([\w-]{11})/);
 if(!m)return line('App','Paste a full YouTube link.');send({type:'load',video:m[1]});$('url').value=''};
$('share').onclick=async()=>{try{if(navigator.share)await navigator.share({url:location.href});else{await navigator.clipboard.writeText(location.href);line('App','Link copied.')}}catch(e){}};
$('chat').onsubmit=e=>{e.preventDefault();const t=$('msg').value.trim();if(t){send({type:'chat',text:t});$('msg').value=''}};
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


def snapshot(r):
    pos = r["pos"] + (time.time() - r["at"] if r["playing"] else 0)
    return {"type": "state", "video": r["video"], "playing": r["playing"], "pos": pos}


async def broadcast(r, msg, skip=None):
    for client in list(r["clients"]):
        if client is not skip:
            try:
                await client.send_json(msg)
            except Exception:
                r["clients"].discard(client)


@app.websocket("/ws/{room}")
async def socket(ws: WebSocket, room: str):
    await ws.accept()
    if len(rooms.get(room, {}).get("clients", ())) >= 2:
        await ws.send_json({"type": "full"})
        await ws.close()
        return
    r = rooms.setdefault(room, {"clients": set(), "video": None, "playing": False,
                                "pos": 0.0, "at": time.time(), "chat": []})
    r["clients"].add(ws)
    name = "Guest"
    try:
        while True:
            m = json.loads(await ws.receive_text())
            kind = m.get("type")
            if kind == "hello":
                name = str(m.get("name") or "Guest")[:20]
                for old in r["chat"]:
                    await ws.send_json(old)
                await ws.send_json(snapshot(r))
                await broadcast(r, {"type": "people", "count": len(r["clients"])})
            elif kind == "load":
                r.update(video=str(m.get("video"))[:160], playing=not m.get("paused"), pos=0.0, at=time.time())
                await broadcast(r, snapshot(r))
            elif kind == "control":
                r.update(playing=bool(m.get("playing")), pos=float(m.get("pos") or 0), at=time.time())
                await broadcast(r, snapshot(r), skip=ws)
            elif kind == "chat":
                msg = {"type": "chat", "name": name, "text": str(m.get("text", ""))[:500]}
                r["chat"] = (r["chat"] + [msg])[-50:]
                await broadcast(r, msg)
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        r["clients"].discard(ws)
        await broadcast(r, {"type": "people", "count": len(r["clients"])})
