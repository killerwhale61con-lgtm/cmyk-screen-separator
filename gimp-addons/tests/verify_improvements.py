"""Run with GIMP 3 Python batch interpreter; only synthetic test images."""
import json, runpy, struct, traceback, tempfile
from pathlib import Path
from gi.repository import Gimp, Gegl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'verification/improvements/runtime-tests.json'
report = {'version':Gimp.version()}
Gegl.init(None)
m = runpy.run_path(str(ROOT/'plug-ins/screen-separation/screen-separation.py'),run_name='test')
rect = Gegl.Rectangle.new(0,0,64,48)
fmt = "R'G'B'A double"
def pixels(layer):
    return bytes(layer.get_buffer().get(rect,1,fmt,Gegl.AbyssPolicy.NONE))
try:
    for precision in (Gimp.Precision.U8_NON_LINEAR,Gimp.Precision.U16_LINEAR,
                      Gimp.Precision.FLOAT_NON_LINEAR,Gimp.Precision.DOUBLE_NON_LINEAR):
        im=Gimp.Image.new_with_precision(96,80,Gimp.ImageBaseType.RGB,precision)
        im.set_resolution(300,600)
        src=Gimp.Layer.new(im,'原本',64,48,Gimp.ImageType.RGBA_IMAGE,73,Gimp.LayerMode.NORMAL)
        im.insert_layer(src,None,0)
        src.set_offsets(9,11)
        buf=src.get_buffer()
        buf.set(rect,fmt,b''.join(struct.pack('=dddd',(i%64)/63,.35,.76,(i%13)/12) for i in range(64*48)))
        buf.flush()
        Gimp.context_push()
        try:
            Gimp.context_set_feather(True)
            Gimp.context_set_feather_radius(3,3)
            im.select_rectangle(Gimp.ChannelOps.REPLACE,15,17,28,24)
        finally: Gimp.context_pop()
        selrect=Gegl.Rectangle.new(0,0,96,80)
        def selection():return bytes(im.get_selection().get_buffer().get(selrect,1,'Y float',Gegl.AbyssPolicy.NONE))
        before=pixels(src); sel=selection(); fg=list(Gimp.context_get_foreground().get_rgba())
        output=m['grayscale_screen'](im,src)
        assert pixels(src)==before
        assert selection()==sel
        assert im.get_resolution()[-2:]==(300.,600.)
        assert (im.get_width(),im.get_height())==(96,80)
        assert output.get_offsets()[-2:]==(9,11)
        assert output.get_mask() is not None
        assert src.get_visible()
        assert list(Gimp.context_get_foreground().get_rgba())==fg
        original=list(struct.iter_unpack('=dddd',before))
        result=list(struct.iter_unpack('=dddd',pixels(output)))
        assert all(a[3]==b[3] for a,b in zip(original,result))
        assert all(abs(b[0]-b[1])<1e-6 and abs(b[1]-b[2])<1e-6 for b in result)
        assert set(round(b[0],5) for b in result if b[3]>0).issubset({0,1})
        quality=m['grayscale_screen'](im,src,7,16,45)
        levels=set(round(b[0],4) for b in struct.iter_unpack('=dddd',pixels(quality)) if b[3]>0)
        assert len(levels)>2
        report[str(precision)]={'source_unchanged':True,'selection_unchanged':True,
            'intrinsic_alpha_exact':True,'selection_mask':True,'offset_size_ppi_unchanged':True,
            'foreground_unchanged':True,'quality1_binary':True,'quality16_levels':len(levels)}
        im.delete()
    slots=runpy.run_path(str(ROOT/'plug-ins/five-color-slots/five-color-slots.py'),run_name='test')
    state=Path(tempfile.mkdtemp())/'slots.json'
    panel=slots['Slots'](state)
    palette=panel.ensure_palette()
    assert state.exists()
    foreground=Gimp.context_get_foreground()
    try:
        for index in range(5):
            c=Gegl.Color.new('black'); c.set_rgba(.1*index,.2,.7,1)
            panel.picked(None,c,index); panel.use(None,index)
            assert max(abs(a-b) for a,b in zip(c.get_rgba(),Gimp.context_get_foreground().get_rgba()))<1e-6
            assert max(abs(a-b) for a,b in zip(c.get_rgba(),palette.get_entry_color(index).get_rgba()))<1e-6
        palette.set_entry_color(2,Gegl.Color.new('red'))
        panel.sync_palette()
        assert panel.colors[2]==list(palette.get_entry_color(2).get_rgba())
        restored=slots['Slots'](state)
        assert restored.colors==panel.colors
        report['five_colors']={'pick_use_all_five':True,'native_palette_sync':True,'native_to_json':True,'reload':True}
        panel.show()
        assert len(panel.areas)==5
        panel.close()
        assert panel.closed and not panel.window.get_visible()
        panel.request_path.write_text('test-reopen')
        panel.sync_palette()
        assert not panel.closed and panel.window.get_visible()
        panel.close()
        report['five_colors']['hide_and_reopen_request']=True
    finally:Gimp.context_set_foreground(foreground)
    report['success']=True
except Exception:
    report['error']=traceback.format_exc()
finally:
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if not report.get('success'): raise RuntimeError(report['error'])
