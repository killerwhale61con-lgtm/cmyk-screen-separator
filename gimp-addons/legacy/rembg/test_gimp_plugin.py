from pathlib import Path
import importlib.util
import json
from gi.repository import Gimp, Gio

root = Path('${USERPROFILE}/Documents/ChatGPT/GIMP')
installed = Path('${USERPROFILE}/AppData/Roaming/GIMP/3.2/plug-ins/gimp_rembg/gimp_rembg.py')
spec = importlib.util.spec_from_file_location('installed_rembg', installed)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
plugin.show_model_dialog = lambda title: 'u2net_human_seg'
report = {'registered': bool(Gimp.get_pdb().lookup_procedure('rembg-remove-bg-mask')), 'runs': []}
for destructive in [False, True]:
    image = Gimp.file_load(Gimp.RunMode.NONINTERACTIVE, Gio.File.new_for_path(str(root / 'rembg-runtime/Lib/site-packages/skimage/data/astronaut.png')))
    layer = image.get_layers()[0]
    proc = Gimp.get_pdb().lookup_procedure('rembg-remove-bg' if destructive else 'rembg-remove-bg-mask')
    result = plugin.RembgPlugin._do_remove(None, proc, image, [layer], destructive=destructive)
    row = {'destructive': destructive, 'status': str(result.index(0)), 'has_mask': layer.get_mask() is not None}
    if result.index(0) != Gimp.PDBStatusType.SUCCESS:
        row['error'] = str(result.index(1))
    else:
        export = Gimp.get_pdb().lookup_procedure('file-png-export')
        config = export.create_config()
        config.set_property('run-mode', Gimp.RunMode.NONINTERACTIVE)
        config.set_property('image', image)
        config.set_property('file', Gio.File.new_for_path(str(root / ('gimp-test-destructive.png' if destructive else 'gimp-test-mask.png'))))
        row['export_status'] = str(export.run(config).index(0))
    report['runs'].append(row)
    image.delete()
    (root / 'gimp-plugin-test.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
