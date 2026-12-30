"""Rays Bridge: deterministic donor mesh extraction and injection (UnityPy)."""
import argparse, copy, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import UnityPy
UnityPy.config.FALLBACK_UNITY_VERSION = '2021.3.23f1'
from PIL import Image

def require(x, message):
    if not x: raise ValueError(message)

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def load(p):
    env = UnityPy.load(p if isinstance(p, bytes) else Path(p).read_bytes())
    require(len(env.files)==1, 'Expected a single decrypted UnityFS bundle')
    return env, {o.path_id:o for o in env.objects}

def ptr(i): return {'m_FileID':0, 'm_PathID':int(i)}
def rid(p): 
    require(p['m_FileID']==0, 'External object reference is unsupported')
    return p['m_PathID']
def mat(m): return np.array([[m[f'e{i}{j}'] for j in range(4)] for i in range(4)], dtype=float)
def vec(a): return dict(zip('xyz', map(float,a)))
def box(v):
    lo=v.min(0); hi=v.max(0)
    return {'m_Center':vec((lo+hi)/2), 'm_Extent':vec((hi-lo)/2)}
def align(x): return (x+15)&~15
def name(o, t): return o[rid(t['m_GameObject'])].read_typetree()['m_Name']
def xs(o,i): return o[i].read_typetree()
def transform(o, i, cache):
    if not i:return np.eye(4)
    if i in cache:return cache[i]
    t=xs(o,i); q=t['m_LocalRotation']; x,y,z,w=(q[k] for k in 'xyzw')
    R=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
    M=np.eye(4);M[:3,:3]=R@np.diag([t['m_LocalScale'][k] for k in 'xyz'])
    M[:3,3]=[t['m_LocalPosition'][k] for k in 'xyz']
    cache[i]=transform(o,rid(t['m_Father']),cache)@M
    return cache[i]
def components(o,g):
    return [rid(c['component']) for c in g['m_Component']]
def get_component(o,g,typ):
    return next((i for i in components(o,g) if o[i].type.name==typ),None)

def decode(m, reference_obj=None):
    vd=m['m_VertexData']; n=vd['m_VertexCount']; c=vd['m_Channels']
    require(n>0, 'Empty mesh')
    require(not m['m_StreamData']['size'] or reference_obj is not None,'Only inline body mesh supported')
    active={i:dict(v,dimension=v['dimension']&15) for i,v in enumerate(c) if v['dimension']&15}
    require({0,1,2,4}<=set(active) and set(active)<={0,1,2,3,4,5,12,13} and ((12 in active)==(13 in active)), 'Unsupported vertex channels: '+str(active))
    sizes={0:4,1:2,2:1,10:4};types={0:'<f4',1:'<f2',2:'u1',10:'<u4'}
    offsets={}; strides={}
    for i,v in active.items():
        require(v['format'] in sizes, 'Unsupported vertex channel format')
        strides[v['stream']]=max(strides.get(v['stream'],0),v['offset']+sizes[v['format']]*v['dimension'])
    offset=0
    for stream,size in sorted(strides.items()):
        offsets[stream]=offset;offset=align(offset+n*size)
    raw=bytes(vd['m_DataSize'])
    if m['m_StreamData']['size']:
        from UnityPy.helpers.ResourceReader import get_resource_data
        st=m['m_StreamData'];raw=get_resource_data(st['path'],reference_obj.assets_file,st['offset'],st['size'])
    def channel(i):
        v=active[i];return np.ndarray((n,v['dimension']),dtype=types[v['format']],buffer=raw,offset=offsets[v['stream']]+v['offset'],strides=(strides[v['stream']],sizes[v['format']])).copy()
    pos,normal,tan,uv=[channel(i).astype(np.float32) for i in (0,1,2,4)]
    normal=normal[:,:3]
    w,ix=(channel(12),channel(13)) if 12 in active else (None,None)
    buf=np.frombuffer(bytes(m['m_IndexBuffer']),dtype='<u2' if m['m_IndexFormat']==0 else '<u4')
    faces=[]
    for sub in m['m_SubMeshes']:
        require(sub['topology']==0 and sub['indexCount']%3==0, 'Only triangle submeshes supported')
        start=sub['firstByte']//buf.itemsize
        f=buf[start:start+sub['indexCount']].astype(np.int64).reshape(-1,3)+sub['baseVertex']
        require(f.size and f.min()>=0 and f.max()<n, 'Index outside mesh')
        faces.append(f)
    extra={}
    if 5 in active:
        require(active[5]['format']==0 and active[5]['dimension']==2,'Unsupported UV2 format');extra['uv2']=channel(5)
    if 3 in active:
        require(active[3]['format']==2 and active[3]['dimension']==4,'Unsupported vertex color format');extra['color']=channel(3).astype(np.float32)/255
    return pos,normal,tan,uv,w,ix,extra,faces

