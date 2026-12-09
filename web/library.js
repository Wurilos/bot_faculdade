"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const store = {courses:[],selectedCourse:null,selectedSubject:null,search:""};
  const hidden = (id,on) => $(id).classList.toggle("hidden",on);
  const el = (tag,txt,className) => {
    const e=document.createElement(tag);
    if(txt!==undefined)e.textContent=txt;
    if(className)e.className=className;
    return e;
  };
  async function json(url){
    const res=await fetch(url,{cache:"no-store"});
    if(!res.ok)throw new Error("Falha ao consultar materiais");
    return res.json();
  }
  const matches = (txt,query)=>txt.toLocaleLowerCase("pt-BR").includes(query.toLocaleLowerCase("pt-BR"));
  async function reload(){
    store.courses=await json("/api/library");
    renderCourses();
    if(store.selectedCourse)renderSubjects();
    if(store.selectedSubject)renderSubject();
  }
  function courseByName(name){return store.courses.find(x=>x.course===name)}
  function subjectByName(){
    return courseByName(store.selectedCourse)?.subjects.find(x=>x.name===store.selectedSubject);
  }
  function renderCourses(){
    const host=$("library-courses");host.replaceChildren();
    for(const course of store.courses){
      const card=el("button",undefined,"library-tile");
      card.type="button";card.append(el("small","PÓS-GRADUAÇÃO"),el("b",course.course),
        el("small",course.subjects.length+" disciplinas · "+course.material_count+" materiais · "+course.summary_count+" resumos"));
      card.addEventListener("click",()=>{
        store.selectedCourse=course.course;store.selectedSubject=null;store.search="";
        $("library-search").value="";renderSubjects();
      });
      host.append(card);
    }
  }
  function renderSubjects(){
    const course=courseByName(store.selectedCourse);
    if(!course)return;
    hidden("library-details",false);hidden("library-subject-panel",true);hidden("library-reader",true);
    $("library-course-heading").textContent=course.course;
    $("library-course-meta").textContent=course.subjects.length+" disciplinas · "+course.material_count+" materiais armazenados · "+course.summary_count+" resumos";
    const host=$("library-subjects");host.replaceChildren();
    const query=store.search.trim();
    for(const subject of course.subjects){
      if(query&&!matches(subject.name,query)&&!subject.lessons.some(x=>matches(x,query))&&!subject.materials.some(m=>matches(m.title,query)||matches(m.lesson_title,query)))continue;
      const card=el("button",undefined,"library-tile");
      card.type="button";
      card.append(el("small","DISCIPLINA"),el("b",subject.name),
        el("small",subject.lessons.length+" tópicos na grade · "+subject.materials.length+" materiais · "+subject.summary_count+" resumos"));
      card.addEventListener("click",()=>{store.selectedSubject=subject.name;renderSubject()});
      host.append(card);
    }
    if(!host.children.length)host.append(el("p","Nenhuma disciplina corresponde à pesquisa.","muted"));
  }
  function renderSubject(){
    const subject=subjectByName();
    if(!subject)return;
    hidden("library-details",true);hidden("library-subject-panel",false);hidden("library-reader",true);
    $("library-subject-heading").textContent=subject.name;
    const lessonHost=$("library-lesson-list");lessonHost.replaceChildren();
    if(subject.lessons.length){
      lessonHost.append(el("h3","Tópicos e aulas da disciplina"));
      const list=el("ol");
      for(const lesson of subject.lessons)list.append(el("li",lesson));
      lessonHost.append(list);
    }else if(subject.name==="Não classificados"){
      lessonHost.append(el("p","Estes materiais precisam ser associados manualmente a uma disciplina.","muted"));
    }
    const host=$("library-material-list");host.replaceChildren();
    host.append(el("h3","Materiais e resumos disponíveis"));
    if(!subject.materials.length){host.append(el("p","Ainda não há aulas coletadas ou resumos nesta disciplina.","muted"));return;}
    for(const item of subject.materials){
      const panel=el("div",undefined,"library-entry");
      panel.append(el("h4",item.lesson_title||item.title));
      panel.append(el("p",item.summary_id?"Resumo disponível para leitura":"Material salvo; resumo ainda não gerado","muted"));
      const open=el("button","Abrir material","smallbtn");
      open.type="button";open.addEventListener("click",()=>openMaterial(item));panel.append(open);
      if(subject.name==="Não classificados"){
        const select=el("select");
        select.setAttribute("aria-label","Classificar "+item.title);
        const empty=el("option","Escolha uma disciplina");empty.value="";select.append(empty);
        for(const known of courseByName(store.selectedCourse).subjects.filter(x=>x.name!=="Não classificados"&&x.lessons.length)){
          const opt=el("option",known.name);opt.value=known.name;select.append(opt);
        }
        const save=el("button","Classificar","smallbtn");save.type="button";
        save.addEventListener("click",async()=>{
          if(!select.value)return;
          save.disabled=true;
          try{
            const r=await fetch("/api/material-meta",{method:"POST",headers:{"Content-Type":"application/json"},
              body:JSON.stringify({material_id:item.id,subject:select.value,lesson_title:item.lesson_title||item.title})});
            if(!r.ok)throw new Error((await r.json()).error||"Falha ao classificar");
            await reload();
          }catch(e){alert(e.message)}finally{save.disabled=false}
        });
        panel.append(select,save);
      }
      host.append(panel);
    }
  }
  function extractTopics(body){
    const pieces=body.split(/\n+|(?<=[.!?])\s+/u).map(x=>x.trim()).filter(x=>x.length>45);
    return [...new Set(pieces)].slice(0,8);
  }
  async function openMaterial(item){
    hidden("library-subject-panel",true);hidden("library-reader",false);
    $("library-reader-heading").textContent=item.lesson_title||item.title;
    $("library-reader-info").textContent="Disciplina: "+(store.selectedSubject||"Não classificada")+" · Material #"+item.id;
    $("library-original-text").textContent="Carregando...";
    $("library-summary-text").textContent="Carregando...";
    $("library-topics").replaceChildren();
    try{
      const [material,summary]=await Promise.all([
        json("/api/material/"+item.id),
        item.summary_id?json("/api/summary/"+item.summary_id):Promise.resolve(null)
      ]);
      $("library-original-text").textContent=material.content;
      $("library-summary-text").textContent=summary?.text||"Ainda não há resumo para este material. Use «Gerar resumos pendentes» na aba Materiais.";
      const topics=extractTopics(material.content);
      if(topics.length){
        $("library-topics").append(el("h3","Tópicos principais do texto"));
        const list=el("ul");for(const piece of topics)list.append(el("li",piece));
        $("library-topics").append(list);
      }
    }catch(e){
      $("library-summary-text").textContent=e.message;
      $("library-original-text").textContent="";
    }
  }
  $("library-back").addEventListener("click",()=>{
    store.selectedCourse=null;store.selectedSubject=null;
    hidden("library-details",true);hidden("library-subject-panel",true);hidden("library-reader",true);
  });
  $("library-subject-back").addEventListener("click",()=>{store.selectedSubject=null;renderSubjects()});
  $("library-reader-back").addEventListener("click",renderSubject);
  $("library-search").addEventListener("input",e=>{store.search=e.target.value;renderSubjects()});
  document.querySelector('[data-page="library"]').addEventListener("click",()=>reload().catch(e=>{
    $("library-courses").replaceChildren(el("p",e.message,"muted"));
  }));
  reload().catch(()=>{});
})();