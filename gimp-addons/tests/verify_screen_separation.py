from gi.repository import Gimp,Gegl,Gio
import runpy,os,json,struct,traceback,sys
from pathlib import Path
import tempfile
ROOT=str(Path(__file__).resolve().parents[1])
RESULTS=tempfile.mkdtemp(prefix='gimp-screen-verify-')
out={}
sys.stderr=open(RESULTS+'/edge-stderr.txt','w',encoding='utf-8',buffering=1)
def save(): open(RESULTS+'/edge-result.json','w',encoding='utf-8').write(json.dumps(out,ensure_ascii=False,indent=2))
out['stage']='started'; save()
try:
 Gegl.init(None)
 m=runpy.run_path(ROOT+'/plug-ins/screen-separation/screen-separation.py',run_name='test')
 for precision in [Gimp.Precision.U8_NON_LINEAR,Gimp.Precision.U16_LINEAR,Gimp.Precision.FLOAT_NON_LINEAR,Gimp.Precision.DOUBLE_NON_LINEAR]:
  out['stage']=str(precision); save()
  im=Gimp.Image.new_with_precision(64,32,Gimp.ImageBaseType.RGB,precision)
  l=Gimp.Layer.new(im,'原本',64,32,Gimp.ImageType.RGBA_IMAGE,73,Gimp.LayerMode.NORMAL); im.insert_layer(l,None,0)
  rect=m['rectangle'](0,0,64,32)
  data=b''.join(struct.pack('=dddd',(i%64)/63,(i%31)/30,(i%17)/16,(i%11)/10) for i in range(2048))
  l.get_buffer().set(rect,m['FORMAT'],data); l.get_buffer().flush()
  before=bytes(l.get_buffer().get(rect,1,m['FORMAT'],Gegl.AbyssPolicy.NONE))
  out['stage']='before rollback'; save()
  def fail(p): raise RuntimeError('テスト用の中断')
  try: m['poster_separate'](im,l,fail)
  except RuntimeError: pass
  else: raise AssertionError('failure not propagated')
  out['stage']='after rollback'; save()
  assert len(im.get_layers())==1 and l.get_visible()
  assert bytes(l.get_buffer().get(rect,1,m['FORMAT'],Gegl.AbyssPolicy.NONE))==before
  grp,layers=m['poster_separate'](im,l,lambda p:None)
  out['stage']='after separate'; save()
  actual=[None]*2048
  for key,plate in layers.items():
   for i,p in enumerate(struct.iter_unpack('=dddd',bytes(plate.get_buffer().get(rect,1,m['FORMAT'],Gegl.AbyssPolicy.NONE)))):
    if p[3]>0:
     assert actual[i] is None
     actual[i]=p
  for i,p in enumerate(struct.iter_unpack('=dddd',before)):
   if p[3]>0: assert actual[i] and abs(actual[i][3]-p[3])<1e-12
   else: assert actual[i] is None
  assert abs(grp.get_opacity()-73)<1e-6
  out[str(precision)]={'colors':len(layers),'rollback':True,'alpha_preserved':True}
  im.delete()
 # Independent CMYK reference pipeline with literal requested angles.
 im=Gimp.Image.new(128,128,Gimp.ImageBaseType.RGB)
 l=Gimp.Layer.new(im,'元画像',128,128,Gimp.ImageType.RGB_IMAGE,100,Gimp.LayerMode.NORMAL); im.insert_layer(l,None,0)
 rect=m['rectangle'](0,0,128,128)
 l.get_buffer().set(rect,"R'G'B' u8",bytes((72,140,200))*8192+bytes((200,140,72))*8192); l.get_buffer().flush()
 folder=RESULTS+'/jpeg-reference'; os.makedirs(folder,exist_ok=True)
 sep=m['cmyk_separate'](im,128,128,300,folder,False)
 ref=m['call']('plug-in-decompose',run_mode=Gimp.RunMode.NONINTERACTIVE,image=im,drawables=[l],decompose_type='cmyk',layers_mode=True,use_registration=False).index(1)
 results=[]
 for angle,channel,original,actual in zip([45.,75.,0.,45.],'CMYK',ref.get_layers(),sep.get_layers()):
  a=bytes(original.get_buffer().get(rect,1,"Y' u8",Gegl.AbyssPolicy.NONE))
  m['call']('gimp-drawable-invert',drawable=original,linear=False)
  b=bytes(original.get_buffer().get(rect,1,"Y' u8",Gegl.AbyssPolicy.NONE))
  assert all(x+y==255 for x,y in zip(a,b))
  filt=Gimp.DrawableFilter.new(original,'gegl:newsprint','参照')
  cfg=filt.get_config()
  for k,v in {'color-model':'black-on-white','pattern':'circle','period':7.,'angle':angle,'aa-samples':128,'turbulence':0.,'blocksize':-1.,'angleboost':0.}.items(): cfg.set_property(k,v)
  filt.update(); original.merge_filter(filt)
  expected=bytes(original.get_buffer().get(rect,1,"Y' u8",Gegl.AbyssPolicy.NONE))
  generated=bytes(actual.get_buffer().get(rect,1,"Y' u8",Gegl.AbyssPolicy.NONE))
  assert expected==generated
  # Two patches give nonzero ink to every channel.
  assert min(generated)==0 and max(generated)==255,(channel,min(generated),max(generated))
  results.append({'channel':channel,'angle':angle,'inversion_exact':True,'reference_pixel_match':True})
 out['cmyk_reference']=results
 beforefiles={p:open(folder+'/'+p,'rb').read() for p in os.listdir(folder)}
 try: m['cmyk_separate'](im,128,128,300,folder,False)
 except FileExistsError: pass
 else: raise AssertionError('overwrite allowed')
 assert all(open(folder+'/'+p,'rb').read()==b for p,b in beforefiles.items())
 out['overwrite_prevented']=True
 out['success']=True
 im.delete(); sep.delete(); ref.delete()
except Exception: out['error']=traceback.format_exc()
finally: open(RESULTS+'/edge-result.json','w',encoding='utf-8').write(json.dumps(out,ensure_ascii=False,indent=2))