def select(e,o,costume):
    paths=[(k,p.path_id) for k,p in e.container.items() if k.lower().endswith('/'+costume.lower()+'.prefab')]
    require(len(paths)==1,f'Expected exactly one {costume}.prefab; found {paths}')
    prefab=paths[0][1]
    root=get_component(o,xs(o,prefab),'Transform');require(root,'Prefab missing transform')
    refs=[];renderers=[]
    def walk(tid):
        tr=xs(o,tid);g=xs(o,rid(tr['m_GameObject']))
        smr=get_component(o,g,'SkinnedMeshRenderer')
        if smr:renderers.append((smr,tid,g['m_Name']))
        mf=get_component(o,g,'MeshFilter');mr=get_component(o,g,'MeshRenderer')
        if mf and mr:refs.append((mf,mr,tid,g['m_Name']))
        for c in tr['m_Children']:walk(rid(c))
    walk(root)
    eligible=[x for x in renderers if x[2].lower()==costume.lower()]
    require(len(eligible)==1, f'Expected one named skinned body; found {renderers}')
    return eligible[0],refs

def subset(decoded, faces):
    p,n,t,u,w,i,extra,_=decoded
    ids=np.unique(faces)
    lut=np.full(len(p),-1,dtype=np.int64);lut[ids]=np.arange(len(ids))
    out=dict(pos=p[ids].tolist(),normal=n[ids].tolist(),tangent=t[ids].tolist(),
             uv=u[ids].tolist(),faces=lut[faces].tolist(),source=ids.tolist())
    for k,v in extra.items():out[k]=v[ids].tolist()
    if w is not None:
        out.update(weights=w[ids].tolist(),indices=i[ids].tolist())
    return out

