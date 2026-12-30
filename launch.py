"""Small standalone exporter GUI; uses the same worker as Blender add-on."""
import os, shutil, subprocess, sys, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

ROOT=Path(__file__).resolve().parent
WORKER=ROOT/'rays_bridge'/'worker.py'
def main():
    app=tk.Tk();app.title('Rays Bridge | Export donor to Blender');app.geometry('670x290')
    frm=ttk.Frame(app,padding=14);frm.pack(fill='both',expand=True)
    frm.columnconfigure(1,weight=1)
    bundle=tk.StringVar();blender=tk.StringVar(value=shutil.which('blender') or '')
    if not blender.get() and os.name=='nt':
        base=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation'
        matches=sorted(base.glob('Blender */blender.exe'),reverse=True)
        if matches:blender.set(str(matches[0]))
    costume=tk.StringVar();out=tk.StringVar()
    def browse(var, save=False):
        val=filedialog.asksaveasfilename(defaultextension='.blend',filetypes=[('Blender scene','*.blend')]) if save else filedialog.askopenfilename()
        if val:var.set(val)
    def row(n,label,var,save=False):
        ttk.Label(frm,text=label).grid(row=n,column=0,padx=(0,8),pady=6,sticky='w')
        ttk.Entry(frm,textvariable=var).grid(row=n,column=1,pady=6,sticky='ew')
        ttk.Button(frm,text='Browse',command=lambda:browse(var,save)).grid(row=n,column=2,padx=(6,0))
    row(0,'Decrypted bundle',bundle);row(1,'Blender executable',blender)
    ttk.Label(frm,text='Costume').grid(row=2,column=0,sticky='w')
    cb=ttk.Combobox(frm,textvariable=costume,state='readonly');cb.grid(row=2,column=1,sticky='ew')
    def run(args):
        return subprocess.run([sys.executable,str(WORKER),*args],capture_output=True,text=True,encoding='utf8',errors='replace')
    def scan():
        result=run(['list',bundle.get()])
        if result.returncode:messagebox.showerror('Could not list costumes',result.stderr[-1500:]);return
        names=[x.strip() for x in result.stdout.splitlines() if x.strip()]
        cb['values']=names
        if names:costume.set(names[0])
    ttk.Button(frm,text='Scan',command=scan).grid(row=2,column=2)
    row(3,'Save Blender scene',out,True)
    def export():
        if not all((bundle.get(),blender.get(),costume.get(),out.get())):messagebox.showerror('Missing value','Choose a bundle, Blender executable, costume and output');return
        if Path(out.get()).exists() and not messagebox.askyesno('Replace scene?','Overwrite the existing Blender file?'):return
        app.config(cursor='watch');app.update()
        try:
            r=run(['export',bundle.get(),'--costume',costume.get(),'--blender',blender.get(),'--out',out.get()])
            if r.returncode:messagebox.showerror('Export failed',(r.stderr+'\n'+r.stdout)[-2400:])
            elif messagebox.askyesno('Export complete','Open the generated donor scene now?'):subprocess.Popen([blender.get(),out.get()])
        finally:app.config(cursor='')
    ttk.Button(frm,text='Export to Blender',command=export).grid(row=4,column=1,pady=12,sticky='ew')
    ttk.Label(frm,text='Original bundle remains untouched. Edit RAYS_BODY; install the add-on to patch.').grid(row=5,column=0,columnspan=3,sticky='w')
    app.mainloop()
if __name__=='__main__':main()
