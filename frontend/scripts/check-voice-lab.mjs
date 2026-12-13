// Run with node frontend/scripts/check-voice-lab.mjs
import { readFileSync } from "node:fs";
const read = file => readFileSync(new URL("../public/"+file,import.meta.url),"utf8");
const clientSource=read("realtime-client.js");
const labSource=read("voice-lab.html").split("<script>")[1].split("</script>")[0];
const testBody=`let count=0;
function check(actual,expected){
  if(JSON.stringify(actual)!==JSON.stringify(expected)) throw Error(JSON.stringify({actual,expected}));
  count++;
}
check(score("Testing, ONE two","testing one"),[1,3]);
check(score("मैं ठीक हूँ","मैं ठीक हूँ"),[0,3]);
check(score("నా పేరు","నా ఊరు పేరు"),[1,2]);
check(score("two words",""),[2,2]);
check(score("abc","xyz"),[1,1]);
let rejected=false;
try{score("","");}catch{rejected=true;}
check(rejected,true);
check(quantile([],0.95),"—");
check(quantile([100,300,200,400],.5),"200 ms");
check(quantile(Array.from({length:20},(_,i)=>i+1),.95),"19 ms");
check(summary([]).rate,null);
for(const mode of [false,true]){
  const s=summary(cases.map(c=>replay(c,1800,mode)));
  check([s.misses,s.early,s.finalized],mode?[1,1,7]:[4,2,4]);
}
check(replay(cases[5],3500,true).status,"Complete");
check(replay(cases[1],1800,false).status,"Missed");
let clock=1000, snapshot, finish, stopped=0, started=0;
const performance={now:()=>clock};
const sessionStorage={setItem:(k,v)=>{snapshot=JSON.parse(v);}};
const client=new RealtimeInterviewClient();
const sent=[];
client._send=m=>sent.push(m);
client._ttsCtx={state:"running",currentTime:1,createBufferSource:()=>({
  connect(){},disconnect(){},stop(){stopped++},start(){started++}
}),decodeAudioData:()=>new Promise(resolve=>{finish=resolve})};
const receive=m=>client._handleIncomingMessage({data:JSON.stringify(m)});
client._voiceAt=100;
receive({type:"transcript",is_turn_final:true,text:"private answer"});
client._queueAudioBuffer({duration:1});
client._queueAudioBuffer({duration:1});
check(snapshot.latency,[900]);
check(JSON.stringify(snapshot).includes("private"),false);
client._scheduleTTSChunk(Uint8Array.from([82,73,70,70,0,0,0,0,87,65,86,69]).buffer);
client.bargeIn(904);
check(stopped,2);
check(sent.at(-1).stop_delay_ms,96);
check(snapshot.interruptions,[96]);
client.bargeIn();
check(snapshot.interruptions.length,1);
receive({type:"tts_audio_meta",generation_id:0});
client._handleIncomingMessage({data:new ArrayBuffer(8)});
check(client._blocked,true);
receive({type:"tts_audio_meta",generation_id:2});
check(client._blocked,false);
finish({duration:1});
await Promise.resolve();
check(started,2);
client._queueAudioBuffer({duration:1});
check(started,3);
return count;`;
const mocks="class EventTarget {dispatchEvent(){}} class Event {} class CustomEvent {}\n";
const run=new Function(mocks+"return (async()=>{"+clientSource+"\n"+labSource.split("const $=id=>")[0]+"\n"+testBody+"})();");
console.log(await run(),"voice checks passed");