def extract(bundle,costume,out):
    e,o=load(bundle)
    (renderer,body_tid,_),refs=select(e,o,costume)
    r=xs(o,renderer);mid=rid(r['m_Mesh']);m=xs(o,mid);d=decode(m)
    require(d[4] is not None,'Body is not skinned')
    require(len(d[-1])==len(r['m_Materials']),'Submesh/material count mismatch')
    require(not any(m['m_Shapes'].values()), 'Blend shapes require separate support; refusing destructive export')
    boneids=[rid(p) for p in r['m_Bones']];bone_names=[name(o,xs(o,i)) for i in boneids]
    require(len(bone_names)==len(set(bone_names))==len(m['m_BindPose'])==len(m['m_BoneNameHashes']), 'Invalid or duplicate bone palette')
    bones=[]
    for i,(bid,bn,bp) in enumerate(zip(boneids,bone_names,m['m_BindPose'])):
        father=rid(xs(o,bid)['m_Father'])
        while father and father not in boneids:father=rid(xs(o,father)['m_Father'])
        bones.append(dict(name=bn,index=i,parent=boneids.index(father) if father else -1,bind=mat(bp).tolist(),hash=m['m_BoneNameHashes'][i]))
    materials=[]
    for mi,p in enumerate(r['m_Materials']):
        mt=xs(o,rid(p));tex=next((rid(v['m_Texture']) for k,v in mt['m_SavedProperties']['m_TexEnvs'] if k=='_MainTex'),0)
        require(tex and tex in o,'Missing local main texture')
        png=out/(str(tex)+'.png')
        if not png.exists():o[tex].read().image.save(png)
        materials.append(dict(name=mt['m_Name'],texture=str(png),texture_id=str(tex)))
    # Keep eye/mouth material geometry byte-equivalent; other slots are editable.
    locked=[i for i,x in enumerate(materials) if any(tag in x['name'].lower() for tag in ('_eye','_mouth'))]
    editable=[i for i in range(len(materials)) if i not in locked]
    require(editable,'No editable body materials')
    primary=next((i for i in editable if '_tex00' in materials[i]['name'].lower()),editable[0])
    body=subset(d,np.concatenate([d[-1][i] for i in editable]))
    body['material']=primary;body['materials']=editable
    body['face_materials']=[i for i in editable for _ in d[-1][i]]
    fixed=[]
    for index in locked:
        item=subset(d,d[-1][index]);item.update(material=index,name='RAYS_REFERENCE_'+materials[index]['name']);fixed.append(item)
    cache={};inv_body=np.linalg.inv(transform(o,body_tid,cache))
    for mf,mr,tid,gn in refs:
        if 'hand' not in gn.lower():continue
        mr0=xs(o,mr);texmat=rid(mr0['m_Materials'][0])
        mat_slot=next((i for i,p in enumerate(r['m_Materials']) if rid(p)==texmat),None)
        if mat_slot is None:continue
        hand_obj=o[rid(xs(o,mf)['m_Mesh'])];mesh=hand_obj.read_typetree();data=decode(mesh,hand_obj)
        item=subset(data,np.concatenate(data[-1]));M=inv_body@transform(o,tid,cache)
        pp=np.array(item['pos']);nn=np.array(item['normal'])
        item['pos']=(pp@M[:3,:3].T+M[:3,3]).tolist()
        nm=nn@np.linalg.inv(M[:3,:3]);nm/=np.maximum(np.linalg.norm(nm,axis=1,keepdims=True),1e-10)
        item['normal']=nm.tolist()
        father=rid(xs(o,tid)['m_Father'])
        while father and father not in boneids:father=rid(xs(o,father)['m_Father'])
        item.update(material=mat_slot,name='RAYS_REFERENCE_'+gn,hidden=gn.lower().endswith('b'),rigid_bone=boneids.index(father) if father else -1)
        fixed.append(item)
    meta=dict(version=1,costume=costume,source_sha256=digest(bundle),source_path=str(Path(bundle).resolve()),python_path=sys.executable,mesh_id=str(mid),
              renderer_id=str(renderer),bone_names=bone_names,extra_channels=list(d[6]),editable_slots=editable,body_texture_id=materials[primary]['texture_id'],materials=[x['name'] for x in materials])
    doc=dict(meta=meta,bones=bones,materials=materials,body=body,references=fixed)
    file=out/'donor.json';file.write_text(json.dumps(doc,separators=(',',':')),encoding='utf8')
    print(f'Extracted {costume}: {len(body["pos"])} editable points, {len(body["faces"])} triangles, {len(bones)} bones, {len(fixed)} locked reference meshes',flush=True)
    return file

