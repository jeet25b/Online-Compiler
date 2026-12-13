/* Shared cloud terminal. Uses Render through authenticated server APIs only. */
(()=>{
'use strict';
const root=document.querySelector('.native-compiler');if(!root)return;
const $=id=>document.getElementById(id),python=root.dataset.language==='PYTHON';
const term=root.nativeTerminal,run=$(python?'pythonRun':'nativeRun'),stop=$(python?'pythonStop':'nativeLiveStop'),eof=$(python?'pythonEOF':'nativeLiveEOF'),target=$('nativeExecutionTarget'),status=$('nativeRunStatus');
if(!term||!run||!stop||!eof||!target)return;
const endpoint='/api/compiler/sandbox/terminal';
let id=null,cursor=0,busy=false,starting=false,generation=0,timer=null,line='',output='',chain=Promise.resolve(),ready=false;
const previousInput=term.inputHandler;
function cloudControls(){if(!selected())return;for(const name of ['nativeCheckCode','nativeAnalyzeCode','nativeDebugStart'])if($(name))$(name).disabled=true;if($('nativeToolchainInfo'))$('nativeToolchainInfo').textContent='Render sandbox: GCC/G++ compilers. Execution is isolated from this web service.';if($('nativeSanitizerInfo'))$('nativeSanitizerInfo').textContent='GDB and sanitizers are not enabled for the cloud runner.';}
const selected=()=>target.value==='server';
const csrf=()=>root.querySelector('[name=csrfmiddlewaretoken]')?.value||document.querySelector('[name=csrfmiddlewaretoken]')?.value||'';
function renderBusy(value){busy=value;root.nativeCompiler?.setLiveBusy?.(value);run.disabled=value||selected()&&!ready;stop.disabled=!value;eof.disabled=!value;target.disabled=value;root.setAttribute('aria-busy',String(value));cloudControls();}
function finish(message){clearTimeout(timer);id=null;starting=false;line='';term.finish();renderBusy(false);status.textContent=message;}
async function api(action,extra={}){
 const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify({action,sessionId:id,after:cursor,...extra})});
 const data=await response.json().catch(()=>({}));if(!response.ok)throw Error(data.error||'Cloud compiler request failed.');return data;
}
function display(data){
 if(data.sessionId)id=data.sessionId;if(data.cursor!==undefined)cursor=data.cursor;
 if(data.terminal){output+=data.terminal;term.write(data.terminal);if($('nativeStdout'))$('nativeStdout').textContent=output;}
 if(data.state==='ended'){
  term.write('\r\n'+(data.reason||'Program ended.')+'\r\n');
  root.dataset.state=data.status==='success'?'success':'error';
  finish(data.status==='success'?'Completed':data.reason||data.status||'Stopped');
 }else{
  starting=data.state==='starting'||data.state==='compiling';
  term.instance.options.disableStdin=starting;term.instance.options.cursorBlink=!starting;term.write(starting?'\x1b[?25l':'\x1b[?25h');
  eof.disabled=starting;status.textContent=data.state==='starting'?'Starting Render sandbox…':data.state==='compiling'?'Compiling on Render…':'Running on Render — enter input in this terminal.';
 }
}
function transact(action,extra={}){
 const current=id,token=generation;
 const operation=chain.catch(()=>{}).then(async()=>{
  if(!current||token!==generation||current!==id)return null;
  const data=await api(action,{...extra,sessionId:current});
  if(token===generation&&current===id)display(data);
  return data;
 });
 chain=operation.catch(()=>{});return operation;
}
async function poll(token){
 if(!id||token!==generation)return;
 try{await transact('status');if(id&&token===generation)timer=setTimeout(()=>poll(token),200);}
 catch(error){status.textContent=error.message+' Retrying…';if(id&&token===generation)timer=setTimeout(()=>poll(token),1000);}
}
async function start(){
 if(busy)return;
 if(!ready){status.textContent='Configure the Render sandbox runner before running server-side code.';return;}
 const token=++generation;chain=Promise.resolve();cursor=0;line='';output='';id=null;starting=true;renderBusy(true);term.start();status.textContent='Starting Render sandbox…';
 const source=$('nativeSource');const text=root.nativeCompiler?.editor?.getValue()??source.value;source.value=text;
 const files=python?[{path:'main.py',contents:text}]:root.nativeProject?.files()||[{path:root.dataset.language==='C'?'main.c':'main.cpp',contents:text}];
 try{
  const data=await api('start',{language:root.dataset.language,files,options:python?{}:root.nativeBuild?.getOptions()||{}});
  // A Stop during provisioning must also terminate the subsequently returned run.
  if(token!==generation){if(data.sessionId)await api('stop',{sessionId:data.sessionId,after:0});return;}
  display(data);if(id)timer=setTimeout(()=>poll(token),150);
 }catch(error){if(token===generation)finish(error.message);}
}
async function stopRun(){
 const current=id;++generation;clearTimeout(timer);stop.disabled=true;
 if(!current){finish('Stopped.');return;}
 status.textContent='Stopping Render sandbox…';
 try{display(await api('stop',{sessionId:current}));}
 catch(error){id=current;status.textContent=error.message+' Stop again to retry.';stop.disabled=false;}
}
function send(action,text=''){
 const current=id,token=generation;
 transact(action,{text}).catch(error=>{if(current===id&&token===generation)status.textContent=error.message;});
}

