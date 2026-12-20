const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch();
 try {
 const page=await browser.newPage({offline:true,viewport:{width:1200,height:760}});
 const requests=[],errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
 page.on('console',m=>console.log(m.text().slice(0,400)));
 await page.goto(pathToFileURL(__dirname+'/index.html').href);
 const output=()=>page.innerText('#console');
 async function run(source,status='Finished'){
  if(source)await page.fill('#code',source);
  await page.click('#run');
  await page.waitForSelector('#run:enabled');
  console.log(await page.innerText('#status'),(await output()).slice(0,800));
  assert.equal(await page.innerText('#status'),status);
 }
 await run();
 assert.match(await output(),/Fairbear/);
 await page.screenshot({path:'desktop.png'});
 const pixel=()=>page.evaluate(()=>[...document.querySelector('canvas').getContext('2d').getImageData(0,0,1,1).data]);
 assert.deepEqual(await pixel(),[146,214,189,255]);
 await page.selectOption('#sample','Times tables');await run();assert.match(await output(),/12 x 7 = 84/);
 await page.selectOption('#sample','Shopping list');await run();assert.match(await output(),/4. tea/);
 await run('constant N = 3\nprint N');assert.match(await output(),/3/);
 await run('constant xs = [1]\nadd 2 to xs','Error');assert.match(await output(),/is a constant/);
 await run('print missing','Error');assert.match(await output(),/missing/);
 await run('print read_file("test")','Error');assert.match(await output(),/disabled/);
 await run('use "secret"','Error');assert.match(await output(),/one file/);
 await page.fill('#code','window(20,20,"loop")\nwhile true:\n    background("red")\n    next_frame()');
 await page.click('#run');await page.waitForSelector('canvas:visible',{timeout:8000});
 assert.deepEqual(await pixel(),[229,57,53,255]);
 await page.click('#stop');assert.equal(await page.innerText('#status'),'Stopped');
 await run('print 6 * 7');assert.equal(await output(),'42\n');
 await page.setViewportSize({width:375,height:812});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.screenshot({path:'mobile.png',fullPage:true});
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
