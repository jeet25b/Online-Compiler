(() => {
  const header=document.querySelector('#ideTopbar');
  if(!header)return;
  const button=header.querySelector('#openConnection');
  const label=header.querySelector('#connectionLabel');
  const service=header.querySelector('#connectionService');
  let connected=false;
  const csrf=()=>document.querySelector('[name=csrfmiddlewaretoken]')?.value||decodeURIComponent(document.cookie.match(/(?:^|; )csrftoken=([^;]*)/)?.[1]||'');
  async function sync(){
    try{
      const response=await fetch('/api/status',{credentials:'same-origin'});
      if(!response.ok)throw new Error();
      const status=await response.json();connected=!!status.connected;
      label.textContent=connected?'Connected':'Not connected';
      service.textContent=status.service||'Oracle Database';
      header.querySelector('#connectionDot').classList.toggle('connected',connected);
      button.textContent=connected?'Disconnect':'Connect';
    }catch{label.textContent='Connection status unavailable';button.textContent='Open compiler';}
  }
  button.addEventListener('click',async()=>{
    if(!connected){location.assign('/oracle-sql/');return;}
    button.disabled=true;
    try{const response=await fetch('/api/disconnect',{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrf()}});if(!response.ok)throw new Error();await sync();}
    catch{label.textContent='Disconnect failed. Try again.';}
    finally{button.disabled=false;}
  });
  header.querySelector('#fullscreenBtn').addEventListener('click',async()=>{
    try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}
    catch{label.textContent='Fullscreen unavailable in this browser.';}
  });
  const help=header.querySelector('[data-global-shortcut-help]');
  help.textContent='Open compiler help';help.removeAttribute('data-global-shortcut-help');
  help.addEventListener('click',()=>location.assign('/oracle-sql/'));
  sync();window.addEventListener('focus',sync);
})();

(() => {
 const nav=document.querySelector('.compiler-tools-sidebar');if(!nav)return;
 nav.querySelector('[data-tools-fullscreen]').addEventListener('click',()=>document.querySelector('#fullscreenBtn').click());
 const expand=nav.querySelector('[data-tools-expand]');
 expand.addEventListener('click',()=>{const active=nav.classList.toggle('expanded');expand.setAttribute('aria-expanded',String(active));expand.setAttribute('aria-label',active?'Collapse navigation labels':'Expand navigation labels');expand.textContent=active?'«':'»';});
})();
