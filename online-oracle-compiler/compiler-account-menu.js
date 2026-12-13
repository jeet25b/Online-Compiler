(()=>{
 const menus=[...document.querySelectorAll('[data-compiler-account-menu]')];
 const close=except=>menus.forEach(menu=>{if(menu!==except)menu.open=false;});
 menus.forEach(menu=>{
  menu.addEventListener('toggle',()=>{if(menu.open)close(menu);});
  menu.querySelectorAll('a').forEach(link=>link.addEventListener('click',()=>close()));
  menu.querySelector('[data-compiler-account-avatar]')?.addEventListener('error',event=>{event.target.hidden=true;});
 });
 document.addEventListener('pointerdown',event=>menus.forEach(menu=>{if(!menu.contains(event.target))menu.open=false;}),true);
 document.addEventListener('focusin',event=>menus.forEach(menu=>{if(!menu.contains(event.target))menu.open=false;}));
 document.addEventListener('keydown',event=>{if(event.key!=='Escape')return;const open=menus.find(menu=>menu.open);if(open){close();open.querySelector('summary').focus();event.preventDefault();}},true);
})();
