const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch();
 try {
 const page=await browser.newPage({offline:true,hasTouch:true,viewport:{width:1200,height:830}});
 page.setDefaultTimeout(10000);
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
 await page.addInitScript(()=>{
  window.tones=[];
  const orig=OscillatorNode.prototype.start;
  OscillatorNode.prototype.start=function(...args){tones.push(this.frequency.value);return orig.apply(this,args)};
 });
 await page.goto(pathToFileURL(__dirname+'/index.html').href);
 const run=async name=>{
  assert((await page.locator('option').allTextContents()).includes(name),name);
  await page.selectOption('#sample',name);await page.click('#run');
  await page.waitForSelector('canvas:visible, #status.bad');
  assert.equal(await page.innerText('#status'),'Running',await page.innerText('#console'));
 };
 const stop=()=>page.click('#stop');
 const point=([x,y])=>{const c=document.querySelector('canvas'),b=c.getBoundingClientRect(),s=Math.min(b.width/c.width,b.height/c.height);return [b.x+b.width/2+(x-c.width/2)*s,b.y+b.height/2+(y-c.height/2)*s]};
 const pixel=(x,y,color)=>page.waitForFunction(([x,y,color])=>{const c=document.querySelector('canvas');return [...c.getContext('2d').getImageData(x,y,1,1).data].slice(0,3).join()==color},[x,y,color]);
 await run('Bear Piano');
 await page.keyboard.down('a');await pixel(40,175,'255,193,7');
 await page.waitForFunction(()=>tones.length===1);assert(Math.abs(await page.evaluate(()=>tones[0])-261.63)<.1);
 await page.keyboard.up('a');await pixel(40,175,'255,255,255');
 await page.mouse.click(...await page.evaluate(point,[440,175]));await page.waitForFunction(()=>tones.includes(440));
 await page.click('#mute');await page.mouse.move(...await page.evaluate(point,[200,175]));await page.mouse.down();await pixel(200,175,'255,193,7');await page.mouse.up();
 assert.equal(await page.evaluate(()=>tones.length),2);await page.click('#mute');await stop();console.log('Keyboard, clicks, note pitches and mute passed');
 await run('Bear Paint');await page.mouse.click(...await page.evaluate(point,[400,280]));await pixel(400,280,'0,0,0');await page.keyboard.press('c');await pixel(400,280,'255,255,255');await stop();console.log('Paint and clear passed');
 await run('Catch the Stars');await page.keyboard.down('ArrowRight');await pixel(475,555,'121,85,72');await page.keyboard.up('ArrowRight');await stop();console.log('Basket moved');
 await page.setViewportSize({width:375,height:812});await run('Bear Piano');await page.locator('canvas').scrollIntoViewIfNeeded();await page.touchscreen.tap(...await page.evaluate(point,[600,175]));await page.waitForFunction(()=>tones.some(x=>x>520));assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await stop();console.log('Touch passed');
 await run('Catch the Stars');
 const right=page.locator('[data-key=right]');await right.scrollIntoViewIfNeeded();
 const rect=await right.boundingBox();const session=await page.context().newCDPSession(page);
 await session.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:rect.x+10,y:rect.y+10}]});
 await pixel(475,555,'121,85,72');await session.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await stop();
 const game=await page.inputValue('#code');
 // Start just above the basket, then force a miss on the next frame.
 const fixture=game.replaceAll('random number from 40 to 760','40').replace('let star_x = 40','let star_x = 400').replace('let star_y = 0','let star_y = 519').replace('let lives = 3','let lives = 1').replace('increase speed by 1','increase speed by 1\n        set star_y to 600').replace('set lives to 3','set lives to 3\n            print "Restarted"');
 await page.fill('#code',fixture);await page.evaluate(()=>tones.length=0);await page.click('#run');
 await page.waitForFunction(()=>tones.length===2);assert(await page.evaluate(()=>Math.abs(tones[0]-659.25)<.1&&tones[1]===150));
 await page.locator('[data-key=space]').tap();await page.waitForFunction(()=>document.querySelector('#console').textContent.includes('Restarted'));await stop();console.log('Touch controls, catch, loss and restart passed');
 await page.fill('#code','function pause() -> Number:\n    wait(0.3)\n    return 5\n\nlet start = timer()\nprint "answer {pause()}"\nprint timer() - start\nbeep(300, 0.1)');await page.click('#run');await page.waitForSelector('#run:enabled');const text=await page.innerText('#console');assert.match(text,/answer 5/);assert(Number(text.split('\n')[1])>=.28);assert(await page.evaluate(()=>tones.includes(300)));assert.deepEqual(errors,[]);console.log('Nested waits, beep and offline checks passed');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});