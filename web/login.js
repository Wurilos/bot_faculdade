const pass=document.getElementById('password');
const button=document.getElementById('show-password');
button.addEventListener('click',()=>{
 const visible=pass.type==='password';
 pass.type=visible?'text':'password';
 button.textContent=visible?'Ocultar':'Mostrar';
 button.setAttribute('aria-pressed',String(visible));
});