def encode(m,d,payload,editable):
    P=np.array(payload['pos'],dtype='<f4');N=np.array(payload['normal'],dtype='<f4')
    T=np.array(payload['tangent'],dtype='<f4');U=np.array(payload['uv'],dtype='<f4')
    W=np.array(payload['weights'],dtype='<f4');I=np.array(payload['indices'],dtype='<i8')
    F=np.array(payload['faces'],dtype=np.int64)
    count=len(P);nb=len(m['m_BindPose'])
    for a,shape in ((P,(count,3)),(N,(count,3)),(T,(count,4)),(U,(count,2)),(W,(count,4)),(I,(count,4))):
        require(a.shape==shape and np.isfinite(a).all(),'Invalid vertex attribute array')
    require(count>0 and F.ndim==2 and F.shape[1]==3 and F.size and F.min()>=0 and F.max()<count,'Invalid mesh triangles')
    require((I>=0).all() and (I<nb).all() and (W>=0).all() and np.allclose(W.sum(1),1,atol=1e-5),'Invalid skin weights/indices')
    require(np.all(np.linalg.norm(N,axis=1)>.5),'Invalid normals')
    # Preserve every non-body submesh's existing vertex data (including face atlas).
    p,n,t,u,w,i,extra,faces=d
    locked=[i for i in range(len(faces)) if i not in editable]
    face_slots=np.array(payload.get('face_materials',[editable[0]]*len(F)),dtype=int)
    require(face_slots.shape==(len(F),) and set(face_slots)==set(editable),'All editable donor material slots must contain faces')
    tail=np.unique(np.concatenate([faces[i] for i in locked])) if locked else np.empty(0,dtype=int)
    lut=np.full(len(p),-1,dtype=int);lut[tail]=np.arange(count,count+len(tail))
    padded_w=np.zeros((len(tail),4),'<f4');padded_i=np.zeros((len(tail),4),'<u4')
    padded_w[:,:w.shape[1]]=w[tail];padded_i[:,:i.shape[1]]=i[tail]
    # Zero-weight unused lanes are normalized to valid indices.
    padded_i[padded_w==0]=0
    extras={}
    for k,orig in extra.items():
        val=np.array(payload.get(k,[]),dtype='<f4')
        require(val.shape==(count,orig.shape[1]) and np.isfinite(val).all(), 'Missing/invalid '+k+' channel')
        extras[k]=np.concatenate([val,orig[tail]])
    P=np.concatenate([P,p[tail]]);N=np.concatenate([N,n[tail]]);T=np.concatenate([T,t[tail]])
    U=np.concatenate([U,u[tail]]);W=np.concatenate([W,padded_w]);I=np.concatenate([I,padded_i]).astype('<u4')
    Fs=[F[face_slots==i] if i in editable else lut[f] for i,f in enumerate(faces)]
    require(len(P)<=65535,'v0.1 limit is 65,535 vertices, including fixed face geometry')
    vd=m['m_VertexData'];vd['m_VertexCount']=len(P)
    c=vd['m_Channels']
    require({0,1,2,4,12,13}<=set(k for k,v in enumerate(c) if v['dimension']),'Unsupported skin format')
    c[0].update(stream=0,offset=0,format=0,dimension=3);c[1].update(stream=0,offset=12,format=0,dimension=3)
    c[2].update(stream=0,offset=24,format=0,dimension=4)
    stride1=0
    if 'color' in extras:c[3].update(stream=1,offset=0,format=2,dimension=4);stride1+=4
    c[4].update(stream=1,offset=stride1,format=0,dimension=2);uv_off=stride1;stride1+=8
    if 'uv2' in extras:c[5].update(stream=1,offset=stride1,format=0,dimension=2);uv2_off=stride1;stride1+=8
    c[12].update(stream=2,offset=0,format=0,dimension=4);c[13].update(stream=2,offset=16,format=10,dimension=4)
    n0=len(P);o1=align(n0*40);o2=align(o1+n0*stride1);buf=bytearray(align(o2+n0*32))
    np.ndarray((n0,10),'<f4',buf,0)[:]=np.concatenate([P,N,T],1)
    np.ndarray((n0,2),'<f4',buf,o1+uv_off,strides=(stride1,4))[:]=U
    if 'uv2' in extras:np.ndarray((n0,2),'<f4',buf,o1+uv2_off,strides=(stride1,4))[:]=extras['uv2']
    if 'color' in extras:np.ndarray((n0,4),'u1',buf,o1,strides=(stride1,1))[:]=np.rint(np.clip(extras['color'],0,1)*255).astype('u1')
    np.ndarray((n0,4),'<f4',buf,o2,strides=(32,4))[:]=W
    np.ndarray((n0,4),'<u4',buf,o2+16,strides=(32,4))[:]=I
    vd['m_DataSize']=bytes(buf);m['m_IndexFormat']=0
    m['m_IndexBuffer']=np.concatenate(Fs).astype('<u2').tobytes()
    offset=0
    for sub,f in zip(m['m_SubMeshes'],Fs):
        mn=int(f.min());mx=int(f.max())
        sub.update(firstByte=offset,indexCount=f.size,baseVertex=0,firstVertex=mn,vertexCount=mx-mn+1,localAABB=box(P[np.unique(f)]))
        offset+=2*f.size
    m['m_LocalAABB']=box(P);m['m_BonesAABB']=[]
    for j,b in enumerate(m['m_BindPose']):
        select=np.any((I==j)&(W>1e-7),axis=1);v=P[select] if select.any() else np.zeros((1,3))
        M=mat(b);v=v@M[:3,:3].T+M[:3,3]
        m['m_BonesAABB'].append(dict(m_Min=vec(v.min(0)),m_Max=vec(v.max(0))))
    return P,Fs

