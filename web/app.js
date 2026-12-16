const nexoFetch=window.fetch.bind(window);
window.fetch=async (...args)=>{
 const response=await nexoFetch(...args);
 if(response.status===401 && new URL(response.url,location.href).origin===location.origin)location.replace('/login');
 return response;
};

const $=id=>document.getElementById(id);let state;let syllabus={};let progress=[];
function table(head,rows){const t=document.createElement('table'),r=t.insertRow();head.forEach(h=>{let x=document.createElement('th');x.textContent=h;r.append(x)});rows.forEach(row=>{let tr=t.insertRow();row.forEach(v=>{let td=tr.insertCell();td.textContent=String(v??'')})});return t}
function show(id,head,rows){$(id).replaceChildren(table(head,rows))}
function renderJobs(jobs){
 const t=table(['ID','Curso','Disciplina / aula','Tarefa','Estado','Ação'],[]);
 for(const j of jobs){
  const tr=t.insertRow();
  [j.id,j.course,j.subject,j.kind].forEach(v=>{tr.insertCell().textContent=String(v)});
  const status=tr.insertCell();const strong=document.createElement('strong');strong.textContent=j.status;status.append(strong);
  if(j.detail){const detail=document.createElement('div');detail.className='jobs-detail';detail.textContent=j.detail;status.append(detail)}
  const actions=tr.insertCell();actions.className='jobs-actions';
  if(j.kind==='Coletar aula'&&j.status!=='concluído'){
   const button=document.createElement('button');button.type='button';button.className='smallbtn';
   button.textContent=j.status==='coletando'?'Coletando…':'Executar';button.disabled=j.status==='coletando';
   button.onclick=()=>window.nexoRunJob(j.id);actions.append(button);
   const portal=document.createElement('button');portal.type='button';portal.className='smallbtn';portal.textContent='Abrir portal';portal.onclick=()=>document.querySelector('[data-page="portal"]').click();actions.append(portal)
  }
  if(j.summary_id){const b=document.createElement('button');b.type='button';b.className='smallbtn';b.textContent='Ver biblioteca';b.onclick=()=>document.querySelector('[data-page="library"]').click();actions.append(b)}
 }
 $('jobslist').classList.add('jobs-table');$('jobslist').replaceChildren(t)
}
function renderSyllabus(){
 const root=$('syllabus-list');root.replaceChildren();
 for(const subject of (syllabus['Engenharia de Software']||[])){
  const d=document.createElement('details'),sum=document.createElement('summary');sum.textContent=subject.name+' — '+subject.lessons.length+' aulas';d.append(sum);
  const list=document.createElement('ol');
  subject.lessons.forEach((lesson,index)=>{
   const item=document.createElement('li');
   const box=document.createElement('input');box.type='checkbox';box.style.width='auto';box.style.margin='0 8px 0 0';
   box.checked=progress.some(p=>p.course==='Engenharia de Software'&&p.subject===subject.name&&p.lesson===index+1&&p.done===1);
   box.setAttribute('aria-label','Marcar aula '+(index+1)+' como concluída');
   box.addEventListener('change',async()=>{
    box.disabled=true;
    try{
     const r=await fetch('/api/progress',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({course:'Engenharia de Software',subject:subject.name,lesson:index+1,done:box.checked})});
     if(!r.ok)throw Error('Erro ao salvar o progresso');
     progress=await (await fetch('/api/progress')).json();renderSyllabus();
    }catch(e){box.checked=!box.checked;alert(e.message)}
    finally{box.disabled=false}
   });item.append(box);item.append(document.createTextNode(lesson+' '));
   const btn=document.createElement('button');btn.className='smallbtn';btn.type='button';btn.textContent='Selecionar';
   btn.addEventListener('click',()=>{
    $('course').value='Engenharia de Software';
    document.querySelector('#form input[name="subject"]').value=subject.name+' — #'+(index+1)+' '+lesson;
    document.querySelector('[data-page="jobs"]').click();
   });item.append(btn);list.append(item);
  });d.append(list);root.append(d);
 }
}
async function loadSyllabus(){const [r,p]=await Promise.all([fetch('/api/syllabus'),fetch('/api/progress')]);if(!r.ok||!p.ok)throw Error('Catálogo indisponível');syllabus=await r.json();progress=await p.json();renderSyllabus();fillSubjectOptions('import-course','import-subject');fillSubjectOptions('material-course','manual-subject')}

