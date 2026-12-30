bl_info={"name":"Rays Bridge","author":"Cache","version":(0,1,1),"blender":(4,3,0),"location":"View3D > Sidebar > Rays","description":"Deterministic donor-rig Rays costume export","category":"Import-Export"}
import bpy,json,subprocess,tempfile,os
from pathlib import Path
from bpy.props import StringProperty,PointerProperty
from .blender_io import export_geometry

class RaysSettings(bpy.types.PropertyGroup):
    python: StringProperty(name="Python",description="System Python with UnityPy and numpy installed",default="")
    donor: StringProperty(name="Original bundle",subtype='FILE_PATH')
    output: StringProperty(name="Output bundle",subtype='FILE_PATH')
    texture: StringProperty(name="Optional body atlas PNG",subtype='FILE_PATH')
    body: PointerProperty(name="Editable body",type=bpy.types.Object)

class RAYS_OT_export(bpy.types.Operator):
    bl_idname="rays.export_bundle"
    bl_label="Export to Rays"
    def execute(self,context):
        s=context.scene.rays_bridge
        try:
            meta=json.loads(context.scene['rays_metadata'])
            donor=bpy.path.abspath(s.donor or context.scene['rays_donor'])
            out_path=Path(bpy.path.abspath(s.output or context.scene['rays_output']))
            if out_path.is_dir():out_path=out_path/(meta['costume']+'_patched.unity3d')
            elif not out_path.suffix:out_path=out_path.with_suffix('.unity3d')
            out=str(out_path)
            body=s.body or bpy.data.objects.get('RAYS_BODY')
            with tempfile.TemporaryDirectory() as tmp:
                g=Path(tmp)/'geometry.json';export_geometry(body,g)
                python=s.python or meta.get('python_path') or 'python'
                cmd=[python,str(Path(__file__).with_name('worker.py')),'patch',donor,str(g),'--out',out]
                if s.texture:cmd+=['--texture',bpy.path.abspath(s.texture)]
                result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace')
                if result.returncode:raise RuntimeError((result.stderr or result.stdout)[-1800:])
                print(result.stdout)
            self.report({'INFO'},'Validated bundle saved: '+out)
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'},str(e))
            return {'CANCELLED'}

class RAYS_PT_panel(bpy.types.Panel):
    bl_label='Rays Bridge'
    bl_idname='RAYS_PT_bridge'
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Rays'
    def draw(self,context):
        l=self.layout;s=context.scene.rays_bridge
        if 'rays_metadata' not in context.scene:
            l.label(text='Open an exported donor .blend first.')
            return
        l.label(text=json.loads(context.scene['rays_metadata'])['costume'])
        l.prop(s,'python');l.label(text='Blank uses exporter Python.');l.prop(s,'donor');l.prop(s,'output');l.prop(s,'body');l.prop(s,'texture')
        l.label(text='Leave body blank for RAYS_BODY.')
        l.operator('rays.export_bundle',icon='EXPORT')

classes=(RaysSettings,RAYS_OT_export,RAYS_PT_panel)
def register():
    for c in classes:bpy.utils.register_class(c)
    bpy.types.Scene.rays_bridge=PointerProperty(type=RaysSettings)
def unregister():
    del bpy.types.Scene.rays_bridge
    for c in reversed(classes):bpy.utils.unregister_class(c)
