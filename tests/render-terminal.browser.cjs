const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const folder=process.env.COMPILER_PREVIEW_DIR,assets=path.join(process.cwd(),'online-oracle-compiler');
(async()=>{
 const sessions=new Map();let counter=0,starts=0,inputs=0,stops=0,ready=true,delayStart=false;
 const snapshot=(run,after=0)=>({sessionId:run.id,state:run.state,status:run.status||'',reason:run.reason||'',terminal:run.output.slice(after),cursor:run.output.length,backend:'render'});
 const server=http.createServer(async(req,res)=>{
  const route=new URL(req.url,'http://localhost').pathname;
  if(['/api/compiler/native/status','/api/compiler/sandbox/status'].includes(route)){res.setHeader('Content-Type','application/json');res.end(JSON.stringify({ready,message:ready?'Render sandbox ready.':'Render configuration required.',toolchains:{C:'GCC',CPP:'G++',PYTHON:'CPython'}}));return;}
  if(route==='/api/compiler/native/debug/status'){res.setHeader('Content-Type','application/json');res.end(JSON.stringify({ready:false,message:'GDB unavailable.'}));return;}
  if(route==='/api/compiler/sandbox/terminal'){
   let body='';for await(const chunk of req)body+=chunk;const data=JSON.parse(body);let run;
   if(data.action==='start'){
    starts++;assert.ok(['C','CPP','PYTHON'].includes(data.language));assert.ok(data.files.length);assert.ok(req.headers['x-csrftoken']);
    run={id:'run-'+(++counter),state:'starting',output:'',ticks:0};sessions.set(run.id,run);
   }else run=sessions.get(data.sessionId);
   assert.ok(run,'owned run must exist');
   if(data.action==='status'&&run.state!=='ended'){
    run.ticks++;run.state=run.ticks===1?'compiling':'running';if(run.ticks===2)run.output+='Value: ';
   }
   if(data.action==='input'){inputs++;assert.equal(run.state,'running');run.output+='Received: '+data.text;run.state='ended';run.status='success';run.reason='Program finished.';}
   if(data.action==='eof'){run.output+='EOF received';run.state='ended';run.status='success';}
   if(data.action==='stop'){stops++;run.state='ended';run.status='stopped';run.reason='Stopped by user.';}
   if(data.action==='input')await new Promise(resolve=>setTimeout(resolve,350));
   if(data.action==='start'&&delayStart)await new Promise(resolve=>setTimeout(resolve,500));
   res.setHeader('Content-Type','application/json');res.end(JSON.stringify(snapshot(run,data.after||0)));return;
  }
  let file;
  if(['/C','/CPP','/python'].includes(route))file=path.join(folder,route.slice(1)+'.html');
  else if(route.startsWith('/portal/assets/'))file=path.join(assets,route.slice(15).replace(/^fingerprinted\/[a-f0-9]+\//,''));
  else if(route.startsWith('/portal/vendor/'))file=path.join(assets,'vendor',route.slice('/portal/vendor/'.length));
  if(!file||!fs.existsSync(file)){res.writeHead(404);res.end('{}');return;}
  res.setHeader('Content-Type',({'.js':'application/javascript','.css':'text/css','.html':'text/html'})[path.extname(file)]||'application/octet-stream');res.end(fs.readFileSync(file));
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true,chromiumSandbox:true});
 try{
  for(const language of ['C','CPP','python'])for(const theme of ['light','dark']){
   const page=await browser.newPage({viewport:{width:1440,height:1000}});
   await page.addInitScript(()=>{window.compilerWorkers=0;const Original=window.Worker;window.Worker=function(url,...args){if(/(?:native-wasm-worker|python-worker)/.test(String(url)))window.compilerWorkers++;return new Original(url,...args);};window.Worker.prototype=Original.prototype;});
   await page.goto(`http://127.0.0.1:${server.address().port}/${language}`);
   assert.equal(await page.locator('#nativeExecutionTarget').inputValue(),'browser');
   await page.selectOption('#nativeExecutionTarget','server');
   const python=language==='python',run='#'+(python?'pythonRun':'nativeRun'),stop='#'+(python?'pythonStop':'nativeLiveStop'),eof='#'+(python?'pythonEOF':'nativeLiveEOF');
   await page.waitForFunction(run=>document.querySelector('.native-compiler')?.renderTerminal&&document.querySelector('.native-compiler')?.nativeCompiler?.editor&&!document.querySelector(run).disabled,run);
   await page.evaluate(python=>{document.querySelector('.native-compiler').nativeCompiler.editor.setValue(python?'# sample comment\nname = 1\nfound = name + 2\nif found:\n print("Hello", found)':'// sample comment\nint main(void) {\n int name = 1;\n int found = name + 2;\n return found;\n}');},python);
   // Exercise the real UI in both directions; direct dataset changes miss toggle-order bugs.
   for(const selectedTheme of [theme,theme==='light'?'dark':'light',theme]){
    if(await page.evaluate(()=>document.documentElement.dataset.theme)!==selectedTheme)await page.locator('[data-theme-toggle]').click();
    await page.waitForFunction(expected=>document.documentElement.dataset.theme===expected,selectedTheme);
    await page.waitForFunction(()=>{const root=document.querySelector('.native-compiler'),style=getComputedStyle(root),terminal=root.nativeTerminal.instance.options.theme,editor=document.querySelector('.monaco-editor');return terminal.background===style.getPropertyValue('--surface').trim()&&terminal.foreground===style.getPropertyValue('--text').trim()&&getComputedStyle(editor).backgroundColor===style.backgroundColor;});
    const visibility=await page.evaluate(()=>{
     const root=document.querySelector('.native-compiler'),editor=document.querySelector('.monaco-editor');
     function rgb(value){const probe=document.createElement('span');probe.style.color=value;root.append(probe);const result=getComputedStyle(probe).color.match(/[\d.]+/g).slice(0,3).map(Number);probe.remove();return result;}
     function luminance(color){return rgb(color).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);}
     function contrast(a,b){const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);}
     const background=getComputedStyle(editor).backgroundColor;
     const tokens=[...editor.querySelectorAll('.view-line span')].filter(el=>el.children.length===0&&/name|found|[=+]/.test(el.textContent)).map(el=>({text:el.textContent,ratio:contrast(getComputedStyle(el).color,background),weight:getComputedStyle(el).fontWeight}));
     const terminal=root.nativeTerminal.instance.options.theme;
     return {tokens,terminal:contrast(terminal.foreground,terminal.background)};
    });
    assert.ok(visibility.tokens.some(t=>t.text.includes('name')),'Variable name rendered');
    assert.ok(visibility.tokens.some(t=>t.text.includes('found')),'Variable found rendered');
    assert.ok(visibility.tokens.some(t=>t.text.includes('=')),'Assignment operator rendered');
    for(const token of visibility.tokens)assert.ok(token.ratio>=4.5,`${language}/${selectedTheme} ${token.text}: contrast ${token.ratio.toFixed(2)}`);
    await page.waitForFunction(()=>{const el=document.querySelector('.code-reserved-keyword');return el&&Number(getComputedStyle(el).fontWeight)>=600;});
    const keyword=await page.locator('.code-reserved-keyword').first().evaluate(el=>({color:getComputedStyle(el).color,weight:Number(getComputedStyle(el).fontWeight)}));
    const identifier=await page.locator('.view-line span').filter({hasText:'name'}).last().evaluate(el=>getComputedStyle(el).color);
    assert.notEqual(keyword.color,identifier,`${language}/${selectedTheme} keyword differs from identifier`);
    assert.ok(keyword.weight>=600,'Reserved keywords are visibly heavier');
    for(const category of ['number','comment',...(python?['string']:[])]){const color=await page.locator('.code-syntax-'+category).first().evaluate(el=>getComputedStyle(el).color);assert.notEqual(color,identifier,`${language}/${selectedTheme} ${category} differs from identifier`);}
    assert.ok(visibility.terminal>=4.5,`${language}/${selectedTheme} terminal contrast`);
    console.log(`PASS visibility ${language}/${selectedTheme}: variables/operators >=4.5:1; terminal ${visibility.terminal.toFixed(1)}:1`);
   }

   await page.waitForFunction(()=>{const root=document.querySelector('.native-compiler'),style=getComputedStyle(root),terminal=root.nativeTerminal.instance.options.theme,editor=document.querySelector('.monaco-editor');return terminal.background===style.getPropertyValue('--surface').trim()&&terminal.foreground===style.getPropertyValue('--text').trim()&&getComputedStyle(editor).backgroundColor===style.backgroundColor;});
   assert.equal(await page.locator('#nativeExecutionTarget').inputValue(),'server');
   assert.equal(await page.evaluate(()=>crossOriginIsolated),false,'Cloud execution must not depend on SharedArrayBuffer isolation.');
   await page.click(run);await page.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent.startsWith('Running on Render'));
   await page.locator('.xterm-helper-textarea').pressSequentially('41');await page.locator('.xterm-helper-textarea').press('Enter');
   await page.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent==='Completed');
   const text=await page.evaluate(()=>document.querySelector('.native-compiler').nativeTerminal.text());assert.match(text,/Value: 41/);assert.match(text,/Received: 41/);assert.equal((text.match(/Received: 41/g)||[]).length,1,'Input/status overlap must not replay output.');
   assert.equal(await page.evaluate(()=>window.compilerWorkers),0,'Server Run must not start a browser compiler.');
   assert.equal(await page.evaluate(()=>document.querySelector('.native-compiler').nativeTerminal.instance.options.cursorBlink),false);
   await page.waitForFunction(()=>document.querySelector('.native-compiler').nativeTerminal.instance._core.coreService.isCursorHidden===true);
   await page.screenshot({path:path.join(folder,`render-terminal-${language}-${theme}.png`),fullPage:true});
   await page.setViewportSize({width:430,height:900});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);await page.setViewportSize({width:1440,height:1000});
   await page.click(run);await page.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent.startsWith('Running on Render'));await page.click(eof);await page.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent==='Completed');
   assert.match(await page.evaluate(()=>document.querySelector('.native-compiler').nativeTerminal.text()),/EOF received/);
   await page.click(run);await page.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent.startsWith('Running on Render'));await page.click(stop);await page.waitForFunction(()=>!document.querySelector('.native-compiler').renderTerminal.busy);assert.match(await page.locator('#nativeRunStatus').innerText(),/Stopped/);
   await page.close();
  }
  delayStart=true;
  const provisioning=await browser.newPage();await provisioning.goto(`http://127.0.0.1:${server.address().port}/python`);await provisioning.selectOption('#nativeExecutionTarget','server');await provisioning.waitForFunction(()=>document.querySelector('.native-compiler')?.renderTerminal&&!document.getElementById('pythonRun').disabled);await provisioning.click('#pythonRun');await provisioning.click('#pythonStop');await provisioning.waitForFunction(()=>!document.querySelector('.native-compiler').renderTerminal.busy);await provisioning.waitForTimeout(1000);assert.equal(sessions.get('run-'+counter).state,'ended');assert.equal(sessions.get('run-'+counter).status,'stopped');await provisioning.close();delayStart=false;
  ready=false;
  const unconfigured=await browser.newPage();await unconfigured.goto(`http://127.0.0.1:${server.address().port}/python`);assert.equal(await unconfigured.locator('#nativeExecutionTarget').inputValue(),'browser');assert.equal(await unconfigured.locator('#pythonRun').isEnabled(),true);await unconfigured.selectOption('#nativeExecutionTarget','server');await unconfigured.waitForFunction(()=>document.getElementById('nativeRunStatus').textContent.includes('configuration'));assert.equal(await unconfigured.locator('#pythonRun').isDisabled(),true);await unconfigured.close();
  assert.equal(inputs,6);assert.equal(stops,7);assert.equal(starts,19);
  console.log('PASS C/C++/Python cloud terminal: shared inline input/output, EOF, Stop, no browser compiler workers, cursor cleanup and light/dark layouts; unconfigured runner is clearly disabled.');
 }finally{await browser.close();server.close();}
})().catch(error=>{console.error(error);process.exit(1);});
