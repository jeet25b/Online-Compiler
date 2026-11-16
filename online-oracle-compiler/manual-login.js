/* Keep sign-in fields empty until the user interacts with them. */
(() => {
 for (const form of document.querySelectorAll('form[data-manual-login], form#login-form')) {
  const username=form.querySelector('input[name=username]');
  const password=form.querySelector('input[name=password]');
  if(!username||!password)continue;
  form.autocomplete='off';username.autocomplete='off';password.autocomplete='new-password';
  function reset(){for(const input of [username,password]){input.value='';input.readOnly=true;}}
  reset();
  function unlock(event){if(!event.isTrusted)return;for(const input of [username,password])input.readOnly=false;}
  form.addEventListener('submit',()=>{
   // Signing in through another tab rotates the CSRF cookie. Refresh the
   // hidden token from the same-origin cookie before this form is posted.
   const name=form.dataset.csrfCookie||'ora_csrf';
   const pair=document.cookie.split(';').map(item=>item.trim()).find(item=>item.startsWith(name+'='));
   const token=form.querySelector('[name=csrfmiddlewaretoken]');
   if(pair&&token)token.value=decodeURIComponent(pair.slice(name.length+1));
  });
  form.addEventListener('pointerdown',unlock,true);
  form.addEventListener('keydown',unlock,true);
  window.addEventListener('pageshow',event=>{if(event.persisted)reset();});
  // Late autofill before interaction is discarded; never clear typed input.
  for(const input of [username,password])input.addEventListener('input',()=>{if(input.readOnly)input.value='';});
 }
})();
