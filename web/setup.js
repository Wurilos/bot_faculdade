const setupToken=location.hash.slice(1);
history.replaceState(null,'',location.pathname);
const setupForm=document.getElementById('setup-form');
const setupFeedback=document.getElementById('setup-feedback');
const setupSubmit=document.getElementById('setup-submit');
const setupSuccess=document.getElementById('setup-success');
function setupError(message){setupFeedback.hidden=false;setupFeedback.textContent=message;}
if(!/^[A-Za-z0-9_-]{43}$/.test(setupToken)){
 setupError('Este link não contém um código de configuração válido. Solicite um novo link.');
 setupSubmit.disabled=true;
}
setupForm.addEventListener('submit',async event=>{
 event.preventDefault();
 if(setupSubmit.disabled)return;
 setupFeedback.hidden=true;
 const values=Object.fromEntries(new FormData(setupForm));
 if(values.password!==values.confirmation){setupError('As senhas não coincidem.');return;}
 setupSubmit.disabled=true;
 try{
  const response=await fetch('/configurar-acesso',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...values,token:setupToken})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Não foi possível cadastrar o acesso.');
  setupForm.reset();
  setupForm.hidden=true;
  setupForm.style.display='none';
  setupSuccess.hidden=false;
 }catch(error){setupError(error.message);setupSubmit.disabled=false;}
});
