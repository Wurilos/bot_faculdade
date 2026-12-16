"""NEXO Acadêmico 4.3 — desktop Windows com fila de aulas e cinco páginas."""
import json
import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
import customtkinter as ctk
from engine import Worker, HOME
from sync_client import DEFAULT_URL, endpoint, request as library_request, sync_collection

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'dados'
COURSES = {
    'Engenharia de Software': ['Ciclo de Vida de Software','Engenharia de Requisitos I','Engenharia de Requisitos II','Projeto de Software I','Projeto de Software II','Teste de Software I','Teste de Software II','Qualidade de Software I','Qualidade de Software II'],
    'Inteligência Artificial na Prática': [],
    'Ciência de Dados e Big Data Analytics': [],
    'MBA em Social Media e Tráfego Pago': [],
}
BG='#0B1120'; PANEL='#111D31'; PANEL2='#18273E'; BORDER='#273A56'; TEXT='#EDF5FF'; MUTED='#A7BAD0'; TEAL='#3ED2BD'; BLUE='#587BFF'; AMBER='#F6B56F'
ctk.set_appearance_mode('dark')
ctk.set_default_color_theme('blue')

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('NEXO Acadêmico v4.6 • Central de estudos')
        self.geometry('1200x790'); self.minsize(990,690); self.configure(fg_color=BG)
        self.commands=queue.Queue(); self.events=queue.Queue()
        self.worker=Worker(self.commands,self.events,OUTPUT)
        self.worker_thread=threading.Thread(target=self.worker.loop,daemon=True)
        self.worker_thread.start()
        self.last_folder=None; self.collecting=False; self.batch_running=False; self.active='Visão geral'
        self.catalog_entries=[];self.catalog_map={};self.batch_items=[]
        self.course=ctk.StringVar(value='Engenharia de Software')
        self.subject=ctk.StringVar(value=COURSES['Engenharia de Software'][0])
        self.mode=ctk.StringVar(value='Aula completa (8 seções)')
        self.expand=ctk.BooleanVar(value=True)
        self.lesson_title=ctk.StringVar(value='')
        self.sync_url=ctk.StringVar(value=DEFAULT_URL)
        self.sync_user=ctk.StringVar(value='admin')
        self.sync_password=ctk.StringVar(value='')
        self.sync_enabled=ctk.BooleanVar(value=False)
        self.sync_queue=queue.Queue()
        threading.Thread(target=self.library_worker,daemon=True).start()
        self.create_ui()
        self.show_page('Visão geral')
        self.after(150,self.poll_events)
        self.protocol('WM_DELETE_WINDOW',self.close)

    def label(self,parent,text,size=13,color=TEXT,weight='normal',**kw):
        return ctk.CTkLabel(parent,text=text,font=ctk.CTkFont(family='Segoe UI',size=size,weight=weight),text_color=color,**kw)

    def panel(self,parent):
        return ctk.CTkFrame(parent,fg_color=PANEL,corner_radius=15,border_width=1,border_color=BORDER)

    def heading(self,parent,title,subtitle):
        self.label(parent,title,size=26,weight='bold').pack(anchor='w',pady=(10,4))
        self.label(parent,subtitle,size=12,color=MUTED,wraplength=800,justify='left').pack(anchor='w',pady=(0,22))

    def create_ui(self):
        self.grid_columnconfigure(1,weight=1); self.grid_rowconfigure(0,weight=1)
        self.side=ctk.CTkFrame(self,fg_color=PANEL,corner_radius=0,width=230)
        self.side.grid(row=0,column=0,sticky='nsew');self.side.grid_propagate(False)
        self.label(self.side,'◈',size=43,color=TEAL).pack(anchor='w',padx=24,pady=(23,0))
        self.label(self.side,'NEXO',size=29,weight='bold').pack(anchor='w',padx=24)
        self.label(self.side,'ACADÊMICO  /  WINDOWS',size=10,color=TEAL,weight='bold').pack(anchor='w',padx=25,pady=(0,33))
        self.label(self.side,'MENU PRINCIPAL',size=10,color=MUTED,weight='bold').pack(anchor='w',padx=25,pady=(0,12))
        self.nav={}
        for name,icon in [('Visão geral','▦'),('Coleta de aulas','▤'),('Catálogo de aulas','◫'),('Arquivos e resumos','▧'),('Biblioteca na VPS','⇄'),('Monitor da execução','◉')]:
            btn=ctk.CTkButton(self.side,text=f'{icon}  {name}',anchor='w',height=44,corner_radius=9,
                font=ctk.CTkFont(size=13),command=lambda n=name:self.show_page(n))
            btn.pack(fill='x',padx=13,pady=3)
            self.nav[name]=btn
        self.label(self.side,'PLATAFORMA',size=10,color=MUTED,weight='bold').pack(side='bottom',anchor='w',padx=25,pady=(0,30))
        self.label(self.side,'Estude Sem Fronteiras',size=12,color=TEXT).pack(side='bottom',anchor='w',padx=25,pady=(0,6))
        self.host=ctk.CTkFrame(self,fg_color=BG,corner_radius=0)
        self.host.grid(row=0,column=1,sticky='nsew');self.host.grid_columnconfigure(0,weight=1);self.host.grid_rowconfigure(0,weight=1)
        self.pages={}
        for n in self.nav:
            frame=ctk.CTkScrollableFrame(self.host,fg_color=BG,corner_radius=0)
            self.pages[n]=frame
        self.build_overview();self.build_collection();self.build_catalog();self.build_files();self.build_library_sync();self.build_monitor()
        self.load_catalog()

    def show_page(self,name):
        for n,f in self.pages.items():
            f.grid_forget()
            self.nav[n].configure(fg_color=PANEL2 if n==name else 'transparent',hover_color=PANEL2,
                                  text_color=TEXT if n==name else MUTED)
        self.pages[name].grid(row=0,column=0,sticky='nsew',padx=28,pady=16)
        self.active=name
        if name in ('Arquivos e resumos','Visão geral'):self.refresh_files()

    def build_overview(self):
        root=self.pages['Visão geral']
        self.heading(root,'Seu centro de estudos','Acompanhe suas pós-graduações e acesse as ferramentas do NEXO.')
        cards=ctk.CTkFrame(root,fg_color='transparent');cards.pack(fill='x',pady=(0,16))
        self.stats=[]
        for title,val,description in [('Pós-graduações','4','Cursos cadastrados'),('Disciplinas','9','Grade conhecida de Engenharia de Software'),('Coletas','0','Sessões salvas localmente')]:
            p=self.panel(cards);p.pack(side='left',fill='both',expand=True,padx=(0,10))
            self.label(p,title,size=12,color=MUTED).pack(anchor='w',padx=17,pady=(14,0))
            number=self.label(p,val,size=28,color=TEAL,weight='bold');number.pack(anchor='w',padx=17)
            self.label(p,description,size=10,color=MUTED,wraplength=200,justify='left').pack(anchor='w',padx=17,pady=(0,14))
            self.stats.append(number)
        p=self.panel(root);p.pack(fill='x',pady=8)
        self.label(p,'Acesso rápido',size=19,weight='bold').pack(anchor='w',padx=20,pady=(16,10))
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(anchor='w',padx=20,pady=(0,20))
        ctk.CTkButton(row,text='Abrir coleta de aulas',command=lambda:self.show_page('Coleta de aulas'),fg_color=TEAL,text_color='#07252A',height=40).pack(side='left',padx=(0,10))
        ctk.CTkButton(row,text='Consultar arquivos',command=lambda:self.show_page('Arquivos e resumos'),fg_color=BLUE,height=40).pack(side='left')
        p2=self.panel(root);p2.pack(fill='x',pady=8)
        self.label(p2,'Cursos cadastrados',size=19,weight='bold').pack(anchor='w',padx=20,pady=(16,10))
        for c,subs in COURSES.items():
            row=ctk.CTkFrame(p2,fg_color=PANEL2,corner_radius=8);row.pack(fill='x',padx=20,pady=4)
            self.label(row,c,size=13).pack(side='left',padx=12,pady=11)
            self.label(row,f'{len(subs)} disciplinas cadastradas' if subs else 'Disciplinas ainda não mapeadas',size=11,color=MUTED).pack(side='right',padx=12)
        ctk.CTkFrame(p2,fg_color='transparent',height=10).pack()

    def build_collection(self):
        root=self.pages['Coleta de aulas']
        self.heading(root,'Coleta de aulas','Selecione o curso e a tarefa. Abra a aula no navegador; o NEXO tenta percorrer suas seções.')
        p=self.panel(root);p.pack(fill='x',pady=(0,16))
        grid=ctk.CTkFrame(p,fg_color='transparent');grid.pack(fill='x',padx=22,pady=20)
        grid.grid_columnconfigure((0,1),weight=1)
        self.label(grid,'PÓS-GRADUAÇÃO',size=11,color=MUTED).grid(row=0,column=0,sticky='w')
        self.label(grid,'DISCIPLINA',size=11,color=MUTED).grid(row=0,column=1,sticky='w',padx=(12,0))
        self.course_menu=ctk.CTkOptionMenu(grid,values=list(COURSES),variable=self.course,command=self.change_course,fg_color=PANEL2,button_color='#28476A',height=42)
        self.course_menu.grid(row=1,column=0,sticky='ew',pady=(7,15))
        self.subject_menu=ctk.CTkOptionMenu(grid,values=COURSES[self.course.get()],variable=self.subject,command=self.change_subject,fg_color=PANEL2,button_color='#28476A',height=42)
        self.subject_menu.grid(row=1,column=1,sticky='ew',padx=(12,0),pady=(7,15))
        self.subject_entry=ctk.CTkEntry(grid,textvariable=self.subject,placeholder_text='Nome da disciplina',height=42)
        self.label(grid,'TÍTULO DA AULA (COLETA INDIVIDUAL)',size=11,color=MUTED).grid(row=4,column=0,columnspan=2,sticky='w')
        self.lesson_combo=ctk.CTkComboBox(grid,variable=self.lesson_title,values=self.lesson_options(),height=42,fg_color=PANEL2)
        self.lesson_combo.grid(row=5,column=0,columnspan=2,sticky='ew',pady=(5,12))
        self.label(grid,'TAREFA',size=11,color=MUTED).grid(row=2,column=0,sticky='w')
        ctk.CTkOptionMenu(grid,values=['Aula completa (8 seções)','Tela atual'],variable=self.mode,fg_color=PANEL2,button_color='#28476A',height=42).grid(row=3,column=0,sticky='ew',pady=(7,12))
        ctk.CTkCheckBox(grid,text='Abrir conteúdo expansível',variable=self.expand,fg_color=TEAL,text_color=TEXT).grid(row=3,column=1,padx=15,sticky='w')
        self.subject_hint=self.label(p,'Nas demais pós-graduações, o nome da disciplina poderá ser informado manualmente.',size=11,color=MUTED)
        self.subject_hint.pack(anchor='w',padx=22,pady=(0,8))
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(anchor='w',padx=22,pady=(0,20))
        ctk.CTkButton(row,text='1  Abrir navegador',command=lambda:self.enqueue('open'),fg_color=BLUE,height=43).pack(side='left',padx=(0,8))
        ctk.CTkButton(row,text='2  Sincronizar aba',command=lambda:self.enqueue('sync'),fg_color=PANEL2,height=43).pack(side='left',padx=(0,8))
        self.go=ctk.CTkButton(row,text='▶  Iniciar coleta',command=self.collect,fg_color=TEAL,text_color='#082827',height=43)
        self.go.pack(side='left',padx=(0,8))
        self.stop_btn=ctk.CTkButton(row,text='■  Parar',command=self.stop_collect,fg_color='#773C49',height=43,state='disabled',width=90)
        self.stop_btn.pack(side='left')
        status=self.panel(root);status.pack(fill='x')
        self.label(status,'Estado da coleta',size=18,weight='bold').pack(anchor='w',padx=20,pady=(17,7))
        self.status=self.label(status,'Pronto para começar.',size=12,color=TEAL,wraplength=760,justify='left')
        self.status.pack(anchor='w',padx=20,pady=(0,10))
        self.progress=ctk.CTkProgressBar(status,progress_color=TEAL,fg_color=PANEL2,height=8)
        self.progress.pack(fill='x',padx=20,pady=(0,14));self.progress.set(0)
        ctk.CTkButton(status,text='Abrir última coleta',command=self.open_results,fg_color=PANEL2).pack(anchor='w',padx=20,pady=(0,18))

    def build_catalog(self):
        root=self.pages['Catálogo de aulas']
        self.heading(root,'Catálogo de aulas','Abra as grades das disciplinas nas abas do navegador e clique em Mapear abas abertas.')
        p=self.panel(root);p.pack(fill='x',pady=(0,15))
        self.label(p,'Descoberta assistida de aulas',size=18,weight='bold').pack(anchor='w',padx=20,pady=(18,8))
        self.label(p,'A descoberta lê links visíveis em todas as abas abertas da plataforma. Não abre links nem envia formulários.',size=12,color=MUTED,wraplength=780,justify='left').pack(anchor='w',padx=20,pady=(0,15))
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(anchor='w',padx=20,pady=(0,15))
        ctk.CTkButton(row,text='Abrir navegador',command=lambda:self.enqueue('open'),fg_color=BLUE,height=40).pack(side='left',padx=(0,8))
        ctk.CTkButton(row,text='Mapear abas abertas',command=lambda:self.enqueue('discover'),fg_color=TEAL,text_color='#07252A',height=40).pack(side='left')
        self.catalog_status=self.label(p,'Catálogo não carregado.',color=MUTED,size=12,wraplength=790,justify='left')
        self.catalog_status.pack(anchor='w',padx=20,pady=(0,18))
        p2=self.panel(root);p2.pack(fill='x')
        self.label(p2,'Links identificados',size=18,weight='bold').pack(anchor='w',padx=20,pady=(18,10))
        self.catalog_menu=ctk.CTkOptionMenu(p2,values=['Nenhum link mapeado'],fg_color=PANEL2,button_color='#28476A',height=42)
        self.catalog_menu.pack(fill='x',padx=20,pady=(0,12))
        self.catalog_url=self.label(p2,'',size=11,color=MUTED,wraplength=810,justify='left')
        self.catalog_url.pack(anchor='w',padx=20,pady=(0,12))
        actions=ctk.CTkFrame(p2,fg_color='transparent');actions.pack(anchor='w',padx=20,pady=(0,12))
        ctk.CTkButton(actions,text='Abrir link selecionado',command=self.open_catalog_entry,fg_color=BLUE,height=42).pack(side='left',padx=(0,8))
        ctk.CTkButton(actions,text='+ Adicionar à fila',command=self.add_to_batch,fg_color=TEAL,text_color='#082827',height=42).pack(side='left')
        self.label(p2,'FILA DE AULAS (SELEÇÃO MANUAL)',size=12,color=MUTED,weight='bold').pack(anchor='w',padx=20,pady=(8,6))
        self.batch_text=ctk.CTkTextbox(p2,height=105,fg_color='#0B1426',text_color=TEXT)
        self.batch_text.pack(fill='x',padx=20,pady=(0,8));self.batch_text.configure(state='disabled')
        self.batch_hint=self.label(p2,'0 aulas selecionadas (máximo 30). Evite links que não sejam aulas.',size=11,color=MUTED)
        self.batch_hint.pack(anchor='w',padx=20,pady=(0,10))
        self.resume_batch=ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(p2,text='Retomar automaticamente: pular somente aulas coletadas por completo',variable=self.resume_batch,text_color=TEXT).pack(anchor='w',padx=20,pady=(0,12))
        controls=ctk.CTkFrame(p2,fg_color='transparent');controls.pack(anchor='w',padx=20,pady=(0,20))
        self.batch_start=ctk.CTkButton(controls,text='▶ Coletar fila selecionada',command=self.start_batch,fg_color=TEAL,text_color='#082827',height=40)
        self.batch_start.pack(side='left',padx=(0,8))
        ctk.CTkButton(controls,text='Retirar última',command=self.remove_batch_last,fg_color=PANEL2,height=40).pack(side='left',padx=(0,8))
        ctk.CTkButton(controls,text='Limpar fila',command=self.clear_batch,fg_color=PANEL2,height=40).pack(side='left',padx=(0,8))
        ctk.CTkButton(controls,text='Interromper',command=self.stop_collect,fg_color='#773C49',height=40).pack(side='left')
        self.catalog_menu.configure(command=self.catalog_selected)

    def load_catalog(self):
        target=OUTPUT/'catalogo_aulas.json'
        if target.exists():
            try:self.apply_catalog(json.loads(target.read_text(encoding='utf-8')).get('entries',[]))
            except (OSError,ValueError,TypeError) as e:self.append(f'Catálogo anterior não carregado: {e}')

    def apply_catalog(self,entries):
        self.catalog_entries=entries
        mapping={}
        for i,item in enumerate(entries):
            title=item.get('title','Sem título')
            mapping[f'{i+1:03d}  {title[:98]}']=item.get('url','')
        self.catalog_map=mapping
        if mapping:
            self.catalog_menu.configure(values=list(mapping),state='normal')
            self.catalog_menu.set(next(iter(mapping)))
            self.catalog_selected(next(iter(mapping)))
        else:
            self.catalog_menu.configure(values=['Nenhum link mapeado'],state='disabled')
            self.catalog_menu.set('Nenhum link mapeado');self.catalog_url.configure(text='')
        self.catalog_status.configure(text=f'{len(mapping)} links identificados. Alguns podem ser links gerais, não aulas; confira o título antes de abrir.')

    def catalog_selected(self,choice):
        self.catalog_url.configure(text=self.catalog_map.get(choice,''))

    def open_catalog_entry(self):
        url=self.catalog_map.get(self.catalog_menu.get())
        if url:self.commands.put({'action':'navigate','url':url});self.append('Abertura de link solicitado no catálogo.')
        else:self.append('Selecione um link válido para abrir.')

    def render_batch(self):
        self.batch_text.configure(state='normal')
        self.batch_text.delete('1.0','end')
        for i,item in enumerate(self.batch_items,1):
            self.batch_text.insert('end',f'{i:02d}  {item["title"]}\n')
        self.batch_text.configure(state='disabled')
        self.batch_hint.configure(text=f'{len(self.batch_items)} aulas selecionadas (máximo 30).')

    def add_to_batch(self):
        from engine import prepare_queue
        url=self.catalog_map.get(self.catalog_menu.get())
        if not url:return
        candidate={'title':self.catalog_menu.get().split('  ',1)[-1], 'url':url}
        validated=prepare_queue(self.batch_items+[candidate])
        if len(validated)==len(self.batch_items):
            self.append('Link duplicado, inseguro ou limite de 30 aulas atingido.');return
        self.batch_items=validated
        self.render_batch()

    def remove_batch_last(self):
        if self.batch_items:self.batch_items.pop();self.render_batch()

    def clear_batch(self):
        self.batch_items=[];self.render_batch()

    def start_batch(self):
        if not self.subject.get().strip():
            self.append('Informe o nome da disciplina antes de coletar a fila.');return
        if self.collecting or not self.batch_items:
            self.append('Há uma coleta em andamento ou a fila está vazia.');return
        self.collecting=True;self.worker.stopped=False
        self.go.configure(state='disabled');self.stop_btn.configure(state='normal')
        self.batch_start.configure(state='disabled')
        self.progress.set(0)
        self.commands.put({'action':'batch','entries':list(self.batch_items),'course':self.course.get(),
                           'subject':self.subject.get(),'expand':self.expand.get(),'resume':self.resume_batch.get()})
        self.append(f'Fila solicitada: {len(self.batch_items)} links, sem envio de avaliações.')
        self.show_page('Monitor da execução')

    def build_files(self):
        root=self.pages['Arquivos e resumos']
        self.heading(root,'Arquivos e resumos','Consulte coletas já realizadas. Escolha uma sessão e abra seu índice, resumo, pendências ou diagnóstico.')
        p=self.panel(root);p.pack(fill='x',pady=(0,16))
        self.label(p,'Coletas disponíveis',size=18,weight='bold').pack(anchor='w',padx=20,pady=(17,8))
        self.file_menu=ctk.CTkOptionMenu(p,values=['Nenhuma coleta encontrada'],command=self.select_folder,fg_color=PANEL2,button_color='#28476A',height=40)
        self.file_menu.pack(fill='x',padx=20,pady=(0,12))
        self.file_description=self.label(p,'',size=11,color=MUTED,wraplength=790,justify='left')
        self.file_description.pack(anchor='w',padx=20,pady=(0,12))
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(anchor='w',padx=20,pady=(0,15))
        for name,callback in [('Atualizar',self.refresh_files),('Abrir pasta',self.open_selected_folder),('Índice HTML',lambda:self.open_selected_file('indice.html')),('Resumo',lambda:self.open_selected_file('resumo_preliminar.md'))]:
            ctk.CTkButton(row,text=name,command=callback,fg_color=PANEL2,width=110,height=37).pack(side='left',padx=(0,7))
        row2=ctk.CTkFrame(p,fg_color='transparent');row2.pack(anchor='w',padx=20,pady=(0,10))
        for name,path in [('Pendências','pendencias.txt'),('Diagnóstico','diagnostico.json'),('Resumo IA','resumo_ia.md')]:
            ctk.CTkButton(row2,text=name,command=lambda f=path:self.open_selected_file(f),fg_color=PANEL2,width=126,height=37).pack(side='left',padx=(0,7))
        airow=ctk.CTkFrame(p,fg_color='transparent');airow.pack(anchor='w',padx=20,pady=(0,20))
        self.ai_model=ctk.StringVar(value='qwen2.5:3b')
        self.label(airow,'Modelo IA local:',size=12,color=MUTED).pack(side='left',padx=(0,8))
        ctk.CTkEntry(airow,textvariable=self.ai_model,width=145).pack(side='left',padx=(0,8))
        ctk.CTkButton(airow,text='Gerar resumo com IA local',command=self.start_ai,fg_color=TEAL,text_color='#082827',width=200).pack(side='left')
        self.label(p,'Requer Ollama instalado no Windows e modelo baixado. Conteúdo enviado só ao servidor local 127.0.0.1.',size=11,color=MUTED,wraplength=770).pack(anchor='w',padx=20,pady=(0,18))
        self.folder_options={};self.selected_folder=None
        self.label(root,'Os resumos da coleta são extrativos. Não substituem a verificação de imagens e materiais de aula.',size=12,color=MUTED,wraplength=790,justify='left').pack(anchor='w',pady=8)

    def build_library_sync(self):
        root=self.pages['Biblioteca na VPS']
        self.heading(root,'Biblioteca na VPS','Envie o texto das aulas e os resumos para a biblioteca privada. Nenhum cookie, captura, senha acadêmica ou arquivo de sessão será transferido.')
        p=self.panel(root);p.pack(fill='x',pady=(0,16))
        grid=ctk.CTkFrame(p,fg_color='transparent');grid.pack(fill='x',padx=20,pady=20)
        grid.grid_columnconfigure(0,weight=1)
        for idx,(label,var,masked) in enumerate((('ENDEREÇO DA BIBLIOTECA',self.sync_url,False),('USUÁRIO NEXO WEB',self.sync_user,False),('SENHA NEXO WEB (somente nesta sessão)',self.sync_password,True))):
            self.label(grid,label,size=11,color=MUTED).grid(row=2*idx,column=0,sticky='w')
            ctk.CTkEntry(grid,textvariable=var,show='*' if masked else '',height=40).grid(row=2*idx+1,column=0,sticky='ew',pady=(5,12))
        ctk.CTkCheckBox(grid,text='Sincronizar automaticamente após cada coleta',variable=self.sync_enabled,fg_color=TEAL).grid(row=6,column=0,sticky='w',pady=10)
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(anchor='w',padx=20,pady=(0,15))
        ctk.CTkButton(row,text='Testar conexão',command=self.test_library,fg_color=BLUE,height=38).pack(side='left',padx=(0,8))
        ctk.CTkButton(row,text='Sincronizar coletas locais',command=self.sync_existing,fg_color=TEAL,text_color='#082827',height=38).pack(side='left')
        self.sync_status=self.label(p,'Aguardando configuração. A senha da biblioteca não será salva em arquivo.',color=MUTED,wraplength=760,justify='left')
        self.sync_status.pack(anchor='w',padx=20,pady=(0,20))
        self.label(root,'Sem domínio: mantenha aberto o túnel SSH para 127.0.0.1:18095. Com domínio, use HTTPS. As coletas ficam salvas localmente mesmo quando a VPS estiver inacessível.',size=12,color=MUTED,wraplength=790,justify='left').pack(anchor='w',pady=8)

    def library_config(self):
        return {"url":endpoint(self.sync_url.get()),"user":self.sync_user.get(),"password":self.sync_password.get()}

    def enqueue_library(self,action,folders=None):
        try:
            config=self.library_config()
            if not config['user'].strip() or not config['password']:
                raise ValueError('Informe usuário e senha da biblioteca NEXO Web.')
        except ValueError as exc:
            self.sync_status.configure(text=str(exc),text_color=AMBER);self.append(str(exc));return
        self.sync_status.configure(text='Sincronização enfileirada…',text_color=TEAL)
        self.sync_queue.put((action,config,list(folders or [])))

    def test_library(self):
        self.enqueue_library('test')

    def sync_existing(self):
        if not self.collection_folders():
            self.sync_status.configure(text='Nenhuma coleta local encontrada.',text_color=AMBER);return
        self.enqueue_library('sync',self.collection_folders())

    def library_worker(self):
        while True:
            action,config,folders=self.sync_queue.get()
            if action=='exit':break
            try:
                if action=='test':
                    result=library_request(config,'/api/sync-status')
                    if result.get('protocol')!=1:raise ValueError('Versão incompatível da biblioteca.')
                    self.events.put({'kind':'sync_ok','message':'Biblioteca conectada e autenticada.'})
                else:
                    ok=0;failed=0
                    # One failure never discards a local collection; later retries are idempotent.
                    for folder in folders:
                        try:
                            result=sync_collection(config,folder);ok+=1
                            self.events.put({'kind':'sync_ok','message':f"Resumo salvo na VPS (ID {result['summary_id']}; {result['sections_saved']} seções)."})
                        except Exception as exc:
                            failed+=1
                            self.events.put({'kind':'sync_error','message':f'Coleta local preservada: {str(exc)[:180] if isinstance(exc,ValueError) else type(exc).__name__}.'})
                    self.events.put({'kind':'sync_error' if failed else 'sync_ok','message':f'Biblioteca: {ok} sincronizada(s), {failed} pendente(s).'})
            except Exception as exc:
                self.events.put({'kind':'sync_error','message':str(exc)[:180] if isinstance(exc,ValueError) else 'Falha de conexão à biblioteca.'})

    def build_monitor(self):
        root=self.pages['Monitor da execução']
        self.heading(root,'Monitor da execução','Histórico de eventos desta sessão e progresso da coleta atual.')
        p=self.panel(root);p.pack(fill='both',expand=True)
        row=ctk.CTkFrame(p,fg_color='transparent');row.pack(fill='x',padx=20,pady=(17,10))
        self.monitor_status=self.label(row,'Aguardando comandos.',size=12,color=TEAL)
        self.monitor_status.pack(side='left')
        ctk.CTkButton(row,text='Limpar registros',command=self.clear_log,fg_color=PANEL2,width=130).pack(side='right')
        self.log=ctk.CTkTextbox(p,height=350,fg_color='#091324',text_color='#B9CDE3',font=ctk.CTkFont(family='Consolas',size=12),state='disabled')
        self.log.pack(fill='both',expand=True,padx=20,pady=(0,15))
        ctk.CTkButton(p,text='Ver arquivos gerados',command=lambda:self.show_page('Arquivos e resumos'),fg_color=BLUE).pack(anchor='w',padx=20,pady=(0,20))
        self.append('NEXO iniciado. Aguardando ação do usuário.')

    def change_course(self,value):
        options=COURSES.get(value,[])
        if options:
            self.subject_entry.grid_remove()
            self.subject_menu.grid()
            self.subject_menu.configure(values=options)
            self.subject.set(options[0])
        else:
            self.subject_menu.grid_remove()
            self.subject.set('')
            self.subject_entry.grid(row=1,column=1,sticky='ew',padx=(12,0),pady=(7,15))
        self.change_subject(self.subject.get())

    def lesson_options(self):
        try:
            catalog=json.loads((ROOT/'web'/'syllabus.json').read_text(encoding='utf-8'))
            subject=next((d for d in catalog.get(self.course.get(),[]) if d['name'].casefold()==self.subject.get().casefold()),None)
            return subject['lessons'] if subject else ['']
        except (OSError,ValueError,KeyError,TypeError):return ['']

    def change_subject(self,value):
        self.lesson_title.set('')
        self.lesson_combo.configure(values=self.lesson_options())

    def enqueue(self,action):
        self.commands.put({'action':action})
        self.append('Comando: '+{'open':'abrir navegador','sync':'sincronizar aba','discover':'mapear links das abas abertas'}.get(action,action))

    def collect(self):
        if self.collecting:return
        if not self.subject.get().strip() or not self.lesson_title.get().strip():
            self.status.configure(text='Informe a disciplina e selecione ou digite o título da aula.',text_color=AMBER)
            return
        self.collecting=True;self.worker.stopped=False
        self.progress.set(0);self.go.configure(state='disabled');self.stop_btn.configure(state='normal')
        self.status.configure(text='Iniciando coleta...',text_color=TEAL)
        self.commands.put({'action':'collect','mode':'Tela atual' if self.mode.get()=='Tela atual' else 'Aula completa',
                           'course':self.course.get(),'subject':self.subject.get(), 'expand':self.expand.get(),'lesson_title':self.lesson_title.get().strip()})
        self.append(f'Coleta solicitada: {self.course.get()} / {self.subject.get()}')

    def stop_collect(self):
        # É necessário sinalizar diretamente: a fila de comandos é processada após a coleta.
        self.worker.stopped=True
        self.append('Interrupção solicitada; encerrando após o passo atual.')
        self.stop_btn.configure(state='disabled')

    def append(self,message):
        self.log.configure(state='normal')
        self.log.insert('end',f'[{datetime.now():%H:%M:%S}] {message}\n')
        self.log.see('end');self.log.configure(state='disabled')

    def clear_log(self):
        self.log.configure(state='normal');self.log.delete('1.0','end');self.log.configure(state='disabled')

    def poll_events(self):
        try:
            while True:
                evt=self.events.get_nowait();kind=evt.get('kind');message=evt.get('message','')
                self.append(message)
                if kind in ('status','error','done','partial','failed','ai_done'):
                    self.monitor_status.configure(text=message,text_color=AMBER if kind in ('error','failed','partial') else TEAL)
                    self.status.configure(text=message,text_color=AMBER if kind in ('error','failed','partial') else TEAL)
                if kind in ('sync_ok','sync_error'):
                    self.sync_status.configure(text=message,text_color=AMBER if kind=='sync_error' else TEAL)
                if kind in ('done','partial') and evt.get('count',0)>0 and evt.get('folder') and self.sync_enabled.get():
                    self.enqueue_library('sync',[Path(evt['folder'])])
                if kind=='catalog':self.apply_catalog(evt.get('entries',[]))
                if kind=='progress' and not getattr(self,'batch_running',False):self.progress.set(max(0,min(1,evt.get('value',0))))
                if kind=='batch_progress':
                    self.batch_running=True
                    self.monitor_status.configure(text=message)
                    self.progress.set(max(0,min(1,(evt.get('index',1)-1)/max(1,evt.get('total',1)))))
                if kind=='batch_done':
                    self.batch_running=False;self.collecting=False
                    self.go.configure(state='normal');self.stop_btn.configure(state='disabled')
                    self.batch_start.configure(state='normal')
                    self.progress.set(evt.get('processed',0)/max(1,evt.get('total',1)))
                    self.monitor_status.configure(text=message)
                if kind in ('done','partial','failed'):
                    self.last_folder=evt.get('folder')
                    if not self.batch_running:
                        self.collecting=False
                        self.go.configure(state='normal');self.stop_btn.configure(state='disabled')
                        self.progress.set(min(1,evt.get('count',0)/(1 if self.mode.get()=='Tela atual' else 8)))
                    self.refresh_files()
                if kind=='error':
                    if not self.batch_running:
                        self.collecting=False;self.go.configure(state='normal');self.stop_btn.configure(state='disabled')
        except queue.Empty:pass
        if self.winfo_exists():self.after(150,self.poll_events)

    def collection_folders(self):
        root=OUTPUT/'coletas'
        if not root.exists():return []
        return sorted((p for p in root.glob('*/*/*') if p.is_dir()),key=lambda x:x.stat().st_mtime,reverse=True)

    def refresh_files(self):
        folders=self.collection_folders()
        self.stats[2].configure(text=str(len(folders)))
        mapping={}
        for p in folders:
            rel=p.relative_to(OUTPUT/'coletas')
            display=' / '.join(rel.parts)
            mapping[display]=p
        self.folder_options=mapping
        if folders:
            self.file_menu.configure(values=list(mapping),state='normal')
            selection=next((n for n,p in mapping.items() if p==self.selected_folder),next(iter(mapping)))
            self.file_menu.set(selection);self.select_folder(selection)
        else:
            self.selected_folder=None
            self.file_menu.configure(values=['Nenhuma coleta encontrada'],state='disabled')
            self.file_menu.set('Nenhuma coleta encontrada')
            self.file_description.configure(text='Faça uma coleta para criar os primeiros arquivos.')

    def select_folder(self,name):
        self.selected_folder=self.folder_options.get(name)
        if self.selected_folder:
            available=[x for x in ('indice.html','resumo_preliminar.md','resumo_ia.md','pendencias.txt','diagnostico.json','manifesto.json','sincronizacao.json') if (self.selected_folder/x).exists()]
            self.file_description.configure(text=f'Arquivos: {", ".join(available) if available else "Nenhum relatório gerado"}')

    def open_path(self,path):
        if not path.exists():
            self.append(f'Arquivo não encontrado: {path.name}');return
        try:
            if os.name=='nt':os.startfile(str(path))
            else:self.append(f'Arquivo disponível: {path}')
        except Exception as e:self.append(f'Falha ao abrir {path.name}: {e}')

    def start_ai(self):
        if not self.selected_folder:
            self.append('Selecione uma coleta em Arquivos e resumos.');return
        self.commands.put({'action':'ai_summary','folder':str(self.selected_folder),'model':self.ai_model.get().strip() or 'qwen2.5:3b'})
        self.append('Resumo com IA local solicitado. Os materiais não serão enviados a serviços externos.')

    def open_selected_folder(self):
        if self.selected_folder:self.open_path(self.selected_folder)
        else:self.append('Não há coleta selecionada.')

    def open_selected_file(self,name):
        if self.selected_folder:self.open_path(self.selected_folder/name)
        else:self.append('Não há coleta selecionada.')

    def open_results(self):
        if self.last_folder:self.open_path(Path(self.last_folder))
        else:self.show_page('Arquivos e resumos')

    def close(self):
        self.worker.stopped=True
        self.commands.put({'action':'exit'})
        self.sync_queue.put(('exit',{},[]))
        self.destroy()

if __name__=='__main__':
    App().mainloop()
