// Resolve the pinned loader's three requests in memory; never fall back to the network.
self.fetch = async url => {
  const name = String(url).split('/').pop();
  if (!Object.hasOwn(assets,name)) throw Error('Missing offline asset: '+name);
  const raw = atob(assets[name]), bytes = new Uint8Array(raw.length);
  for(let i=0;i<raw.length;i++) bytes[i]=raw.charCodeAt(i);
  return new Response(bytes,{headers:{'Content-Type':name.endsWith('wasm')?'application/wasm':'application/octet-stream'}});
};
self.emit = text => postMessage({text});
self.paint = (width,height,rgb) => {
  const pixels = new Uint8ClampedArray(width*height*4);
  for(let i=0,j=0;i<rgb.length;){
    pixels[j++]=rgb[i++]; pixels[j++]=rgb[i++]; pixels[j++]=rgb[i++]; pixels[j++]=255;
  }
  postMessage({width,height,pixels},[pixels.buffer]);
};
let advance;
self.pauseAt = (line,values) => new Promise(resolve=>{advance=resolve;postMessage({line,values})});
let resume, notes=0, since=0;
self.frameInput = () => new Promise(resolve=>{resume=resolve;postMessage({frame:true})});
self.tone = (frequency,seconds)=>{
  const now=performance.now();
  if(now-since>1000){since=now;notes=0}
  if(++notes<=48 && frequency>0 && seconds>0)postMessage({frequency,seconds});
};
self.onmessage = async ({data}) => {
  if('step' in data){const next=advance;advance=null;next?.(data.step);return}
  self.stepping=!!data.stepping;
  if(data.input){const next=resume;resume=null;next?.(data.input);return}
  try {
    const py = await loadPyodide({indexURL:'https://offline.invalid/'});
    py.FS.mkdir('fairbear');
    for (const [name,src] of Object.entries(files)) py.FS.writeFile('fairbear/'+name,src);
    py.globals.set('source',data.code);
    py.globals.set('answers',data.answers);
    postMessage({status:'Running'});
    postMessage({end:await py.runPythonAsync(bridge+'\nawait main()')});
  } catch(e) {postMessage({text:String(e).slice(-2500),end:'Error'});}
};