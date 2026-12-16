const motorStatus=document.getElementById('portal-status');
const motorFrame=document.getElementById('portal-frame');
const motorInput=document.getElementById('portal-text');
const motorNotice=document.getElementById('motor-notice');
let motorBusy=false,motorOpened=false,motorPending=false,motorFrameUrl=null;
const motorPost=async(path,payload)=>{
 const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
 const value=await response.json();
 if(!response.ok)throw Error(value.error||'Motor indisponível.');
 return value;
};
function showMotorState(s){
 motorOpened=Boolean(s.opened);motorBusy=Boolean(s.busy);
 motorStatus.textContent=!s.online?'Motor indisponível':motorBusy?'Coleta em andamento · '+Math.round((s.progress||0)*100)+'%':motorOpened?'Navegador conectado · '+(s.message||'Portal aberto'):'Motor online · aguardando abertura do portal';
 document.getElementById('portal-live').hidden=!motorOpened;
 document.getElementById('portal-placeholder').hidden=motorOpened;
 document.querySelectorAll('[data-portal-action],#portal-send,#portal-reveal').forEach(el=>el.disabled=motorBusy||!motorOpened||motorPending);
 document.getElementById('portal-open').disabled=motorBusy||motorPending;
 if(motorBusy)motorNotice.textContent=s.message||'Coletando aula. Aguarde.';
}
async function portalRefresh(withFrame=true){
 if(motorPending)return;
 try{
  const r=await fetch('/api/motor/state',{cache:'no-store'});
  const state=await r.json();
  showMotorState(state);
  if(motorOpened&&!motorBusy&&withFrame){
   const frame=await fetch('/api/motor/frame',{cache:'no-store'});
   if(frame.ok){
    const url=URL.createObjectURL(await frame.blob());
    const old=motorFrameUrl;motorFrameUrl=url;motorFrame.src=url;
    if(old)URL.revokeObjectURL(old);
   }
  }
 }catch(error){motorStatus.textContent='Não foi possível consultar o motor.'}
}
async function portalAction(action,params={}){
 if(motorPending||motorBusy)return;
 motorPending=true;motorNotice.textContent='Executando comando…';
 try{
  const value=await motorPost('/api/motor/action',{action,...params});
  showMotorState(value);motorNotice.textContent=value.message||'Pronto.';
 }catch(error){motorNotice.textContent=error.message}
 finally{motorPending=false;await portalRefresh()}
}
document.getElementById('portal-open').onclick=()=>portalAction('open');
document.getElementById('portal-send').onclick=()=>{
 const text=motorInput.value;
 if(!text)return;
 motorInput.value='';
 portalAction('text',{text});
};
motorInput.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();document.getElementById('portal-send').click()}});
document.getElementById('portal-reveal').onclick=()=>{
 motorInput.type=motorInput.type==='password'?'text':'password';
 document.getElementById('portal-reveal').textContent=motorInput.type==='password'?'Mostrar':'Ocultar';
};
document.querySelectorAll('[data-portal-action]').forEach(el=>el.onclick=()=>{
 const action=el.dataset.portalAction;
 portalAction(action,action==='key'?{key:el.dataset.key}:action==='scroll'?{dy:Number(el.dataset.dy)}:{});
});
motorFrame.addEventListener('click',event=>{
 if(!motorOpened||motorBusy||!motorFrame.naturalWidth)return;
 const rect=motorFrame.getBoundingClientRect();
 portalAction('click',{x:Math.min(1279,Math.max(0,Math.floor((event.clientX-rect.left)*1280/rect.width))),y:Math.min(799,Math.max(0,Math.floor((event.clientY-rect.top)*800/rect.height)))});
});
window.nexoRunJob=async id=>{
 try{
  const result=await motorPost('/api/motor/run',{job_id:id});
  document.getElementById('notice').textContent='Tarefa #'+id+' iniciada. Acompanhe o estado na fila.';
  await refresh();
  if(result.status==='coletando')portalRefresh(false);
 }catch(error){document.getElementById('notice').textContent=error.message}
};
document.querySelector('[data-page="portal"]').addEventListener('click',()=>portalRefresh());
setInterval(()=>{
 const visible=!document.getElementById('portal').classList.contains('hidden');
 if(visible)portalRefresh();
 if(visible||!document.getElementById('jobs').classList.contains('hidden'))refresh().catch(()=>{});
},3000);
portalRefresh(false);
document.getElementById('portal-to-jobs').onclick=()=>document.querySelector('[data-page="jobs"]').click();