function input(data){
 if(!busy||!selected()){previousInput?.(data);return;}
 if(data==='\x03'){stopRun();return;}
 if(starting||!id)return;
 for(const ch of data.replace(/\r\n/g,'\r')){
  if(ch==='\x03'){stopRun();return;}
  if(ch==='\x04'){
   if(line){send('input',line);line='';}send('eof');continue;
  }
  if(ch==='\r'||ch==='\n'){send('input',line+'\n');line='';term.write('\r\n');}
  else if(ch==='\x7f'||ch==='\b'){if(line){line=Array.from(line).slice(0,-1).join('');term.write('\b \b');}}
  else if(ch>=' '&&ch!=='\x7f'&&new TextEncoder().encode(line+ch).length<=4094){line+=ch;term.write(ch);}
  else if(ch>=' ')status.textContent='Input line limit is 4 KB.';
 }
}
term.onInput(input);
function intercept(button,action){button.addEventListener('click',event=>{if(!selected()&&!busy)return;event.preventDefault();event.stopImmediatePropagation();action();},true);}
intercept(run,start);intercept(stop,stopRun);intercept(eof,()=>input('\x04'));
document.addEventListener('keydown',event=>{if(selected()&&(event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();event.stopImmediatePropagation();start();}},true);
async function refresh(){
 cloudControls();
 try{
  const response=await fetch('/api/compiler/sandbox/status',{credentials:'same-origin',cache:'no-store'}),data=await response.json();ready=response.ok&&data.ready;
  if(selected()&&!busy){status.textContent=data.message||'Cloud compiler unavailable.';run.disabled=!ready;}
  const runner=$('nativeRunnerStatus');if(runner&&selected())runner.textContent=ready?'Render sandbox ready':'Render configuration required';
 }catch{ready=false;if(selected()&&!busy){status.textContent='Cloud compiler status is unavailable.';run.disabled=true;}}
}
target.addEventListener('change',()=>{
 if(busy)return;
 if(selected())refresh();else{run.disabled=false;status.textContent='Browser execution selected.';if($('nativeToolchainInfo'))$('nativeToolchainInfo').textContent='Clang/WASI compiler running in this browser.';if($('nativeSanitizerInfo'))$('nativeSanitizerInfo').textContent='Host libraries and sanitizer runtimes are unavailable in this browser target.';}
 const info=root.querySelector('[data-execution-info]');if(info)info.textContent=selected()?'Render sandbox execution · Type input in this terminal · Stop or Ctrl+C ends the run':'Python runs in this browser · Type input in this terminal · Stop or Ctrl+C ends the run';
});
window.addEventListener('pagehide',()=>{
 if(!id)return;
 fetch(endpoint,{method:'POST',keepalive:true,credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf()},body:JSON.stringify({action:'stop',sessionId:id,after:cursor})}).catch(()=>{});
});
root.renderTerminal={start,stop:stopRun,refresh,get busy(){return busy;}};
refresh();
})();
