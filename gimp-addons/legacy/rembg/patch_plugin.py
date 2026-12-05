from pathlib import Path

root = Path(__file__).parent
src = root / 'plugin-source'
p = (src / 'gimp_rembg.py').read_text(encoding='utf-8')
p = p.replace('VENV_DIR = os.path.join(PLUGIN_DIR, "venv")', 'VENV_DIR = ' + repr(str(root / 'rembg-runtime')))
p = p.replace('combo.set_active(0)', 'combo.set_active(1)')
p = p.replace('proc.set_menu_label("Setup...")', 'proc.set_menu_label("Setup...")')
p = p.replace('Gimp.file_save(Gimp.RunMode.NONINTERACTIVE, temp_image, temp_in, None)', '''export_proc = Gimp.get_pdb().lookup_procedure("file-png-export")
            export_config = export_proc.create_config()
            export_config.set_property("run-mode", Gimp.RunMode.NONINTERACTIVE)
            export_config.set_property("image", temp_image)
            export_config.set_property("file", temp_in)
            export_result = export_proc.run(export_config)
            if export_result.index(0) != Gimp.PDBStatusType.SUCCESS:
                temp_image.delete()
                raise RuntimeError("Could not export layer for background removal")''')
start = p.index('            mask = layer.create_mask(Gimp.AddMaskType.BLACK)')
end = p.index('            if destructive:', start)
p = p[:start] + '''            if layer.get_mask() is not None:
                raise RuntimeError("This layer already has a mask. Duplicate it and apply the existing mask first.")
            mask = result_layer.create_mask(Gimp.AddMaskType.ALPHA)
            layer.add_alpha()
            layer.add_mask(mask)

''' + p[end:]
p = p.replace('text=True,\n                timeout=300,', 'text=True,\n                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,\n                timeout=300,')
p = p.replace('    def _do_remove(self, procedure, image, drawables, destructive=True):', '''    def _do_remove(self, procedure, image, drawables, destructive=True):
        if drawables and drawables[0].get_mask() is not None:
            Gimp.message("This layer already has a mask. Duplicate the layer and apply its existing mask before running Rembg.")
            return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, None)''')
(src / 'gimp_rembg.py').write_text(p, encoding='utf-8')
w = (src / 'rembg_worker.py').read_text(encoding='utf-8')
w = w.replace('from rembg import remove', 'from rembg import remove, new_session')
w = w.replace('result = remove(img, alpha_matting=False,', 'session = new_session(model_name, providers=["CPUExecutionProvider"])\n        result = remove(img, session=session, alpha_matting=False,')
(src / 'rembg_worker.py').write_text(w, encoding='utf-8')
