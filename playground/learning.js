const step=$('step'),trace=$('trace'),panel=$('panel'),link=$('link'),notice=$('notice');
const publicURL='https://jacoding1.github.io/fairbear-lang/';
const maxFragment=16000;
function hideLink(){panel.hidden=true;link.value='';$('copy').textContent='Copy link'}
code.addEventListener('input',hideLink);
sample.addEventListener('change',()=>{hideLink();notice.textContent='';trace.hidden=true;out.textContent='';state.textContent='Ready';$('guide').textContent='';canvas.hidden=true;$('hint').hidden=false;$('size').textContent=''});
$('closeLink').onclick=hideLink;
$('share').onclick=()=>{
 hideLink();
 if(!code.value.trim()){notice.textContent='Write a program first.';return}
 const encoded=encodeURIComponent(code.value);
 if(encoded.length>maxFragment){notice.textContent='Code too long for a link. Share a shorter example.';return}
 notice.textContent='';link.value=publicURL+'#code='+encoded;
 panel.hidden=false;link.select();
};
$('copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(link.value);$('copy').textContent='Copied'}
 catch{link.select();notice.textContent='Press Ctrl+C or ⌘+C to copy the selected link.'}
};
// Only load a fragment on page load. Never auto-run, insert HTML or include ask answers.
if(location.hash.startsWith('#code=')){
 try{
  const raw=location.hash.slice(6);
  if(raw.length>maxFragment)throw Error();
  const text=decodeURIComponent(raw);
  if(!text.trim()||text.includes('\0'))throw Error();
  samples['Shared program']=text;
  sample.add(new Option('Shared program','Shared program',true,true));
  code.value=text;$('answers').value='';
  notice.textContent='Shared program · Read the code before you run it. Nothing has run yet.';
 }catch{notice.textContent='Invalid or too long share link. Showing the starter example instead.'}
}
let paused=false,lines=[];
function beginSteps(enabled){
 paused=false;step.disabled=true;code.readOnly=enabled;
 trace.hidden=true;trace.textContent='';lines=enabled?code.value.split('\n'):[];
 if(enabled)$('guide').textContent='';
 if(sample.value==='Shared program')notice.textContent='';
}
function pauseStep({line,values}){
 clearTimeout(timer);paused=true;step.disabled=run.disabled=false;
 run.textContent='Continue';step.textContent='Next';state.textContent='Paused';
 trace.textContent=`Line ${line}: ${(lines[line-1]||'').trim()}\n${values||'No variables yet.'}`;
 trace.hidden=false;trace.scrollTop=0;
 const first=lines.slice(0,line-1).reduce((i,s)=>i+s.length+1,0);
 code.setSelectionRange(first,first+(lines[line-1]||'').length);
 code.scrollTop=Math.max(0,(line-3)*parseFloat(getComputedStyle(code).lineHeight));
}
function resetSteps(){
 paused=false;step.disabled=false;step.textContent='Step';run.textContent='▶ Run';code.readOnly=false;
 trace.hidden=true;trace.textContent='';lines=[];
}
function advance(once){
 if(!active){start(once);return}
 if(!paused)return;
 paused=false;step.disabled=run.disabled=true;state.textContent='Running';
 trace.hidden=true;timer=setTimeout(()=>finish('Timed out'),30000);
 active.postMessage({step:once});
}
step.onclick=()=>advance(true);
run.onclick=()=>advance(false);