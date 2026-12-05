import json, runpy, tempfile, traceback
from pathlib import Path
import gi
gi.require_version('GimpUi','3.0')
from gi.repository import Gimp, GimpUi, Gegl
ROOT=Path(__file__).resolve().parents[1]
out={'gimp':Gimp.version()}
old=Gimp.context_get_foreground()
try:
    GimpUi.init('six-color-test')
    module=runpy.run_path(str(ROOT/'plug-ins/five-color-slots/five-color-slots.py'),run_name='test')
    # Test in isolated profile only. This palette is synthetic, not user's data.
    palette=Gimp.Palette.get_by_name(module['PALETTE_NAME'])
    if palette is None: palette=Gimp.Palette.new(module['PALETTE_NAME'])
    while palette.get_color_count(): palette.delete_entry(0)
    expected=[]
    for i in range(6):
        color=Gegl.Color.new('black');color.set_rgba(i/7,.2,.4,1)
        expected.append(list(color.get_rgba()));palette.add_entry('test '+str(i),color)
    state=Path(tempfile.mkdtemp())/'state.json'
    state.write_text(json.dumps({'colors':[[0,0,0,1]]*5,'position':[12,90]}))
    panel=module['Slots'](state)
    panel.ensure_palette()
    assert panel.colors==expected, 'native six colors were overwritten by legacy JSON'
    panel.show()
    assert len(panel.areas)==6 and len(panel.buttons)==6
    assert panel.selection is not None
    scales=[c for c in panel.selection.get_right_vbox().get_children() if isinstance(c,GimpUi.ColorSelector)]
    assert scales and not scales[0].get_model_visible(GimpUi.ColorSelectorModel.HSV)
    for i in range(6):
        panel.use(None,i)
        color=Gegl.Color.new('black');color.set_rgba(.12,.34,(i+1)/7,1)
        panel.selection.set_color(color)
        assert panel.active_index==i
        assert max(abs(a-b) for a,b in zip(panel.color(i).get_rgba(),color.get_rgba()))<1e-6
        assert max(abs(a-b) for a,b in zip(palette.get_entry_color(i).get_rgba(),color.get_rgba()))<1e-6
    panel.picked(None,Gegl.Color.new('red'),5)
    assert panel.active_index==5 and panel.colors[5]==[1,0,0,1]
    palette.set_entry_color(2,Gegl.Color.new('blue'))
    panel.sync_palette()
    assert panel.colors[2]==[0,0,1,1]
    restored=module['Slots'](state)
    assert restored.colors==panel.colors
    # Lossless JSON restores values that GPL cannot retain, including alpha.
    panel.use(None,5)
    alpha=Gegl.Color.new('black');alpha.set_rgba(.123456789,.234567891,.345678912,.456789123)
    panel.picked(None,alpha,5)
    saved=list(panel.colors[5])
    palette.set_entry_color(5,Gegl.Color.new('white'))
    reloaded=module['Slots'](state);reloaded.ensure_palette()
    assert reloaded.colors[5]==saved
    panel.close();panel.show();assert panel.window.get_visible()
    panel.close()
    out.update(success=True,six_native_colors_preserved=True,legacy_json_migrated=True,
        all_six_editor_updates=True,native_palette_bidirectional=True,
        sixth_picker=True,persistence=True,hide_reopen=True)
except Exception:out['error']=traceback.format_exc()
finally:
    Gimp.context_set_foreground(old)
    (ROOT/'verification/six-color-editor.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
if not out.get('success'):raise RuntimeError(out['error'])
