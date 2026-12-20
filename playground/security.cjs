const {chromium}=require('playwright'), assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch();
 try{
  const base=process.argv[2]||pathToFileURL(__dirname+'/index.html').href;
  const p=await browser.newPage({offline:base.startsWith('file:')});
  p.setDefaultTimeout(12000);
  const requests=[],errors=[];
  p.on('request',r=>{if(/^https?:/.test(r.url())&&r.url()!==base)requests.push(r.url())});
  p.on('pageerror',e=>errors.push(e.message));
  await p.goto(base);
  assert(await p.locator('#share').count(),'Share button missing');
  const source='let n = 1\nincrease n by 2\nprint n, "🐻"\n# </script><img src=x onerror=alert(1)>';
  await p.fill('#code',source);await p.fill('#answers','PRIVATE');await p.click('#share');
  const link=await p.inputValue('#link');assert(link.startsWith('https://jacoding1.github.io/fairbear-lang/#code='));
  assert(!decodeURIComponent(link).includes('PRIVATE'));
  async function open(hash){await p.goto('about:blank');await p.goto(base+hash)}
  await open(new URL(link).hash);
  assert.equal(await p.inputValue('#code'),source);assert.equal(await p.inputValue('#answers'),'');
  assert.equal(await p.locator('img').count(),0);assert.equal(p.workers().length,0);
  await p.click('#step');
  async function paused(line,part){await p.waitForFunction(([line,part])=>document.querySelector('#trace').textContent.includes('Line '+line+':')&&document.querySelector('#trace').textContent.includes(part)&&!document.querySelector('#step').disabled,[line,part]);}
  await paused(1,'let n');await p.click('#step');await paused(2,'n = 1');await p.click('#step');await paused(3,'n = 3');await p.click('#run');await p.waitForSelector('#stop:disabled');assert.equal(await p.innerText('#console'),'3 🐻\n');
  await p.click('#step');await paused(1,'let n');await p.click('#stop');assert.equal(p.workers().length,0);
  for(const hash of ['#code=%GG','#code='+'x'.repeat(18000)]){
   await open(hash);assert.match(await p.innerText('#notice'),/invalid|too long/i);assert.equal(p.workers().length,0);
  }
  await open('#code='+encodeURIComponent('print "</script><img src=x>"'));
  await p.click('#run');await p.waitForSelector('#stop:disabled');assert.equal(await p.locator('img').count(),0);
  assert.match(await p.innerText('#console'),/<img src=x>/);
  for(const [src,why] of [['print read_file("notes.txt")','disabled'],['write_file("notes.txt", "Hello")','disabled'],['use "other"','one file'],['repeat forever:\n    print 1','limit reached']]){
   await p.fill('#code',src);await p.click('#run');await p.waitForSelector('#stop:disabled');assert((await p.innerText('#console')).includes(why),why);
  }
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  console.log('PASS: sharing, input privacy, no auto-run, inert HTML, invalid links, stepping, stop, file/module restrictions, console limits and no unexpected requests');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