function fillSubjectOptions(courseId,subjectId){
 const course=$(courseId).value,select=$(subjectId),previous=select.value;
 select.replaceChildren();
 const unknown=document.createElement('option');unknown.value='';unknown.textContent='Não classificada';select.append(unknown);
 for(const item of (syllabus[course]||[])){
  const option=document.createElement('option');option.value=item.name;option.textContent=item.name;select.append(option);
 }
 if([...select.options].some(o=>o.value===previous))select.value=previous;
}
async function refresh(){const r=await fetch('/api/state');if(!r.ok)throw Error('Falha de autenticação');state=await r.json();$('c').textContent=state.courses.length;$('j').textContent=state.jobs.length;$('m').textContent=state.materials.length;
const courses=state.courses.map((c,i)=>[c,i===0?'9 disciplinas informadas':'Grade pendente']);show('overviewcourses',['Curso','Situação'],courses);show('courseslist',['Curso','Situação'],courses);
const selected=$('course').value;$('course').replaceChildren();state.courses.forEach(c=>{let o=document.createElement('option');o.value=c;o.textContent=c;$('course').append(o)});if(state.courses.includes(selected))$('course').value=selected;const matSelected=$('material-course').value;$('material-course').replaceChildren();state.courses.forEach(c=>{let o=document.createElement('option');o.value=c;o.textContent=c;$('material-course').append(o)});if(state.courses.includes(matSelected))$('material-course').value=matSelected;fillSubjectOptions('material-course','manual-subject');const importSelected=$('import-course').value;$('import-course').replaceChildren();state.courses.forEach(c=>{let o=document.createElement('option');o.value=c;o.textContent=c;$('import-course').append(o)});if(state.courses.includes(importSelected))$('import-course').value=importSelected;fillSubjectOptions('import-course','import-subject');const batchSelected=$('batch-course').value;$('batch-course').replaceChildren();state.courses.forEach(c=>{const opt=document.createElement('option');opt.value=c;opt.textContent=c;$('batch-course').append(opt)});if(state.courses.includes(batchSelected))$('batch-course').value=batchSelected;const sel=$('material-choice');const old=sel.value;sel.replaceChildren();let none=document.createElement('option');none.value='';none.textContent='Selecione um material';sel.append(none);state.materials.forEach(m=>{let o=document.createElement('option');o.value=m.id;o.textContent=m.title+' · '+m.course;sel.append(o)});sel.value=old;
renderJobs(state.jobs);show('fileslist',['ID','Curso','Material','Data'],state.materials.map(m=>[m.id,m.course,m.title,m.created]));show('summarieslist',['ID','Material','Data'],(state.summaries||[]).map(x=>[x.id,x.material_id,x.created]));$('worker').textContent='Motor: '+state.worker;}
document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>{document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x===b));document.querySelectorAll('.view').forEach(x=>x.classList.toggle('hidden',x.id!==b.dataset.page));$('title').textContent=b.textContent;});
document.querySelector('#form select[name="kind"]').addEventListener('change',e=>$('material-choice-wrap').classList.toggle('hidden',e.target.value!=='Gerar resumo'));
$('form').onsubmit=async e=>{e.preventDefault();const obj=Object.fromEntries(new FormData(e.target));if(obj.material_id)obj.material_id=Number(obj.material_id);const r=await fetch('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});const data=await r.json();$('notice').textContent=r.ok?'Tarefa #'+data.id+' — '+data.status:data.error;await refresh();if(r.ok&&obj.kind==='Coletar aula'){try{const check=await fetch('/api/motor/state');const motor=await check.json();if(check.ok&&motor.opened&&!motor.busy&&['promotion','courses','interstitial','subjects','lesson'].includes(motor.stage))await window.nexoRunJob(data.id)}catch{}}};
$('import-course').addEventListener('change',()=>fillSubjectOptions('import-course','import-subject'));
$('material-course').addEventListener('change',()=>fillSubjectOptions('material-course','manual-subject'));
$('import-form').onsubmit=async e=>{
 e.preventDefault();
 const files=Array.from($('import-files').files||[]);
 const records=[];
 try{
  if(files.length<1||files.length>36)throw Error('Escolha de 1 a 36 arquivos JSON.');
  for(const file of files){
   if(file.size>150000)throw Error('Arquivo muito grande: '+file.name);
   const value=JSON.parse(await file.text());
   const items=Array.isArray(value)?value:[value];
   for(const record of items){
    const section=record.secao||record.section;
    const content=record.texto||record.text;
    if(typeof section==='string'&&typeof content==='string'&&content.trim().length>=60)
     records.push({secao:section,texto:content,disciplina:$('import-subject').value,aula:$('import-lesson').value});
   }
  }
  if(records.length<1||records.length>36)throw Error('Nenhuma seção válida ou limite de 36 excedido.');
  const response=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({course:$('import-course').value,records})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Falha ao importar.');
  $('import-notice').textContent=result.imported+' materiais importados, '+result.skipped+' duplicados ignorados.';
  await refresh();
 }catch(error){$('import-notice').textContent=error.message}
};
$('batch-summarize').addEventListener('click',async()=>{
 const btn=$('batch-summarize');btn.disabled=true;
 try{
  const r=await fetch('/api/summarize-batch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({course:$('batch-course').value})});
  const data=await r.json();if(!r.ok)throw Error(data.error||'Erro ao gerar resumos');
  $('batch-notice').textContent=data.generated+' novos resumos gerados.';await refresh();
 }catch(err){$('batch-notice').textContent=err.message}
 finally{btn.disabled=false}
});
$('material-form').onsubmit=async e=>{e.preventDefault();const obj=Object.fromEntries(new FormData(e.target));try{const r=await fetch('/api/materials',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)});const data=await r.json();$('material-notice').textContent=r.ok?'Material #'+data.id+' salvo com sucesso':data.error;await refresh()}catch(err){$('material-notice').textContent=err.message}};
$('summarieslist').addEventListener('click',async()=>{const id=prompt('Informe o ID do resumo para abrir (veja a tabela acima):');if(!id||!/^[0-9]+$/.test(id))return;try{const r=await fetch('/api/summary/'+id);const data=await r.json();$('summary-view').textContent=r.ok?data.text:data.error}catch(e){$('summary-view').textContent=e.message}});
$('refresh').onclick=refresh;Promise.all([refresh(),loadSyllabus()]).catch(e=>{$('worker').textContent=e.message});
