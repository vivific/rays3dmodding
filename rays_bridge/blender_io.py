"""Runs inside Blender; no UnityPy or external dependencies required."""
import bpy,json,sys,math
from pathlib import Path
from mathutils import Matrix,Vector

C=Matrix(((1,0,0,0),(0,0,1,0),(0,1,0,0),(0,0,0,1))) # reflection Unity Y-up -> Blender Z-up
def xyz(v):return (v[0],v[2],v[1])

def build(data_path,output):
    d=json.loads(Path(data_path).read_text(encoding='utf8'));meta=d['meta']
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene['rays_metadata']=json.dumps(meta);scene['rays_donor']=meta['source_path']
    scene['rays_output']=str(Path(output).with_suffix('.unity3d'))
    scene.unit_settings.system='METRIC'
    working=bpy.data.collections.new('Rays | Editable');scene.collection.children.link(working)
    refs=bpy.data.collections.new('Rays | Locked references');scene.collection.children.link(refs)
    arm=bpy.data.armatures.new('Rays Original Bone Palette');rig=bpy.data.objects.new('RAYS_RIG',arm);working.objects.link(rig)
    rig.show_in_front=True;arm.display_type='STICK'
    bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
    bones=[]
    for bone in d['bones']:
        b=arm.edit_bones.new(bone['name'])
        M=C@Matrix(bone['bind']).inverted()@C
        b.head=M.translation;b.tail=b.head+Vector(M.to_3x3().col[1]).normalized()*.055
        b.align_roll(Vector(M.to_3x3().col[2]))
        bones.append(b)
    for b,rec in zip(bones,d['bones']):
        if rec['parent']>=0:b.parent=bones[rec['parent']]
    bpy.ops.object.mode_set(mode='OBJECT')
    rig['rays_original_palette']=json.dumps(meta['bone_names'])
    bpy.data.texts.new('RAYS_BONE_BIND_PALETTE.json').write(json.dumps(d['bones'],indent=2))
    for rec in d['bones']:
        bone=arm.bones[rec['name']];bone['rays_bone_index']=rec['index'];bone['rays_bone_hash']=str(rec['hash'])
    rig.hide_select=True
    images={};materials=[]
    for i,rec in enumerate(d['materials']):
        p=rec['texture']
        if p not in images:
            im=bpy.data.images.load(p);im.name='Rays Atlas '+rec['texture_id'];im.pack();images[p]=im
        m=bpy.data.materials.new(rec['name']);m.use_nodes=True;m['rays_material_slot']=i
        nodes=m.node_tree.nodes;bs=nodes.get('Principled BSDF');image=nodes.new('ShaderNodeTexImage');image.image=images[p]
        m.node_tree.links.new(image.outputs['Color'],bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value=.85;bs.inputs['Metallic'].default_value=0
        if i!=0:
            m.node_tree.links.new(image.outputs['Alpha'],bs.inputs['Alpha'])
            try:m.surface_render_method='DITHERED'
            except AttributeError:pass
        nodes.active=image;materials.append(m)
    def make(rec,nm,collection,locked=False):
        mesh=bpy.data.meshes.new(nm);mesh.from_pydata([xyz(x) for x in rec['pos']],[],[(f[0],f[2],f[1]) for f in rec['faces']]);mesh.update()
        obj=bpy.data.objects.new(nm,mesh);collection.objects.link(obj)
        slots=rec.get('materials',[rec['material']])
        for slot in slots:mesh.materials.append(materials[slot])
        for j,slot in enumerate(rec.get('face_materials',[rec['material']]*len(mesh.polygons))):mesh.polygons[j].material_index=slots.index(slot)
        uv=mesh.uv_layers.new(name='Rays UV')
        for l in mesh.loops:uv.data[l.index].uv=rec['uv'][l.vertex_index]
        if 'uv2' in rec:
            uv2=mesh.uv_layers.new(name='Rays UV2')
            for l in mesh.loops:uv2.data[l.index].uv=rec['uv2'][l.vertex_index]
            mesh.uv_layers.active_index=0
        if 'color' in rec:
            color=mesh.color_attributes.new(name='Rays Color',type='FLOAT_COLOR',domain='POINT')
            for j,value in enumerate(rec['color']):color.data[j].color=value
        for p in mesh.polygons:p.use_smooth=True
        mesh.normals_split_custom_set_from_vertices([xyz(n) for n in rec['normal']])
        if 'weights' in rec:
            groups=[obj.vertex_groups.new(name=b) for b in meta['bone_names']]
            for v,(ws,ids) in enumerate(zip(rec['weights'],rec['indices'])):
                for w,i in zip(ws,ids):
                    if w>0:groups[i].add([v],w,'ADD')
            mod=obj.modifiers.new('Original Rays rig (preview only)','ARMATURE');mod.object=rig
        elif rec.get('rigid_bone',-1)>=0:
            g=obj.vertex_groups.new(name=meta['bone_names'][rec['rigid_bone']]);g.add(list(range(len(mesh.vertices))),1,'REPLACE')
            mod=obj.modifiers.new('Original Rays rig (preview only)','ARMATURE');mod.object=rig
        a=mesh.attributes.new('rays_source_vertex','INT','POINT')
        for j,v in enumerate(rec['source']):a.data[j].value=v
        obj.hide_select=locked
        if locked:obj['rays_reference_only']=True;obj.hide_render=rec.get('hidden',False);obj.hide_set(rec.get('hidden',False))
        else:obj['rays_editable_body']=True
        return obj
    body=make(d['body'],'RAYS_BODY',working)
    for ref in d['references']:make(ref,ref['name'],refs,True)
    bpy.ops.object.select_all(action='DESELECT');body.select_set(True);bpy.context.view_layer.objects.active=body
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.shading.color_type='TEXTURE'
                reg=area.spaces.active.region_3d
                reg.view_distance=3.5;reg.view_location=(0,0,.9);reg.view_rotation=(1,0,0,0)
                from mathutils import Quaternion
                reg.view_rotation=Vector((0,-1,0)).to_track_quat('-Z','Y')
                reg.view_perspective='ORTHO'
    text=bpy.data.texts.new('RAYS_README')
    text.write("Rays Bridge donor project. Edit RAYS_BODY only; eye/mouth and hand references are not exported. Do not edit the rig or pose as geometry. Keep UVs and assign all vertices to the named donor groups. Enable Rays Bridge addon and use N-panel > Rays > Export to Rays.\n")
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(output).resolve()))

