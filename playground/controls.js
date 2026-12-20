// Capture short taps between frames as well as held buttons.
const held=new Set(), taps=new Set(), mouse=[0,0,false];
let clicked=false, lastTick=0, pointer=null;
function resetInput(){held.clear();taps.clear();mouse[2]=clicked=false;pointer=null}
function press(key){held.add(key);taps.add(key)}
function keyName(e){return e.key===' '?'space':e.key.toLowerCase().replace(/^arrow/,'')}
document.addEventListener('keydown',e=>{
 if(!active||e.target!==canvas||e.ctrlKey||e.metaKey||e.altKey)return;
 const key=keyName(e);
 if(!/^([a-z0-9]|left|right|up|down|space|enter|shift|escape)$/.test(key))return;
 e.preventDefault();if(!e.repeat)press(key);
});
document.addEventListener('keyup',e=>held.delete(keyName(e)));
canvas.onblur=resetInput;
window.addEventListener('blur',()=>{resetInput();silence()});
document.addEventListener('visibilitychange',()=>{if(document.hidden){resetInput();silence()}});
function position(e){
 const b=canvas.getBoundingClientRect(),s=Math.min(b.width/canvas.width,b.height/canvas.height);
 const x=Math.floor((e.clientX-b.left-b.width/2)/s+canvas.width/2);
 const y=Math.floor((e.clientY-b.top-b.height/2)/s+canvas.height/2);
 mouse[0]=Math.min(canvas.width-1,Math.max(0,x));mouse[1]=Math.min(canvas.height-1,Math.max(0,y));
 return mouse[0]===x&&mouse[1]===y;
}
canvas.onpointerdown=e=>{
 if(!active||!e.isPrimary||e.button!==0||!position(e))return;
 canvas.focus({preventScroll:true});pointer=e.pointerId;canvas.setPointerCapture(pointer);
 mouse[2]=clicked=true;unlock();
};
canvas.onpointermove=e=>{if(e.isPrimary)position(e)};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>{
 if(pointer===e.pointerId){pointer=null;mouse[2]=false}
};
for(const button of $('pad').children){
 const key=button.dataset.key;
 button.onpointerdown=e=>{e.preventDefault();button.setPointerCapture(e.pointerId);press(key)};
 button.onpointerup=button.onpointercancel=button.onlostpointercapture=()=>held.delete(key);
 button.onclick=e=>{if(!e.detail)taps.add(key)};
}
function sendFrame(w,t){
 if(w!==active)return;
 if(t-lastTick<15){requestAnimationFrame(time=>sendFrame(w,time));return}
 lastTick=t;
 w.postMessage({input:{keys:[...held,...taps],mouse:[mouse[0],mouse[1],mouse[2]||clicked]}});
 taps.clear();clicked=false;
}

// A user gesture unlocks the audio device. Voices are short, bounded and disposable.
let audio,muted=false;
const voices=new Set(),mute=$('mute');
function unlock(){
 if(muted)return;
 try{
  audio??=new AudioContext();
  if(audio.state==='suspended')audio.resume().catch(()=>{});
 }catch{mute.textContent='No audio';mute.disabled=true}
}
function silence(){for(const voice of voices)voice.stop();voices.clear()}
mute.onclick=()=>{
 muted=!muted;mute.setAttribute('aria-pressed',String(muted));mute.textContent=muted?'Muted':'Sound on';
 if(muted)silence();else unlock();
 if(active&&!canvas.hidden)canvas.focus({preventScroll:true});
};
function play(hz,seconds){
 if(!audio||muted||document.hidden||voices.size>=8||!Number.isFinite(hz)||!Number.isFinite(seconds))return;
 const note=audio.createOscillator(),amp=audio.createGain(),t=audio.currentTime;
 const duration=Math.max(.01,Math.min(10,seconds));
 note.frequency.value=Math.min(16000,hz);
 amp.gain.setValueAtTime(0,t);
 amp.gain.linearRampToValueAtTime(.09,t+.004);
 amp.gain.linearRampToValueAtTime(0,t+duration);
 note.connect(amp).connect(audio.destination);voices.add(note);
 note.onended=()=>{voices.delete(note);note.disconnect();amp.disconnect()};
 note.start(t);note.stop(t+duration);
}
