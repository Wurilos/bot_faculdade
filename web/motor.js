const motorStatus=document.getElementById('portal-status');
const motorFrame=document.getElementById('portal-frame');
const motorInput=document.getElementById('portal-text');
const motorKeyboard=document.getElementById('portal-keyboard');
const motorNotice=document.getElementById('motor-notice');
const motorScreen=document.getElementById('portal-screen');
let motorBusy=false,motorOpened=false,motorFrameUrl=null;
let commandTail=Promise.resolve(),commandCount=0,refreshing=false,typing='',typingTimer=null;
let frameWanted=false,keyboardConnected=false;
const supportedKeys=new Set(['Tab','Enter','Backspace','Escape','Delete','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Home','End','PageDown','PageUp']);
const motorPost=async(path,payload)=>{
 const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
 const value=await response.json();
 if(!response.ok)throw Error(value.error||'Motor indisponível.');
 return value;
};
function showMotorState(s){
 motorOpened=Boolean(s.opened);motorBusy=Boolean(s.busy);
 motorStatus.textContent=!s.online?'Motor indisponível · '+(s.error||'Tente novamente.'):motorBusy?'Coleta em andamento · '+Math.round((s.progress||0)*100)+'%':motorOpened?'Navegador conectado · '+(s.message||'Portal aberto'):'Motor online · aguardando abertura do portal';
 document.getElementById('portal-live').hidden=!motorOpened;
 document.getElementById('portal-placeholder').hidden=motorOpened;
 document.querySelectorAll('[data-portal-action],#portal-send,#portal-reveal').forEach(el=>el.disabled=motorBusy||!motorOpened);
 document.getElementById('portal-open').disabled=motorBusy;
 const run=document.getElementById('run-queue');
 if(run)run.disabled=motorBusy;
 if(motorBusy)motorNotice.textContent=s.message||'Coletando aula. Aguarde.';
}
async function portalRefresh(withFrame=true){
 if(withFrame)frameWanted=true;
 if(commandCount||refreshing)return;
 refreshing=true;
 try{
  const r=await fetch('/api/motor/state',{cache:'no-store'});
  const s=await r.json();showMotorState(s);
  if(motorOpened&&!motorBusy&&frameWanted&&!commandCount){
   frameWanted=false;
   const frame=await fetch('/api/motor/frame',{cache:'no-store'});
   if(frame.ok&&!commandCount){
    const url=URL.createObjectURL(await frame.blob());
    const old=motorFrameUrl;motorFrameUrl=url;motorFrame.src=url;
    if(old)URL.revokeObjectURL(old);
   }
  }
 }catch(error){motorStatus.textContent='Não foi possível consultar o motor.'}
 finally{refreshing=false}
}
function sendPortalCommand(action,params={}){
 if(motorBusy&&action!=='open')return Promise.resolve();
 commandCount++;
 const task=commandTail.catch(()=>{}).then(async()=>{
  // All remote actions use the same ordered stream. Periodic frame refresh never reorders typing.
  const value=await motorPost('/api/motor/action',{action,...params});
  showMotorState(value);
  motorNotice.textContent=value.message||'Pronto.';
  return value;
 }).catch(error=>{motorNotice.textContent=error.message}).finally(()=>{
  commandCount--;if(!commandCount)portalRefresh();
 });
 commandTail=task;
 return task;
}
function remoteFlush(){
 if(typingTimer)clearTimeout(typingTimer);
 typingTimer=null;
 if(typing){const text=typing;typing='';sendPortalCommand('text',{text});}
}
function appendRemoteText(text){
 if(!text||!motorOpened||motorBusy)return;
 typing+=text;
 while(typing.length>1024){const part=typing.slice(0,1024);typing=typing.slice(1024);sendPortalCommand('text',{text:part});}
 clearTimeout(typingTimer);
 typingTimer=setTimeout(remoteFlush,60);
}
function keyboardState(value){
 keyboardConnected=value;
 motorScreen.classList.toggle('keyboard-active',value);
 document.getElementById('portal-keyboard-status').textContent=value?'Teclado conectado — digite normalmente':'Clique em um campo do portal para conectar o teclado';
}
let inlineEditor=null, inlineInfo=null, inlineTimer=null, inlineDirty=false, selectionVersion=0, earlyTyping=false;
function flushInline(){
 if(inlineTimer)clearTimeout(inlineTimer);
 inlineTimer=null;
 if(inlineEditor&&inlineInfo&&inlineDirty){
  inlineDirty=false;
  sendPortalCommand('fill_field',{token:inlineInfo.token,text:inlineEditor.value});
 }
}
function closeInline(){
 flushInline();
 if(inlineEditor){
  const node=inlineEditor;inlineEditor=null;inlineInfo=null;
  node.value='';node.remove();
 }
}
function placeInline(){
 if(!inlineEditor||!inlineInfo)return;
 const r=motorFrame.getBoundingClientRect(), s=motorScreen.getBoundingClientRect(), f=inlineInfo;
 Object.assign(inlineEditor.style,{left:(r.left-s.left-motorScreen.clientLeft+f.x*r.width/1280)+'px',
 top:(r.top-s.top-motorScreen.clientTop+f.y*r.height/800)+'px',
 width:(f.width*r.width/1280)+'px',height:(f.height*r.height/800)+'px',
 fontSize:Math.max(14,16*r.width/1280)+'px'});
}
function showInline(f,version){
 if(version!==selectionVersion||!f||earlyTyping||!motorOpened||motorBusy)return;
 if(!/^(text|email|password|tel|number|search|url)$/.test(f.type)||typeof f.token!=='string')return;
 closeInline();
 inlineInfo=f;
 const el=document.createElement('input');
 el.type=f.type==='password'?'password':'text';
 el.inputMode=f.type==='number'||f.type==='tel'?'numeric':f.type==='email'?'email':'text';
 el.autocomplete='off';el.spellcheck=false;el.maxLength=1024;
 el.className='portal-inline-editor';el.setAttribute('aria-label','Campo do portal selecionado');
 if(f.filled)el.placeholder='Preenchido — digite para substituir';
 inlineEditor=el;inlineDirty=false;
 motorScreen.append(el);placeInline();el.focus({preventScroll:true});keyboardState(true);
 el.addEventListener('input',()=>{inlineDirty=true;clearTimeout(inlineTimer);inlineTimer=setTimeout(flushInline,180)});
 el.addEventListener('compositionstart',()=>clearTimeout(inlineTimer));
 el.addEventListener('blur',()=>{if(inlineEditor===el){closeInline();keyboardState(false)}});
 el.addEventListener('keydown',e=>{
  if(e.isComposing||!['Enter','Tab','Escape'].includes(e.key))return;
  e.preventDefault();const key=e.key==='Tab'&&e.shiftKey?'Shift+Tab':e.key;
  closeInline();const v=++selectionVersion;earlyTyping=false;focusRemote();
  sendPortalCommand('key',{key}).then(result=>showInline(result?.field,v));
 });
}
window.addEventListener('resize',placeInline);
function focusRemote(){
 motorKeyboard.focus({preventScroll:true});
 keyboardState(true);
}
function drainKeyboard(){
 const text=motorKeyboard.value;motorKeyboard.value='';
 if(text){earlyTyping=true;appendRemoteText(text);}
}
motorKeyboard.addEventListener('input',event=>{if(!event.isComposing)drainKeyboard()});
motorKeyboard.addEventListener('compositionend',drainKeyboard);
motorKeyboard.addEventListener('focus',()=>keyboardState(true));
motorKeyboard.addEventListener('blur',()=>{remoteFlush();keyboardState(false)});
motorKeyboard.addEventListener('keydown',event=>{
 if(!motorOpened||motorBusy||event.isComposing)return;
 let key=event.key;
 if((event.ctrlKey||event.metaKey)&&key.toLowerCase()==='a'){
  event.preventDefault();remoteFlush();sendPortalCommand('key',{key:event.metaKey?'Meta+a':'Control+a'});return;
 }
 if(event.ctrlKey||event.metaKey||event.altKey)return;
 if(supportedKeys.has(key)){
  event.preventDefault();remoteFlush();
  if(key==='Tab'&&event.shiftKey)key='Shift+Tab';
  sendPortalCommand('key',{key});
 }
});
motorKeyboard.addEventListener('paste',event=>{
 if(!motorOpened||motorBusy)return;
 const text=event.clipboardData?.getData('text/plain')||'';
 if(text){event.preventDefault();remoteFlush();appendRemoteText(text);remoteFlush()}
});
function coords(event){
 const rect=motorFrame.getBoundingClientRect();
 return {x:Math.min(1279,Math.max(0,Math.floor((event.clientX-rect.left)*1280/rect.width))),y:Math.min(799,Math.max(0,Math.floor((event.clientY-rect.top)*800/rect.height)))};
}
motorFrame.addEventListener('pointerdown',event=>{
 if(!motorOpened||motorBusy||!motorFrame.naturalWidth)return;
 event.preventDefault();
 closeInline();remoteFlush();
 const v=++selectionVersion;earlyTyping=false;
 focusRemote();
 sendPortalCommand('click',coords(event)).then(result=>showInline(result?.field,v));
});
motorFrame.addEventListener('wheel',event=>{
 if(!motorOpened||motorBusy||!motorFrame.naturalWidth)return;
 event.preventDefault();
 closeInline();++selectionVersion;remoteFlush();
 sendPortalCommand('scroll',{...coords(event),dy:Math.min(1200,Math.max(-1200,Math.trunc(event.deltaY)))});
},{passive:false});
document.getElementById('portal-open').onclick=()=>{closeInline();++selectionVersion;remoteFlush();sendPortalCommand('open')};
document.getElementById('portal-send').onclick=()=>{
 const text=motorInput.value;
 if(!text)return;
 motorInput.value='';remoteFlush();appendRemoteText(text);remoteFlush();focusRemote();
};
motorInput.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();document.getElementById('portal-send').click()}});
document.getElementById('portal-reveal').onclick=()=>{
 motorInput.type=motorInput.type==='password'?'text':'password';
 document.getElementById('portal-reveal').textContent=motorInput.type==='password'?'Mostrar':'Ocultar';
};
document.querySelectorAll('[data-portal-action]').forEach(el=>el.onclick=()=>{
 closeInline();++selectionVersion;remoteFlush();
 const action=el.dataset.portalAction;
 sendPortalCommand(action,action==='key'?{key:el.dataset.key}:action==='scroll'?{dy:Number(el.dataset.dy)}:{});
 if(action==='key')focusRemote();
});
window.nexoRunJob=async id=>{
 try{
  closeInline();remoteFlush();await commandTail;
  const result=await motorPost('/api/motor/run',{job_id:id});
  document.getElementById('notice').textContent='Tarefa #'+id+' iniciada. Acompanhe o estado na fila.';
  await refresh();if(result.status==='coletando')portalRefresh(false);
 }catch(error){document.getElementById('notice').textContent=error.message}
};
async function runPending(){
 const button=document.getElementById('run-queue');
 button.disabled=true;
 try{
  closeInline();remoteFlush();await commandTail;
  const result=await motorPost('/api/motor/run-queue',{});
  document.getElementById('notice').textContent=result.total+' tarefa(s) encaminhada(s) em sequência. O motor pausa caso o portal exija intervenção.';
  await refresh();portalRefresh(false);
 }catch(error){document.getElementById('notice').textContent=error.message;button.disabled=false}
}
document.getElementById('run-queue').onclick=runPending;
document.querySelector('[data-page="portal"]').addEventListener('click',()=>portalRefresh());
setInterval(()=>{
 const visible=!document.getElementById('portal').classList.contains('hidden');
 if(visible)portalRefresh();
 if(visible||!document.getElementById('jobs').classList.contains('hidden'))refresh().catch(()=>{});
},1500);
portalRefresh(false);
document.getElementById('portal-to-jobs').onclick=()=>document.querySelector('[data-page="jobs"]').click();

