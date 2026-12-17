#!/usr/bin/env python3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import socket
from interactive import Console
import requirements_gui
import updater
requirements_gui.refresh_path()
requirements_gui.load_runtime()
import json, pathlib, subprocess, threading, queue, shutil, os, sys, shlex, concurrent.futures, re, time
ROOT=pathlib.Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
CONFIG=ROOT/'devices.json'
DEFAULT={'devices':[], 'commands':{'Uptime':'uptime','Memory':'free -h','Disk usage':'df -h','Hostname':'hostname','Running services':'systemctl list-units --type=service --state=running --no-pager','Updates':'apt list --upgradable','Drives':'lsblk','Docker':'docker ps','Kernel':'uname -r'},'history':[]}
class App:
 def __init__(self,r):
  self.r=r; r.title('Remote Command Manager v'+updater.VERSION+''); r.geometry('1050x720'); r.minsize(760,520)
  self.data=json.loads(json.dumps(DEFAULT)); self.events=queue.Queue(); self.procs={}; self.lock=threading.Lock(); self.stop=threading.Event(); self.busy=False; self.outputs={}; self.checked=set(); self.status={}; self.results={}
  try:
   if CONFIG.exists(): self.data.update(json.loads(CONFIG.read_text()))
  except Exception as e: messagebox.showerror('Configuration',str(e))
  self.sudo_consoles=[]
  self.pending_sudo={}
  self.update_checked=False
  if os.environ.get('RCM_SMOKE_TEST')!='1':r.after(750,lambda:updater.startup(self))
  self.console=None; self.mode=tk.StringVar(value='Automatic'); self.theme=tk.StringVar(value='Light'); self.group=tk.StringVar(value='All devices'); self.summary=tk.StringVar(value='Ready'); self.build(); self.refresh(); r.after(80,self.poll); r.protocol('WM_DELETE_WINDOW',self.close)
 def save(self):
  try:
   tmp=CONFIG.with_suffix('.tmp'); tmp.write_text(json.dumps(self.data,indent=2)); tmp.replace(CONFIG)
  except OSError as e: messagebox.showerror('Cannot save configuration',str(e))
 def build(self):
  r=self.r; menu=tk.Menu(r); r.config(menu=menu)
  def m(title,items):
   a=tk.Menu(menu,tearoff=False); menu.add_cascade(label=title,menu=a)
   for label,fn in items: a.add_command(label=label,command=fn)
  m('File',[('Import configuration',self.import_cfg),('Export configuration',self.export_cfg),('Exit',self.close)])
  m('Devices',[('Add device',lambda:self.edit()),('Edit device',lambda:self.edit(True)),('Remove device',self.remove),('Test selected connections',lambda:self.run(True)),('Discover devices',self.discover)])
  m('Commands',[('Interactive terminals',self.open_console),('Run command',self.run),('Saved commands',self.saved),('History',self.history)])
  m('SSH Keys',[('Generate key',self.keygen),('Install public key',self.install_key),('Test authentication',lambda:self.run(True))])
  m('Tools',[('Check requirements',self.requirements),('Install requirements',self.install_requirements),('Save log',self.log),('Check for updates',lambda:updater.check(self)),('Trusted publisher',lambda:updater.publisher_menu(self.r)),('Security status',self.security_status)])
  m('Settings',[('Light theme',lambda:self.choose_theme(False)),('Dark theme',lambda:self.choose_theme(True))])
  m('Help',[('About',lambda:messagebox.showinfo('About','Remote Command Manager v'+updater.VERSION+'\nLocal SSH administration • no cloud account'))])
  top=ttk.Frame(r,padding=12); top.pack(fill='x'); ttk.Label(top,text='Remote Command Manager',font=('TkDefaultFont',20,'bold')).pack(side='left')
  info=ttk.Frame(top); info.pack(side='right')
  ttk.Label(info,text='v'+updater.VERSION+'  |  Portable').grid(row=0,column=0,sticky='e')
  self.update_label=ttk.Label(info)
  self.update_label.grid(row=1,column=0,sticky='e')
  self.retry=ttk.Button(info,text='Retry',command=lambda:updater.startup(self,retry=True))
  self.retry.grid(row=0,column=1,rowspan=2,padx=(8,0))
  self.update_status('checking')
  bar=ttk.Frame(r,padding=(12,0,12,8)); bar.pack(fill='x'); ttk.Label(bar,text='Connection:').pack(side='left'); ttk.Combobox(bar,textvariable=self.mode,values=['Automatic','Local network','Tailscale'],state='readonly',width=15).pack(side='left',padx=6); ttk.Label(bar,text='Group:').pack(side='left',padx=(15,0)); self.groups=ttk.Combobox(bar,textvariable=self.group,state='readonly',width=20); self.groups.pack(side='left',padx=6); self.groups.bind('<<ComboboxSelected>>',lambda e:self.refresh())
  pane=ttk.Panedwindow(r,orient='vertical'); pane.pack(fill='both',expand=True,padx=12)
  upper=ttk.Frame(pane); pane.add(upper,weight=2)
  controls=ttk.Frame(upper,padding=(0,3,0,5)); controls.pack(fill='x')
  ttk.Label(controls,text='Devices',font=('TkDefaultFont',11,'bold')).pack(side='left',padx=(0,10))
  self.device_count=tk.StringVar()
  self.selection_buttons(controls,self.select)
  ttk.Label(controls,textvariable=self.device_count).pack(side='left',padx=10)
  cols=('check','name','local','tail','user','group','status'); self.tree=ttk.Treeview(upper,columns=cols,show='headings',height=7,selectmode='browse'); self.tree.pack(fill='both',expand=True)
  for c,t,w in zip(cols,['Run','Device','LAN address','Tailscale address','User','Group','SSH status'],[82,150,150,150,90,120,120]): self.tree.heading(c,text=t); self.tree.column(c,width=w,minwidth=40,anchor='w')
  self.tree.bind('<Button-1>',self.toggle); self.tree.bind('<space>',self.toggle_space); self.tree.bind('<Double-1>',lambda e:self.toggle(e) if self.tree.identify_region(e.x,e.y)=='heading' else self.edit(True) if self.tree.identify_column(e.x)!='#1' else None)
  buttons=ttk.Frame(upper); buttons.pack(fill='x',pady=6)
  for label,fn in [('Add device',lambda:self.edit()),('Edit',lambda:self.edit(True)),('Remove',self.remove),('Test SSH',lambda:self.run(True)),('Interactive terminals',self.open_console),('Discover',self.discover)]: ttk.Button(buttons,text=label,command=fn).pack(side='left',padx=2)
  lower=ttk.Frame(pane); pane.add(lower,weight=3); ttk.Label(lower,text='Command or Bash script',font=('TkDefaultFont',11,'bold')).pack(anchor='w'); self.cmd=tk.Text(lower,height=3,wrap='word',font=('TkFixedFont',11)); self.cmd.pack(fill='x',pady=4)
  row=ttk.Frame(lower); row.pack(fill='x'); ttk.Button(row,text='Connect interactive shells',command=self.open_console).pack(side='left',padx=2); self.runbtn=ttk.Button(row,text='Run once (batch)',command=self.run); self.runbtn.pack(side='left'); self.stopbtn=ttk.Button(row,text='Stop local SSH',command=self.cancel,state='disabled'); self.stopbtn.pack(side='left',padx=4)
  for label,fn in [('Saved commands',self.saved),('Clear output',self.clear),('Save log',self.log)]: ttk.Button(row,text=label,command=fn).pack(side='left',padx=3)
  self.tabs=ttk.Notebook(lower); self.tabs.pack(fill='both',expand=True,pady=6); self.add_tab('All devices')
  footer=ttk.Frame(r,padding=8); footer.pack(fill='x'); ttk.Label(footer,textvariable=self.summary).pack(side='left'); self.progress=ttk.Progressbar(footer,length=230); self.progress.pack(side='right')
  try: dark=CONFIG.with_name('rcm-theme.txt').read_text(encoding='ascii').strip()=='Dark'
  except (OSError,UnicodeError): dark=False
  self.set_theme(dark)
 def update_status(self,state,tag=''):
  words={'checking':'Checking for updates\u2026','current':'Up to date',
         'available':'Update available '+tag,'failed':'Update check failed',
         'blocked':'Update failed'}
  self.update_label.configure(text='\u25cf  '+words[state],style=state+'.TLabel')
  if state in ('failed','blocked'):self.retry.grid()
  else:self.retry.grid_remove()
 def choose_theme(self,dark):
  import tempfile
  self.set_theme(dark)
  path=CONFIG.with_name('rcm-theme.txt')
  try:
   with tempfile.NamedTemporaryFile(mode='w',encoding='ascii',dir=path.parent,delete=False) as out:
    out.write(self.theme.get())
   try:os.replace(out.name,path)
   finally:pathlib.Path(out.name).unlink(missing_ok=True)
  except OSError as exc:
   messagebox.showwarning('Theme','Theme changed for this session only. Could not save your choice.\n'+str(exc),parent=self.r)
 def set_theme(self,dark):
  self.theme.set('Dark' if dark else 'Light'); s=ttk.Style(); s.theme_use('clam'); bg='#222b36' if dark else '#f1f4f8'; fg='#f1f5f9' if dark else '#182536'; field='#16202a' if dark else '#ffffff'; s.configure('.',background=bg,foreground=fg,font=('TkDefaultFont',10)); s.configure('TButton',padding=6,background='#42546a' if dark else '#dce6f2',foreground=fg); s.map('TButton',foreground=[('disabled','#8a94a2'),('active',fg)],background=[('active','#506780' if dark else '#c2d6ed')]); s.configure('Treeview',background=field,fieldbackground=field,foreground=fg,rowheight=26); s.configure('Treeview.Heading',font=('TkDefaultFont',10,'bold')); s.map('Treeview',background=[('selected','#305a85')],foreground=[('selected','white')]); s.configure('TCombobox',fieldbackground=field,foreground=fg); s.map('TCombobox',fieldbackground=[('readonly',field)],foreground=[('readonly',fg)]); self.r.configure(bg=bg); self.colors=(field,fg)
  for state,light,night in [('checking','#145da0','#93c5fd'),('current','#166534','#86efac'),
                            ('available','#92400e','#fdba74'),('failed','#ae2020','#fca5a5'),
                            ('blocked','#ae2020','#fca5a5')]:
   s.configure(state+'.TLabel',foreground=night if dark else light)
  s.configure('TEntry',fieldbackground=field,foreground=fg,insertcolor=fg,
              selectbackground='#305a85',selectforeground='#ffffff')
  s.map('TEntry',fieldbackground=[('!disabled',field)],foreground=[('!disabled',fg)],
        selectbackground=[('!disabled','#305a85')],selectforeground=[('!disabled','#ffffff')])
  for t in [self.cmd,*self.outputs.values()]: t.configure(bg=field,fg=fg,insertbackground=fg)
 def add_tab(self,name):
  if name in self.outputs:return
  frame=ttk.Frame(self.tabs); t=tk.Text(frame,wrap='none',font=('TkFixedFont',10),state='disabled'); y=ttk.Scrollbar(frame,command=t.yview); x=ttk.Scrollbar(frame,orient='horizontal',command=t.xview); t.configure(yscrollcommand=y.set,xscrollcommand=x.set); y.pack(side='right',fill='y'); x.pack(side='bottom',fill='x'); t.pack(fill='both',expand=True); self.tabs.add(frame,text=name); self.outputs[name]=t
  if hasattr(self,'colors'):t.configure(bg=self.colors[0],fg=self.colors[1])
 def refresh(self):
  groups=['All devices']+sorted({d.get('group','') for d in self.data['devices'] if d.get('group')}); self.groups['values']=groups
  if self.group.get() not in groups:self.group.set('All devices')
  self.tree.delete(*self.tree.get_children());
  for d in self.data['devices']:
   n=d['name'];
   if self.group.get()!='All devices' and d.get('group')!=self.group.get():continue
   self.tree.insert('', 'end', iid=n,values=('☑' if n in self.checked else '☐',n,d.get('local',''),d.get('tail',''),d['user'],d.get('group',''),self.status.get(n,'Not tested')))
  self.tree.tag_configure('ok',foreground='#16803a'); self.tree.tag_configure('bad',foreground='#d04444')
  for n in self.tree.get_children():self.tree.item(n,tags=('ok' if self.status.get(n)=='Online' else 'bad' if self.status.get(n)=='Failed' else '',))
  shown=self.tree.get_children()
  count=sum(n in self.checked for n in shown)
  self.device_count.set(f'{count} of {len(shown)} checked')
  mark='\u2611' if count and count==len(shown) else '\u25a3' if count else '\u2610'
  self.tree.heading('check',text=mark+' Run')
 def selection_buttons(self,parent,select):
  for label,on in [('Check All',True),('Uncheck All',False)]:
   ttk.Button(parent,text=label,command=lambda on=on:select(on)).pack(side='left',padx=2)
 def toggle(self,e):
  if self.tree.identify_region(e.x,e.y)=='heading' and self.tree.identify_column(e.x)=='#1':
   self.select(not all(n in self.checked for n in self.tree.get_children()))
   return 'break'
  if self.tree.identify_column(e.x)=='#1':self.flip(self.tree.identify_row(e.y)); return 'break'
 def toggle_space(self,e):
  if self.tree.selection():self.flip(self.tree.selection()[0]); return 'break'
 def flip(self,n):
  if not n:return
  if n in self.checked:self.checked.remove(n)
  else:self.checked.add(n)
  self.refresh()
 def select(self,on):
  for n in self.tree.get_children():
   if on:self.checked.add(n)
   else:self.checked.discard(n)
  self.refresh()
 def current(self):
  sel=self.tree.selection(); return next((d for d in self.data['devices'] if sel and d['name']==sel[0]),None)
 def edit(self,existing=False):
  if self.busy:return
  d=self.current() if existing else None
  if existing and not d:return messagebox.showinfo('Device','Highlight a device first.')
  w=tk.Toplevel(self.r); w.title('Device profile'); w.configure(background=self.r.cget('background')); w.transient(self.r); w.grab_set(); vals={}
  for i,(k,l,default) in enumerate([('name','Device name',''),('local','Local IP or hostname',''),('tail','Tailscale IP / DNS or routed LAN IP',''),('user','SSH username',''),('port','SSH port','22'),('key','Private key file (optional)',''),('group','Device group','')]):
   ttk.Label(w,text=l).grid(row=i,column=0,sticky='w',padx=10,pady=5); v=tk.StringVar(value=str(d.get(k,default) if d else default)); vals[k]=v; ttk.Entry(w,textvariable=v,width=48).grid(row=i,column=1,padx=10,pady=5)
   if k=='key':ttk.Button(w,text='Browse',command=lambda v=v:v.set(filedialog.askopenfilename(parent=w) or v.get())).grid(row=i,column=2)
  def apply():
   a={k:v.get().strip() for k,v in vals.items()}
   try:validate(a)
   except ValueError as e:return messagebox.showerror('Profile',str(e),parent=w)
   if any(z['name']==a['name'] and z is not d for z in self.data['devices']):return messagebox.showerror('Profile','Device name already exists.',parent=w)
   if d:self.checked.discard(d['name']); self.data['devices'].remove(d)
   self.data['devices'].append(a); self.save(); self.refresh(); w.destroy()
  ttk.Button(w,text='Save device',command=apply).grid(row=7,column=1,pady=12)
 def remove(self):
  if self.busy:return
  d=self.current()
  if d and messagebox.askyesno('Remove','Remove '+d['name']+' from this app?'):
   self.data['devices'].remove(d); self.checked.discard(d['name']); self.save(); self.refresh()
 def targets(self):return [d.copy() for d in self.data['devices'] if d['name'] in self.checked and d['name'] in self.tree.get_children()]
 def addresses(self,d,mode):
  a=[d.get('local')] if mode=='Local network' else [d.get('tail')] if mode=='Tailscale' else [d.get('local'),d.get('tail')]; return list(dict.fromkeys(x for x in a if x))
 def args(self,d,host,batch=True):
  a=['ssh','-p',str(d.get('port',22)),'-o','ConnectTimeout=6','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=2','-o','StrictHostKeyChecking=yes' if batch else 'StrictHostKeyChecking=ask']
  if batch:a+=['-o','BatchMode=yes']
  validate(d)
  if d.get('key'):
   key=pathlib.Path(os.path.expanduser(d['key']))
   if not key.is_file():raise ValueError('Private key not found: '+str(key))
   if os.name!='nt' and (key.stat().st_mode & 0o077):raise ValueError('Private key permissions too open. Use chmod 600 on the private key only.')
   a+=['-o','IdentitiesOnly=yes','-i',str(key)]
  return a+[d['user']+'@'+host]
 def run(self,test=False):
  if self.busy:return
  if not shutil.which('ssh'):return self.requirements()
  targets=self.targets(); command='hostname' if test else self.cmd.get('1.0','end').strip()
  if not targets or not command:return messagebox.showinfo('Run','Check at least one device and enter a command.')
  if not test and not messagebox.askyesno('Confirm command',f'Run on {len(targets)} device(s):\n'+', '.join(d['name'] for d in targets)+'\n\n'+command[:1200]):return
  if not test:self.data['history']=(self.data.get('history',[])+[command])[-100:]; self.save()
  self.busy=True; self.stop.clear(); self.results={}; self.runbtn.configure(state='disabled'); self.stopbtn.configure(state='normal'); self.progress.configure(maximum=len(targets),value=0); self.summary.set('Running…'); mode=self.mode.get()
  for d in targets:self.add_tab(d['name'])
  def work():
   with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:list(ex.map(lambda d:self.worker(d,mode,command,test),targets))
   self.events.put(('finish',))
  threading.Thread(target=work,daemon=True).start()
 def worker(self,d,mode,command,test):
  n=d['name']; result='Failed'; host=None
  try:
   for h in self.addresses(d,mode):
    if self.stop.is_set():break
    self.events.put(('out',n,f'Connecting to {h}…\n'))
    rc=self.execute(n,self.args(d,h)+['true'])
    if rc==0:host=h;break
   if self.stop.is_set():result='Stopped'
   elif host:
    self.events.put(('status',n,'Online'))
    args=self.args(d,host)
    if re.match(r'^sudo\s+',command) and not re.match(r'^sudo\s+(?:-n|--non-interactive)(?:\s|$)',command):
     probe=self.execute(n,args+['sudo -n true >/dev/null 2>&1'])
     if self.stop.is_set():result='Stopped';return
     if probe==255:result='SSH connection failed';return
     if probe:
      self.events.put(('sudo',n,args[:-1]+['-tt',args[-1],command]))
      result='Interactive'
      return
    rc=self.execute(n,args+[command])
    result='Stopped' if self.stop.is_set() else 'Success' if rc==0 else f'Exit {rc}'
   else:self.events.put(('status',n,'Failed'))
  except Exception as e:self.events.put(('out',n,str(e)+'\n'))
  finally:self.events.put(('out',n,f'[{result}]\n')); self.events.put(('done',n,result))
 def execute(self,n,args):
  with self.lock:
   if self.stop.is_set():return -1
   p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); self.procs[n]=p
  try:
   for line in p.stdout:self.events.put(('out',n,line))
   return p.wait()
  finally:
   with self.lock:self.procs.pop(n,None)
 def cancel(self):
  self.stop.set()
  with self.lock:
   for p in self.procs.values():
    try:p.terminate()
    except OSError:pass
  self.summary.set('Stopping local SSH; remote processes may continue.')
 def poll(self):
  for _ in range(300):
   try:e=self.events.get_nowait()
   except queue.Empty:break
   kind=e[0]
   if kind=='out':
    _,n,line=e
    for tab,txt in [(n,line),('All devices',f'[{n}] {line}')]:
     t=self.outputs.get(tab)
     if t:t.configure(state='normal'); t.insert('end',txt); t.see('end'); t.configure(state='disabled')
   elif kind=='update' and not self.update_checked:
    if e[1]:updater.offer(self,e[1])
    else:self.update_status(e[2])
   elif kind=='sudo':self.pending_sudo[e[1]]=e[2]
   elif kind=='console':
    _,profiles,failures=e
    try:
     if profiles:
      if self.console is None:self.console=Console()
      self.console.open(profiles)
     self.summary.set('Interactive terminals opened' if profiles else 'No reachable SSH devices')
     if failures:messagebox.showwarning('Connection','No reachable SSH address: '+', '.join(failures))
    except Exception as exc:messagebox.showerror('Terminal',str(exc))
   elif kind=='discovery':self.summary.set(f'Discovered {len(e[1])} addresses'); self.show_discovery(e[1])
   elif kind=='status':self.status[e[1]]=e[2]; self.refresh()
   elif kind=='done':self.results[e[1]]=e[2]; self.progress['value']=len(self.results); self.summary.set(f'Completed {len(self.results)} / {int(self.progress["maximum"])}')
   elif kind=='finish':
    self.busy=False
    self.runbtn.configure(state='normal')
    self.stopbtn.configure(state='disabled')
    profiles,self.pending_sudo=self.pending_sudo,{}
    opened=0
    if profiles and not self.stop.is_set():
     try:
      for old in self.sudo_consoles[:]:
       if old.finished():
        self.sudo_consoles.remove(old)
        threading.Thread(target=old.close,daemon=True).start()
      console=Console(one_shot=True)
      self.sudo_consoles.append(console)
      console.open(profiles)
      opened=len(profiles)
      for name in profiles:self.events.put(('out',name,'Use the browser terminal for this command. Type passwords only at the sudo prompt.\n'))
     except Exception as exc:messagebox.showerror('Sudo terminal',str(exc))
    ok=sum(v=='Success' for v in self.results.values())
    self.summary.set(f'{ok} successful, {opened} in terminal, {len(self.results)-ok-opened} failed/stopped')
  self.r.after(80,self.poll)
 def clear(self):
  for t in self.outputs.values():t.configure(state='normal'); t.delete('1.0','end'); t.configure(state='disabled')
 def log(self):
  f=filedialog.asksaveasfilename(defaultextension='.txt')
  if f:pathlib.Path(f).write_text(self.outputs['All devices'].get('1.0','end'),encoding='utf-8')
 def saved(self):
  w=tk.Toplevel(self.r); w.title('Saved commands'); box=tk.Listbox(w,width=38,height=14); box.pack(fill='both',expand=True,padx=10,pady=10)
  def fill():box.delete(0,'end'); [box.insert('end',k) for k in self.data['commands']]
  def chosen():return box.get(box.curselection()[0]) if box.curselection() else None
  def load():
   k=chosen()
   if k:self.cmd.delete('1.0','end'); self.cmd.insert('1.0',self.data['commands'][k]); w.destroy()
  def add():
   k=simpledialog.askstring('Name','Saved command name',parent=w)
   if k:
    v=simpledialog.askstring('Command','Command',initialvalue=self.data['commands'].get(k,self.cmd.get('1.0','end').strip()),parent=w)
    if v:self.data['commands'][k]=v; self.save(); fill()
  def delete():
   k=chosen()
   if k and messagebox.askyesno('Delete',k,parent=w):del self.data['commands'][k]; self.save(); fill()
  fill(); row=ttk.Frame(w); row.pack();
  for l,f in [('Load',load),('Add / edit',add),('Delete',delete)]:ttk.Button(row,text=l,command=f).pack(side='left')
 def history(self):
  w=tk.Toplevel(self.r); w.title('Command history'); b=tk.Listbox(w,width=85,height=16); b.pack(fill='both',expand=True); h=list(reversed(self.data.get('history',[]))); [b.insert('end',x.replace('\n',' ↵ ')) for x in h]
  def load(e=None):
   if b.curselection():self.cmd.delete('1.0','end'); self.cmd.insert('1.0',h[b.curselection()[0]]); w.destroy()
  b.bind('<Double-1>',load); ttk.Button(w,text='Load command',command=load).pack()
 def export_cfg(self):
  f=filedialog.asksaveasfilename(defaultextension='.json');
  if f:pathlib.Path(f).write_text(json.dumps(self.data,indent=2))
 def import_cfg(self):
  if self.busy:return
  f=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
  if not f:return
  try:
   a=json.loads(pathlib.Path(f).read_text()); assert isinstance(a['devices'],list) and isinstance(a['commands'],dict); names=set()
   for d in a['devices']:
    validate(d)
    if d['name'] in names:raise ValueError('Duplicate device name')
    names.add(d['name'])
   if not all(isinstance(k,str) and isinstance(v,str) for k,v in a['commands'].items()):raise ValueError('Invalid commands')
   if not isinstance(a.get('history',[]),list) or not all(isinstance(x,str) for x in a.get('history',[])):raise ValueError('Invalid history')
   if messagebox.askyesno('Import','Replace current profiles and saved commands?'):self.data=a; self.checked.clear(); self.status.clear(); self.save(); self.refresh()
  except Exception as e:messagebox.showerror('Import',str(e))
 def launch(self,args):
  if os.name=='nt':subprocess.Popen(args,creationflags=subprocess.CREATE_NEW_CONSOLE)
  else:
   for term in ['x-terminal-emulator','gnome-terminal','konsole','xterm']:
    if shutil.which(term):subprocess.Popen([term, '--' if term=='gnome-terminal' else '-e',*args]); return
   messagebox.showerror('Terminal','No supported terminal emulator found.')
 def terminal(self):
  d=self.current()
  if not d:return messagebox.showinfo('Terminal','Highlight a device first.')
  a=self.addresses(d,self.mode.get());
  if a:self.launch(self.args(d,a[0],False))
 def open_console(self):
  targets=self.targets()
  if not targets:return messagebox.showinfo('Interactive terminals','Check at least one device first.')
  if not shutil.which('ssh'):return self.requirements()
  if os.name=='nt':
   try:import winpty
   except Exception:return messagebox.showerror('Requirements','Use Tools > Install requirements to install pywinpty.')
  mode=self.mode.get(); self.summary.set('Finding reachable SSH addresses…')
  def work():
   profiles={}; failures=[]
   def find(d):
    for h in self.addresses(d,mode):
     try:
      with socket.create_connection((h,int(d.get('port',22))),timeout=2):pass
      return d['name'],self.args(d,h,False)[:-1]+['-tt',self.args(d,h,False)[-1]]
     except (OSError,ValueError):continue
    return d['name'],None
   with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
    for n,a in ex.map(find,targets):
     if a:profiles[n]=a
     else:failures.append(n)
   self.events.put(('console',profiles,failures))
  threading.Thread(target=work,daemon=True).start()
 def discover(self):
  import ipaddress
  net=simpledialog.askstring('Discover SSH devices','IPv4 network to scan (up to 256 addresses). Tailscale peers are also listed if available.',initialvalue='192.168.1.0/24')
  if not net:return
  try:
   network=ipaddress.ip_network(net,strict=False)
   if network.version!=4 or network.num_addresses>256:raise ValueError('Use an IPv4 /24 or smaller network.')
  except ValueError as e:return messagebox.showerror('Discovery',str(e))
  self.summary.set('Scanning SSH port 22…')
  def work():
   def probe(h):
    try:
     with socket.create_connection((str(h),22),timeout=.45):pass
     return (str(h),'LAN')
    except OSError:return None
   with concurrent.futures.ThreadPoolExecutor(max_workers=32) as ex:found=[x for x in ex.map(probe,network.hosts()) if x]
   try:
    if shutil.which('tailscale'):
     j=json.loads(subprocess.check_output(['tailscale','status','--json'],timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
     for peer in (j.get('Peer') or {}).values():
      ips=peer.get('TailscaleIPs') or []
      if ips:found.append((ips[0],'Tailscale: '+peer.get('HostName','peer')))
   except Exception:pass
   self.events.put(('discovery',found))
  threading.Thread(target=work,daemon=True).start()
 def show_discovery(self,found):
  w=tk.Toplevel(self.r); w.title('Discovered devices')
  actions=ttk.Frame(w); actions.pack(fill='x',padx=8,pady=(8,0))
  self.selection_buttons(actions,lambda on:(box.selection_set if on else box.selection_clear)(0,'end'))
  box=tk.Listbox(w,selectmode='extended',exportselection=False,width=65,height=15); box.pack(fill='both',expand=True,padx=10,pady=10)
  existing={d.get(k) for d in self.data['devices'] for k in ('local','tail')}; found=[x for x in found if x[0] not in existing]
  for h,kind in found:box.insert('end',h+'  '+kind)
  user=tk.StringVar(value=''); ttk.Label(w,text='SSH username for selected profiles (edit individually later)').pack(); ttk.Entry(w,textvariable=user).pack()
  def add():
   chosen=[found[i] for i in box.curselection()]; names={d['name'] for d in self.data['devices']}
   for h,kind in chosen:
    name=h.replace(':','-'); d={'name':name,'local':h if kind=='LAN' else '', 'tail':h if kind!='LAN' else '', 'user':user.get().strip(),'port':'22','key':'','group':''}
    try:validate(d)
    except ValueError as e:return messagebox.showerror('Discovery',str(e),parent=w)
    if name not in names:self.data['devices'].append(d); names.add(name)
   self.save(); self.refresh(); w.destroy()
  ttk.Button(w,text='Import selected',command=add).pack(pady=8)
 def keygen(self):
  f=filedialog.asksaveasfilename(initialdir=str(pathlib.Path.home()/'.ssh'),initialfile='id_ed25519_rcm')
  if f:
   if pathlib.Path(f).exists() or pathlib.Path(f+'.pub').exists():return messagebox.showerror('Key','Choose a new filename; existing keys will not be overwritten.')
   self.launch(['ssh-keygen','-t','ed25519','-f',f])
 def install_key(self):
  d=self.current()
  if not d:return messagebox.showinfo('Keys','Highlight a device first.')
  a=self.addresses(d,self.mode.get());
  if not a:return
  f=filedialog.askopenfilename(title='Select public key',filetypes=[('Public key','*.pub')]);
  if not f:return
  try:
   key=pathlib.Path(f).read_text().strip(); parts=key.split()
   if len(parts)<2 or parts[0] not in ('ssh-ed25519','ssh-rsa','ecdsa-sha2-nistp256','ecdsa-sha2-nistp384','ecdsa-sha2-nistp521') or not re.fullmatch(r'[A-Za-z0-9+/=]+',parts[1]):raise ValueError('Invalid public key')
   key=' '.join(parts[:2]); q=shlex.quote(key); command=f'umask 077; mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && (grep -qxF {q} ~/.ssh/authorized_keys || printf "%s\\n" {q} >> ~/.ssh/authorized_keys) && echo Key-installed'; self.launch(self.args(d,a[0],False)+[command])
  except Exception as e:messagebox.showerror('Key',str(e))
 def security_status(self):
  try: _,fp=updater.public_key(ROOT/updater.TRUST_FILE)
  except Exception:fp='Not enrolled — signed updates disabled'
  messagebox.showinfo('Security status','Repository: '+updater.REPOSITORY+'\nPublisher: '+fp+'\nBatch SSH: known hosts only\nInteractive SSH: verify new host fingerprints before accepting\nPrivate key files only; OpenSSH enforces Windows ACLs\nBrowser terminal: loopback only\nUpdates: manual approval, signature required, backup retained')
 def requirements(self):
  if os.name=='nt':
   status=requirements_gui.checks(); msg='Python '+sys.version.split()[0]+' — Ready\nTkinter — Ready\n'+'\n'.join(k+': '+('Ready' if v else 'Missing or not usable') for k,v in status.items())+'\nTailscale: '+(shutil.which('tailscale') or 'Optional / not found')
   if not requirements_gui.crypto_ready(): msg+='\n'+requirements_gui.crypto_error
   if not all(status.values()) and messagebox.askyesno('Requirements',msg+'\n\nOpen the requirements installer?'):
    self.install_requirements()
   elif all(status.values()): messagebox.showinfo('Requirements',msg)
   return
  messagebox.showinfo('Requirements','Python '+sys.version.split()[0]+' — Ready\nTkinter — Ready\n'+'\n'.join(f'{x}: {shutil.which(x) or "Not found"}' for x in ['ssh','ssh-keygen','tailscale'])+'\nLinux interactive terminals: built-in PTY.\nSigned updates (cryptography): '+('Ready' if requirements_gui.crypto_ready() else 'Missing'))
 def install_requirements(self):
  if os.name=='nt':requirements_gui.install(self.r)
  elif shutil.which('apt') and messagebox.askyesno('Install','Open a terminal to install OpenSSH and signature verification requirements using sudo apt?'):self.launch(['sudo','apt','install','openssh-client','python3-cryptography'])
  else:messagebox.showinfo('Install','Install OpenSSH client using your distribution package manager.')
 def close_consoles(self):
  if self.console:self.console.close()
  for console in self.sudo_consoles:console.close()
 def close(self):
  if self.busy and not messagebox.askyesno('Exit','Stop local SSH sessions and exit? Remote commands may continue.'):return
  self.cancel();
  self.close_consoles()
  self.r.destroy()
def validate(d):
 if not isinstance(d,dict) or not all(isinstance(d.get(k,''),str) for k in ['name','local','tail','user','port','key','group']):raise ValueError('Invalid device fields')
 if not d.get('name') or d['name']=='All devices' or not re.fullmatch(r'[A-Za-z0-9_. -]+',d['name']):raise ValueError('Enter a unique device name (letters, digits, spaces, dot, dash, underscore).')
 if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*',d.get('user','')):raise ValueError('Invalid SSH username.')
 if not (d.get('local') or d.get('tail')):raise ValueError('Enter at least one address.')
 for h in [d.get('local',''),d.get('tail','')]:
  if h and (h.startswith('-') or not re.fullmatch(r'[A-Za-z0-9_.:%-]+',h)):raise ValueError('Invalid host address.')
 if not 1<=int(d.get('port','22'))<=65535:raise ValueError('Invalid SSH port.')
 if d.get('key','').lower().endswith('.pub'):raise ValueError('Select the private SSH key, not the .pub public key.')
if __name__=='__main__':
 if sys.argv[1:]==['--verify-crypto']:
  try:
   requirements_gui.test_crypto()
  except Exception:
   sys.exit(1)
  sys.exit(0)
 if len(sys.argv)==6 and sys.argv[1]=='--apply-update': updater.helper(sys.argv[2:])
 else:
  r=tk.Tk(); App(r)
  if os.environ.get('RCM_SMOKE_TEST') == '1':
   r.after_idle(lambda: ((ROOT/'smoke-ready').write_text(updater.VERSION), r.destroy()))
  r.mainloop()