def patch(bundle,payload_file,output,texture=None):
    payload=json.loads(Path(payload_file).read_text(encoding='utf8'));me=payload['meta']
    require(me['version']==1,'Unsupported bridge project version')
    require(digest(bundle)==me['source_sha256'],'Donor SHA256 differs from the bundle used to export the project')
    out=Path(output).expanduser()
    if out.is_dir():out=out/(me['costume']+'_patched.unity3d')
    elif not out.suffix:out=out.with_suffix('.unity3d')
    require(Path(bundle).resolve()!=out.resolve(),'Output must not overwrite donor')
    e,o=load(bundle);(rr,tid,_),_=select(e,o,me['costume'])
    r=xs(o,rr);mid=rid(r['m_Mesh']);require(str(mid)==me['mesh_id'],'Donor mesh ID mismatch')
    m=xs(o,mid);d=decode(m);origraw=o[mid].get_raw_data()
    bn=[name(o,xs(o,rid(p))) for p in r['m_Bones']]
    require(bn==me['bone_names'],'Donor bone order mismatch')
    target_mats=r['m_Materials'];same=[];other=[]
    for k,obj in o.items():
        if obj.type.name!='SkinnedMeshRenderer':continue
        rr0=xs(o,k)
        if rr0['m_Mesh']==ptr(mid):
            (same if rr0['m_Materials']==target_mats else other).append(k)
    require(rr in same,'No matching target renderer')
    changed={mid};new={}
    # Keep non-target costumes sharing the original mesh on their original geometry.
    if other:
        newid=max(7000000000000123456,1)
        while newid in o:newid+=1
        clone=copy.copy(o[mid]);clone.path_id=newid;clone.data=origraw
        clone.assets_file.objects[newid]=clone;new[newid]=origraw
        bundles=[k for k,x in o.items() if x.type.name=='AssetBundle']
        require(len(bundles)==1,'Cannot safely resolve shared-mesh preload entries')
        ab=xs(o,bundles[0]);pt=ab['m_PreloadTable'];edit=set();protected=set()
        for key,info in ab['m_Container']:
            a=info['preloadIndex'];b=a+info['preloadSize'];ids={p['m_PathID'] for p in pt[a:b] if p['m_FileID']==0}
            old=[j for j in range(a,b) if pt[j]==ptr(mid)]
            if ids.intersection(other):
                require(not ids.intersection(same),'Mixed costume preload; cannot safely isolate mesh')
                edit.update(old)
            if ids.intersection(same):protected.update(old)
        require(edit and not edit.intersection(protected),'Shared mesh has no safely isolated preload entries')
        for j in edit:pt[j]=ptr(newid)
        o[bundles[0]].save_typetree(ab);changed.add(bundles[0])
        for k in other:
            x=xs(o,k);x['m_Mesh']=ptr(newid);o[k].save_typetree(x);changed.add(k)
    editable=[i for i,p in enumerate(target_mats) if not any(tag in xs(o,rid(p))['m_Name'].lower() for tag in ('_eye','_mouth'))]
    require(me.get('editable_slots',[0])==editable,'Donor material slot mapping mismatch')
    P,Fs=encode(m,d,payload,editable);o[mid].save_typetree(m)
    # Grow rather than shrink original culling bounds; original renderer axes are not mesh axes.
    # Use the donor root bind orientation to convert positions into root-local coordinates.
    global_min=P.min(0);global_max=P.max(0)
    for k in same:
        x=xs(o,k);root=rid(x['m_RootBone']);palette=[rid(p) for p in x['m_Bones']]
        require(root in palette,'Root bone not in palette; cannot calculate bounds')
        M=mat(m['m_BindPose'][palette.index(root)]);q=P@M[:3,:3].T+M[:3,3]
        old=x['m_AABB'];c=np.array([old['m_Center'][a] for a in 'xyz']);ex=np.array([old['m_Extent'][a] for a in 'xyz'])
        lo=np.minimum(c-ex,q.min(0)-.05);hi=np.maximum(c+ex,q.max(0)+.05)
        x['m_AABB']={'m_Center':vec((lo+hi)/2),'m_Extent':vec((hi-lo)/2)}
        o[k].save_typetree(x);changed.add(k)
    if texture:
        tx=int(me['body_texture_id'])
        # Do not silently alter any texture shared by a different costume's material.
        targets={rid(p) for p in target_mats}
        for k,obj in o.items():
            if obj.type.name=='Material' and k not in targets:
                mt=xs(o,k)
                if any(v['m_Texture']==ptr(tx) for _,v in mt['m_SavedProperties']['m_TexEnvs']):
                    # Same costume alt shader/material variants use the common atlas.
                    require(mt['m_Name'].lower().startswith(me['costume'].lower()+'_'),'Texture shared with another costume: '+mt['m_Name'])
        image=Image.open(texture);has_alpha=('A' in image.getbands() or 'transparency' in image.info)
        image=image.convert('RGBA' if has_alpha else 'RGB');require(1<=image.width<=4096 and 1<=image.height<=4096,'Texture size outside 1-4096')
        t=o[tx].read();t.set_image(image,target_format=4 if has_alpha else 3,mipmap_count=1);t.save();changed.add(tx)
    # Read back the serialized bytes in memory, not through an open file handle.
    packed=next(iter(e.files.values())).save(packer='lz4')
    ee,oo=load(packed)
    require(set(oo)==set(o)|set(new),'Serialized object IDs changed unexpectedly')
    for k in set(o)-changed:require(o[k].get_raw_data()==oo[k].get_raw_data(),f'Unexpected change in object {k}')
    for k in new:require(oo[k].get_raw_data()==new[k],'Shared costume clone mismatch')
    mm=xs(oo,mid);p1,n1,t1,u1,w1,i1,extras1,ff=decode(mm)
    require(mm['m_BindPose']==m['m_BindPose'] and mm['m_BoneNameHashes']==m['m_BoneNameHashes'],'Bind data mismatch')
    require(np.array_equal(p1,P) and all(np.array_equal(a,b) for a,b in zip(ff,Fs)),'Geometry failed readback')
    require(bytes(mm['m_VertexData']['m_DataSize'])==bytes(m['m_VertexData']['m_DataSize']),'Vertex buffer failed byte-for-byte readback')
    require(bytes(mm['m_IndexBuffer'])==bytes(m['m_IndexBuffer']),'Index buffer failed byte-for-byte readback')
    require(np.allclose(w1.sum(1),1,atol=1e-5),'Weights failed readback')
    if texture:require(oo[int(me['body_texture_id'])].read().image.size==image.size,'Texture failed readback')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix=out.name+'.',suffix='.tmp',delete=False) as temp:
        temp.write(packed)
        temp_path=Path(temp.name)
    try:os.replace(temp_path,out)
    except OSError as exc:raise OSError(f'Could not replace {out}. Close any game/tool using that filename. The validated bundle remains at {temp_path}') from exc
    print(f'Validated {out}: {len(P)} points, {sum(len(f) for f in Fs)} triangles, {len(bn)} bones; {len(o)-len(changed)} original objects unchanged; {len(new)} isolated mesh clone(s).',flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);sp=ap.add_subparsers(dest='cmd',required=True)
    ex=sp.add_parser('export');ex.add_argument('bundle');ex.add_argument('--costume',required=True);ex.add_argument('--blender',default='blender');ex.add_argument('--out',required=True)
    pa=sp.add_parser('patch');pa.add_argument('bundle');pa.add_argument('geometry');pa.add_argument('--out',required=True);pa.add_argument('--texture')
    ls=sp.add_parser('list');ls.add_argument('bundle')
    a=ap.parse_args()
    if a.cmd=='list':
        e,o=load(a.bundle)
        for k in sorted(set(e.container.keys())):
            if k.endswith('.prefab') and '/charamodel/player/' in k:
                costume=k.rsplit('/',1)[-1][:-7]
                try:select(e,o,costume)
                except ValueError:continue
                print(costume)
    elif a.cmd=='export':
        out=Path(a.out).resolve();out.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            data=extract(a.bundle,a.costume,Path(tmp))
            subprocess.run([a.blender,'-b','--factory-startup','--python-exit-code','1','--python',str(Path(__file__).with_name('blender_io.py')),'--',str(data),str(out)],check=True)
    else:patch(a.bundle,a.geometry,a.out,a.texture)
if __name__=='__main__':
    try:main()
    except Exception as exc:
        import traceback;traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
    sys.stdout.flush();sys.stderr.flush();os._exit(0)
