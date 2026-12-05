"""Verify native palette migration/persistence and absence of independent UI."""
import json, runpy, tempfile, traceback
from pathlib import Path
from gi.repository import Gimp,Gegl
ROOT=Path(__file__).resolve().parents[1]
out={'gimp':Gimp.version(),'version':'4.0.0'}
try:
    module=runpy.run_path(str(ROOT/'plug-ins/five-color-slots/five-color-slots.py'),run_name='test')
    palette=Gimp.Palette.get_by_name(module['PALETTE_NAME'])
    if palette is None: palette=Gimp.Palette.new(module['PALETTE_NAME'])
    while palette.get_color_count(): palette.delete_entry(0)
    expected=[]
    for i in range(6):
        color=Gegl.Color.new('black');color.set_rgba(i/7,.2,.4,1)
        expected.append(list(color.get_rgba()));palette.add_entry(str(i),color)
    state=Path(tempfile.mkdtemp())/'state.json'
    state.write_text(json.dumps({'colors':[[0,0,0,1]]*5}))
    backend=module['Slots'](state)
    backend.ensure_palette()
    assert backend.colors==expected
    assert not hasattr(backend,'show') and not hasattr(backend,'window')
    assert 'photo-five-color-slots-show' not in module['FiveColorSlots'].do_query_procedures(None)
    for i in range(6):
        color=Gegl.Color.new('black');color.set_rgba(.123456789,.234567891,i/7,.456789123)
        palette.set_entry_color(i,color);backend.sync_palette()
        assert backend.colors[i]==list(color.get_rgba())
    saved=list(backend.colors)
    palette.set_entry_color(5,Gegl.Color.new('white'))
    reloaded=module['Slots'](state);reloaded.ensure_palette()
    assert reloaded.colors==saved
    out.update(success=True,six_native_colors_preserved=True,legacy_json_migrated=True,
               full_precision_alpha_retained=True,native_edits_saved=True,independent_ui_removed=True,
               legacy_ui_menu_removed=True)
except Exception:out['error']=traceback.format_exc()
finally:(ROOT/'verification/six-color-editor.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
if not out.get('success'):raise RuntimeError(out['error'])
