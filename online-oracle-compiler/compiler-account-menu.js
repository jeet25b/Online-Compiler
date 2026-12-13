(()=>{
 const menus=[...document.querySelectorAll('[data-compiler-account-menu]')];
 const close=except=>menus.forEach(menu=>{if(menu!==except)menu.open=false;});
 function position(menu){
  if(!menu.open||!menu.closest('.oracle-workspace-account'))return;
  const panel=menu.querySelector('.compiler-account-panel'),anchor=menu.getBoundingClientRect();
  panel.style.left=Math.max(8,Math.min(anchor.right+12,innerWidth-panel.offsetWidth-8))+'px';
  panel.style.top=Math.max(8,Math.min(anchor.bottom-panel.offsetHeight,innerHeight-panel.offsetHeight-8))+'px';
  panel.style.bottom='auto';
 }
 window.addEventListener('resize',()=>menus.forEach(position));

 menus.forEach(menu=>{
  menu.addEventListener('toggle',()=>{if(menu.open){close(menu);position(menu);}});
  menu.querySelectorAll('a').forEach(link=>link.addEventListener('click',()=>close()));
  menu.querySelector('[data-compiler-account-avatar]')?.addEventListener('error',event=>{event.target.hidden=true;});
 });
 document.addEventListener('pointerdown',event=>menus.forEach(menu=>{if(!menu.contains(event.target))menu.open=false;}),true);
 document.addEventListener('focusin',event=>menus.forEach(menu=>{if(!menu.contains(event.target))menu.open=false;}));
 document.addEventListener('keydown',event=>{if(event.key!=='Escape')return;const open=menus.find(menu=>menu.open);if(open){close();open.querySelector('summary').focus();event.preventDefault();event.stopPropagation();}},true);
})();