def collect_geometry(body,meta):
    if body is None or body.type!='MESH':raise ValueError('Select the editable mesh object')
    if body.get('rays_reference_only'):raise ValueError('Reference objects cannot be exported')
    if body.mode!='OBJECT':raise ValueError('Return to Object Mode before export')
    # Base mesh only. No evaluation of armature or other unapplied modifiers.
    mesh=body.data
    if not mesh.uv_layers.active:raise ValueError('An active UV map is required')
    if abs(body.matrix_world.to_3x3().determinant())<1e-9:raise ValueError('Singular object transform')
    if body.matrix_world.to_3x3().determinant()<0:raise ValueError('Apply mirror/negative scale before export')
    mesh.calc_loop_triangles();mesh.calc_tangents(uvmap=mesh.uv_layers.active.name)
    M=body.matrix_world;NM=M.to_3x3().inverted().transposed()
    palette={n:i for i,n in enumerate(meta['bone_names'])}
    out={k:[] for k in ('pos','normal','tangent','uv','weights','indices','faces')};out['meta']=meta
    extras=meta.get('extra_channels',[])
    if 'uv2' in extras and 'Rays UV2' not in mesh.uv_layers:raise ValueError('Donor requires Rays UV2')
    if 'color' in extras and 'Rays Color' not in mesh.color_attributes:raise ValueError('Donor requires Rays Color')
    for x in extras:out[x]=[]
    out['face_materials']=[]
    editable=meta.get('editable_slots',[0])
    cache={};discarded=0
    for tri in mesh.loop_triangles:
        if len(editable)==1:slot=editable[0]
        else:
            material=mesh.materials[tri.material_index] if tri.material_index<len(mesh.materials) else None
            slot=material.get('rays_material_slot',-1) if material else -1
            if slot not in editable:raise ValueError('Use the original editable donor material slots (including their Rays slot metadata)')
        face=[]
        for li in (tri.loops[0],tri.loops[2],tri.loops[1]): # inverse reflection
            l=mesh.loops[li];v=mesh.vertices[l.vertex_index]
            ws=[];unknown=[]
            for g in v.groups:
                if g.weight<=1e-7:continue
                name=body.vertex_groups[g.group].name
                if name not in palette:unknown.append(name)
                else:ws.append((g.weight,palette[name]))
            if unknown:raise ValueError(f'Vertex {v.index} uses unknown groups {unknown}')
            if not ws:raise ValueError(f'Vertex {v.index} has no donor bone weights')
            ws.sort(key=lambda x:(-x[0],x[1]))
            if len(ws)>4:discarded+=1
            ws=ws[:4];total=sum(w for w,_ in ws)
            weights=tuple(w/total for w,_ in ws)+(0.,)*(4-len(ws));indices=tuple(i for _,i in ws)+(0,)*(4-len(ws))
            pos=xyz(M@v.co);normal=xyz((NM@l.normal).normalized())
            tan=M.to_3x3()@l.tangent
            nn=NM@l.normal;nn.normalize();tan-=nn*tan.dot(nn)
            if tan.length<1e-8:tan=nn.orthogonal()
            tangent=(*xyz(tan.normalized()),-float(l.bitangent_sign))
            uv=tuple(mesh.uv_layers.active.data[li].uv)
            extra_values={}
            if 'uv2' in extras:extra_values['uv2']=tuple(mesh.uv_layers['Rays UV2'].data[li].uv)
            if 'color' in extras:
                color=mesh.color_attributes['Rays Color'];extra_values['color']=tuple(color.data[v.index if color.domain=='POINT' else li].color)
            key=(v.index,normal,tangent,uv,weights,indices,tuple(extra_values.values()))
            if key not in cache:
                cache[key]=len(out['pos'])
                for k,val in zip(('pos','normal','tangent','uv','weights','indices'),(pos,normal,tangent,uv,weights,indices)):out[k].append(val)
                for k,val in extra_values.items():out[k].append(val)
            face.append(cache[key])
        out['faces'].append(face);out['face_materials'].append(slot)
    if discarded:print(f'Trimmed >4 influences at {discarded} corners (renormalized)')
    return out

def export_geometry(body,path):
    meta=json.loads(bpy.context.scene['rays_metadata']);doc=collect_geometry(body,meta)
    Path(path).write_text(json.dumps(doc,separators=(',',':')),encoding='utf8')
    print(f'Exported {len(doc["pos"])} vertices, {len(doc["faces"])} triangles')
if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    if args[0]=='--geometry':
        export_geometry(bpy.data.objects['RAYS_BODY'],args[1])
    else:build(args[0],args[1])
