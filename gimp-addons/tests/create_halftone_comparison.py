"""Synthetic grayscale comparison, produced by installed GEGL via GIMP 3."""
import runpy, json
from pathlib import Path
from gi.repository import Gimp,Gegl,Gio
ROOT=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(ROOT/'plug-ins/screen-separation/screen-separation.py'),run_name='test')
Gegl.init(None)
W,H=256,192
image=Gimp.Image.new(W,H,Gimp.ImageBaseType.RGB)
layer=Gimp.Layer.new(image,'synthetic',W,H,Gimp.ImageType.RGBA_IMAGE,100,Gimp.LayerMode.NORMAL)
image.insert_layer(layer,None,0)
raw=bytearray()
for y in range(H):
    for x in range(W):
        value=round(x*255/(W-1)) if y<96 else (32 if y<144 else 128)
        raw.extend((value,value,value,255))
rect=Gegl.Rectangle.new(0,0,W,H)
buffer=layer.get_buffer();buffer.set(rect,"R'G'B'A u8",bytes(raw));buffer.flush()
presets=[(7,1,45),(7,16,45),(14,16,45),(7,16,0)]
panels=[]
for settings in presets:
    result=m['grayscale_screen'](image,layer,*settings)
    panels.append(bytes(result.get_buffer().get(rect,1,"R'G'B' u8",Gegl.AbyssPolicy.NONE)))
combined=Gimp.Image.new(W*4,H,Gimp.ImageBaseType.RGB)
target=Gimp.Layer.new(combined,'比較',W*4,H,Gimp.ImageType.RGB_IMAGE,100,Gimp.LayerMode.NORMAL)
combined.insert_layer(target,None,0)
data=b''.join(b''.join(panel[y*W*3:(y+1)*W*3] for panel in panels) for y in range(H))
buf=target.get_buffer();buf.set(Gegl.Rectangle.new(0,0,W*4,H),"R'G'B' u8",data);buf.flush()
m['call']('file-png-export',run_mode=Gimp.RunMode.NONINTERACTIVE,image=combined,
          file=Gio.File.new_for_path(str(ROOT/'verification/improvements/halftone-comparison.png')))
(ROOT/'verification/improvements/halftone-comparison.json').write_text(json.dumps({
    'version':Gimp.version(),'columns_period_quality_angle':presets,
    'rows':'0-95 gradient black-white; 96-143 dark gray 32/255; 144-191 gray 128/255',
    'display':'compare at 100% or integer multiples; no resampling'}),encoding='utf-8')
image.delete();combined.delete()
