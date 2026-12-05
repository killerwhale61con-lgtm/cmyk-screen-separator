#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""GIMP 3.2 色分解ツール。追加Pythonパッケージ不要。"""
import os
import sys
import struct
import colorsys
import tempfile
import shutil
import traceback
from collections import Counter
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl, Gio, GLib, GObject

CHANNELS = [('C', 'シアン', 45.0), ('M', 'マゼンタ', 75.0),
            ('Y', 'イエロー', 0.0), ('K', 'ブラック', 45.0)]
FORMAT = "R'G'B'A double"

def call(name, **kwargs):
    proc = Gimp.get_pdb().lookup_procedure(name)
    if proc is None:
        raise RuntimeError('必要なAPIがありません：' + name)
    cfg = proc.create_config()
    for key, value in kwargs.items():
        key = key.replace('_', '-')
        if key == 'drawables':
            cfg.set_core_object_array(key, value)
        else:
            cfg.set_property(key, value)
    result = proc.run(cfg)
    if result.index(0) != Gimp.PDBStatusType.SUCCESS:
        raise RuntimeError(name + '：' + str([result.index(i) for i in range(result.length())]))
    return result

def color_name(rgb):
    """一般的な日本語色名。JISの測色による厳密な色名判定ではない。"""
    r, g, b = rgb
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < .12:
        return '黒' if v < .15 else '白' if v > .9 else '灰色'
    h *= 360
    if h < 15 or h >= 345: name = '赤'
    elif h < 45: name = '茶色' if v < .7 else '橙色'
    elif h < 70: name = '黄'
    elif h < 100: name = '黄緑'
    elif h < 165: name = '緑'
    elif h < 195: name = '水色'
    elif h < 255: name = '青'
    elif h < 285: name = '青紫'
    elif h < 315: name = '紫'
    else: name = '赤紫'
    if name == '赤' and s < .6 and v > .7: return '桃色'
    if v < .65: return '暗い' + name
    if s < .6: return '薄い' + name
    return name

def rectangle(x, y, w, h):
    return Gegl.Rectangle.new(x, y, w, h)

def poster_separate(image, source, progress=None):
    """元の精度を保ったGEGL処理とタイル分割。アルファを量子化しない。"""
    if not isinstance(source, Gimp.Layer) or source.is_group():
        raise ValueError('通常の画像レイヤーを1枚選択してください。')
    if image.get_base_type() == Gimp.ImageBaseType.INDEXED:
        raise ValueError('インデックス画像は、先にRGB画像へ変換してください。')
    update = progress or (lambda value: Gimp.progress_update(value))
    w, h = source.get_width(), source.get_height()
    tmp = Gimp.Image.new_with_precision(w, h, image.get_base_type(), image.get_precision())
    tmp.undo_disable()
    group = None
    buffers = {}
    old_visible = source.get_visible()
    old_selected = image.get_selected_layers()
    image.undo_group_start()
    try:
        copy = Gimp.Layer.new_from_drawable(source, tmp)
        tmp.insert_layer(copy, None, 0)
        copy.set_offsets(0, 0)
        copy.set_visible(True)
        copy.set_opacity(100)
        copy.set_mode(Gimp.LayerMode.NORMAL)
        if copy.get_mask() is not None:
            copy.remove_mask(Gimp.MaskApplyMode.APPLY)
        copy.merge_filters()
        # GEGL posterize also quantizes alpha. Keep a tiled COW snapshot and
        # restore the original effective alpha, including values below 1/255.
        original_buffer = copy.get_buffer().dup()
        # No source selection is copied: always process the entire selected layer.
        if not copy.posterize(3):
            raise RuntimeError('レベル3のポスタリゼーションに失敗しました。')
        buf = copy.get_buffer()
        group = Gimp.GroupLayer.new(image, 'ポスタリゼーション色分解（レベル3）')
        image.insert_layer(group, source.get_parent(), image.get_item_position(source))
        group.set_visible(False)
        group.set_mode(Gimp.LayerMode.NORMAL)
        group.set_opacity(source.get_opacity())
        layers, buffers, used_names = {}, {}, Counter()
        offsets = source.get_offsets()
        ox, oy = offsets[-2:]
        total = ((w + 255) // 256) * ((h + 127) // 128)
        done = 0
        for y in range(0, h, 128):
            for x in range(0, w, 256):
                tw, th = min(256, w-x), min(128, h-y)
                rect = rectangle(x, y, tw, th)
                raw = bytearray(buf.get(rect, 1.0, FORMAT, Gegl.AbyssPolicy.NONE))
                original = bytes(original_buffer.get(rect, 1.0, FORMAT, Gegl.AbyssPolicy.NONE))
                for byte in range(24, 32): raw[byte::32] = original[byte::32]
                tiles = {}
                # Large flat ink areas are common in T-shirt artwork.
                # Compare in C before entering the per-pixel fallback.
                if raw == raw[:32] * (tw * th):
                    r, g, b, a = struct.unpack('=dddd', raw[:32])
                    if a > 0: tiles[(r,g,b)] = raw
                else:
                    for i, (r, g, b, a) in enumerate(struct.iter_unpack('=dddd', raw)):
                        if a <= 0: continue
                        key = (r, g, b)
                        target = tiles.get(key)
                        if target is None:
                            target = tiles[key] = bytearray(len(raw))
                        start = i * 32
                        target[start:start+32] = raw[start:start+32]
                for key, data in tiles.items():
                    if key not in layers:
                        name = color_name(key)
                        used_names[name] += 1
                        if used_names[name] > 1: name += '（' + str(used_names[name]) + '）'
                        typ = Gimp.ImageType.RGBA_IMAGE if image.get_base_type() == Gimp.ImageBaseType.RGB else Gimp.ImageType.GRAYA_IMAGE
                        layer = Gimp.Layer.new(image, name, w, h, typ, 100, Gimp.LayerMode.NORMAL)
                        image.insert_layer(layer, group, len(layers))
                        layer.set_offsets(ox, oy)
                        layer.set_visible(True)
                        layers[key] = layer
                        buffers[key] = layer.get_buffer()
                    buffers[key].set(rect, FORMAT, bytes(data))
                done += 1
                update(done / total)
        for key, bufout in buffers.items():
            bufout.flush()
            layers[key].update(0, 0, w, h)
        group.set_visible(True)
        source.set_visible(False)
        image.set_selected_layers([group])
        return group, layers
    except Exception:
        # Drawable buffers are remote, write-back GEGL buffers. Flush while
        # their layers still exist; deleting first can abort libgimp on GC.
        for pending in buffers.values(): pending.flush()
        buffers.clear()
        if group is not None and group.is_valid(): image.remove_layer(group)
        source.set_visible(old_visible)
        image.set_selected_layers(old_selected)
        raise
    finally:
        image.undo_group_end()
        tmp.delete()
        Gimp.displays_flush()

def newsprint(layer, angle):
    filt = Gimp.DrawableFilter.new(layer, 'gegl:newsprint', '新聞印刷')
    cfg = filt.get_config()
    settings = {'color-model':'black-on-white', 'pattern':'circle',
                'period':7.0, 'angle':angle, 'aa-samples':128,
                'turbulence':0.0, 'blocksize':-1.0, 'angleboost':0.0}
    for key, value in settings.items(): cfg.set_property(key, value)
    for key, value in settings.items():
        if cfg.get_property(key) != value: raise RuntimeError('新聞印刷設定の不一致：' + key)
    filt.update()
    layer.merge_filter(filt)
    return settings

def cmyk_separate(image, width, height, ppi, directory, show=True):
    if width < 1 or height < 1 or not 1 <= ppi <= 1200:
        raise ValueError('画像寸法は1 px以上、解像度は1～1200 PPIで指定してください。')
    directory = os.path.abspath(directory)
    if not os.path.isdir(directory): raise ValueError('存在する出力フォルダーを指定してください。')
    destinations = [os.path.join(directory, c + '.jpeg') for c, _, _ in CHANNELS]
    if any(os.path.exists(p) for p in destinations):
        raise FileExistsError('C.jpeg / M.jpeg / Y.jpeg / K.jpeg が既に存在します。別のフォルダーを指定してください。')
    tmp, separated = None, None
    stage = tempfile.mkdtemp(prefix='.screen-separation-', dir=directory)
    committed = []
    try:
        tmp = image.duplicate()
        tmp.undo_disable()
        if tmp.get_base_type() != Gimp.ImageBaseType.RGB: tmp.convert_rgb()
        Gimp.context_push()
        try:
            Gimp.context_set_background(Gegl.Color.new('white'))
            Gimp.context_set_interpolation(Gimp.InterpolationType.NOHALO)
            tmp.flatten()
            if (width, height) != (tmp.get_width(), tmp.get_height()): tmp.scale(width, height)
        finally:
            Gimp.context_pop()
        tmp.set_resolution(ppi, ppi)
        result = call('plug-in-decompose', run_mode=Gimp.RunMode.NONINTERACTIVE,
                      image=tmp, drawables=[tmp.get_layers()[0]], decompose_type='cmyk',
                      layers_mode=True, use_registration=False)
        separated = result.index(1)
        separated.set_resolution(ppi, ppi)
        layers = separated.get_layers()
        if len(layers) != 4: raise RuntimeError('CMYKの4レイヤーが生成されませんでした。')
        separated.undo_group_start()
        try:
            for index, ((channel, name, angle), layer) in enumerate(zip(CHANNELS, layers)):
                Gimp.progress_set_text(name + '：反転・新聞印刷・JPEG出力')
                layer.set_name(name)
                call('gimp-drawable-invert', drawable=layer, linear=False)
                newsprint(layer, angle)
                single = Gimp.Image.new(width, height, Gimp.ImageBaseType.GRAY)
                try:
                    single.undo_disable()
                    single.set_resolution(ppi, ppi)
                    plate = Gimp.Layer.new_from_drawable(layer, single)
                    single.insert_layer(plate, None, 0)
                    plate.set_visible(True)
                    if plate.has_alpha(): plate.remove_alpha()
                    call('file-jpeg-export', run_mode=Gimp.RunMode.NONINTERACTIVE,
                         image=single, file=Gio.File.new_for_path(os.path.join(stage, channel+'.jpeg')),
                         quality=1.0, smoothing=0.0, optimize=True, progressive=False,
                         cmyk=False, sub_sampling='sub-sampling-1x1', include_exif=False,
                         include_iptc=False, include_xmp=False, include_color_profile=False,
                         include_thumbnail=False, include_comment=False)
                finally:
                    single.delete()
                Gimp.progress_update((index+1)/4)
        finally:
            separated.undo_group_end()
        for (channel, _, _), dest in zip(CHANNELS, destinations):
            # Windows rename fails if target exists; never replace another file.
            os.rename(os.path.join(stage, channel+'.jpeg'), dest)
            committed.append(dest)
        if show: Gimp.Display.new(separated)
        return separated
    except Exception:
        for path in committed: os.unlink(path)
        if separated is not None: separated.delete()
        raise
    finally:
        if tmp is not None: tmp.delete()
        shutil.rmtree(stage)

def grayscale_screen(image, source, period=7.0, quality=128, angle=45.0):
    """Process an isolated copy, insert only on success; selection becomes a mask.

    No changes to source pixels, visibility, selection, dimensions or resolution.
    Existing layer masks and live filters are baked only in the working copy.
    """
    if not isinstance(source, Gimp.Layer) or source.is_group():
        raise ValueError('通常の画像レイヤーを1枚選択してください。')
    if not 1 <= period <= 200 or not 1 <= quality <= 128 or not -180 <= angle <= 180:
        raise ValueError('周期1～200 px、品質1～128、角度−180～180°で指定してください。')
    tmp = Gimp.Image.new_with_precision(source.get_width(), source.get_height(),
                                        image.get_base_type(), image.get_precision())
    result = None
    selected = image.get_selected_layers()
    image.undo_group_start()
    try:
        tmp.undo_disable()
        layer = Gimp.Layer.new_from_drawable(source, tmp)
        tmp.insert_layer(layer, None, 0)
        layer.set_offsets(0, 0)
        layer.set_lock_content(False)
        layer.set_lock_alpha(False)
        if layer.get_mask() is not None:
            layer.remove_mask(Gimp.MaskApplyMode.APPLY)
        layer.merge_filters()
        original_alpha = layer.get_buffer().dup()
        # Native desaturate uses luminance, not the currently selected ink hue.
        if image.get_base_type() == Gimp.ImageBaseType.RGB:
            if not layer.desaturate(Gimp.DesaturateMode.LUMINANCE):
                raise RuntimeError('脱色に失敗しました。')
        filt = Gimp.DrawableFilter.new(layer, 'gegl:newsprint', '単色網点')
        cfg = filt.get_config()
        for key, value in {'color-model':'black-on-white', 'pattern':'circle',
                           'period':float(period), 'aa-samples':int(quality),
                           'angle':float(angle), 'turbulence':0.0,
                           'blocksize':-1.0, 'angleboost':0.0}.items():
            cfg.set_property(key, value)
            if cfg.get_property(key) != value:
                raise RuntimeError('新聞印刷設定の不一致：'+key)
        filt.update()
        layer.merge_filter(filt)
        # GEGL operations use float intermediates. Restore alpha byte for byte,
        # including sub-8-bit and double-precision values.
        buffer = layer.get_buffer()
        for y in range(0, layer.get_height(), 128):
            for x in range(0, layer.get_width(), 256):
                area = rectangle(x,y,min(256,layer.get_width()-x),min(128,layer.get_height()-y))
                rgba = bytearray(buffer.get(area,1.0,FORMAT,Gegl.AbyssPolicy.NONE))
                alpha = bytes(original_alpha.get(area,1.0,FORMAT,Gegl.AbyssPolicy.NONE))
                for byte in range(24,32): rgba[byte::32] = alpha[byte::32]
                buffer.set(area,FORMAT,bytes(rgba))
        buffer.flush()
        layer.update(0,0,layer.get_width(),layer.get_height())
        result = Gimp.Layer.new_from_drawable(layer, image)
        image.insert_layer(result, source.get_parent(), image.get_item_position(source))
        result.set_offsets(*source.get_offsets()[-2:])
        result.set_name('グレースケール網点')
        result.set_visible(True)
        if not Gimp.Selection.is_empty(image):
            mask = result.create_mask(Gimp.AddMaskType.SELECTION)
            if not result.add_mask(mask):
                raise RuntimeError('選択範囲マスクの追加に失敗しました。')
        image.set_selected_layers([result])
        return result
    except Exception:
        if result is not None and result.is_valid():
            image.remove_layer(result)
        image.set_selected_layers(selected)
        raise
    finally:
        tmp.delete()
        image.undo_group_end()
        Gimp.displays_flush()

def grayscale_dialog():
    gi.require_version('Gtk', '3.0')
    gi.require_version('GimpUi', '3.0')
    from gi.repository import Gtk, GimpUi
    GimpUi.init('screen-separation')
    dialog = Gtk.Dialog(title='単色網点（グレースケール）', modal=True)
    dialog.add_button('キャンセル', Gtk.ResponseType.CANCEL)
    dialog.add_button('複製して実行', Gtk.ResponseType.OK)
    grid = Gtk.Grid(column_spacing=12, row_spacing=10, margin=16)
    dialog.get_content_area().add(grid)
    spins=[]
    for row,(label,lo,hi,value) in enumerate([
            ('周期（px）',1,200,7),('品質（AAサンプル数）',1,128,128),
            ('角度（度）',-180,180,45)]):
        spin=Gtk.SpinButton.new_with_range(lo,hi,1)
        spin.set_value(value)
        grid.attach(Gtk.Label(label=label,xalign=0),0,row,1,1)
        grid.attach(spin,1,row,1,1)
        spins.append(spin)
    def preset(button):
        for spin,value in zip(spins,[7,128,45]): spin.set_value(value)
    button=Gtk.Button(label='標準に戻す：周期7・品質128・45°')
    button.connect('clicked',preset)
    grid.attach(button,0,3,2,1)
    grid.attach(Gtk.Label(label='円形・黒／白。選択範囲は結果のマスクに使用。\n元レイヤーと選択範囲を保持します。前景色は変更しません。\n標準品質128。100%表示で評価してください。',xalign=0),0,4,2,1)
    dialog.show_all()
    response=dialog.run()
    values=(spins[0].get_value(),spins[1].get_value_as_int(),spins[2].get_value())
    dialog.destroy()
    return values if response == Gtk.ResponseType.OK else None

def cmyk_dialog(image):
    gi.require_version('Gtk', '3.0')
    gi.require_version('GimpUi', '3.0')
    from gi.repository import Gtk, GimpUi
    GimpUi.init('screen-separation')
    dialog = Gtk.Dialog(title='CMYK4色分解', modal=True)
    dialog.add_button('キャンセル', Gtk.ResponseType.CANCEL)
    dialog.add_button('分解して出力', Gtk.ResponseType.OK)
    grid = Gtk.Grid(column_spacing=12, row_spacing=10, margin=16)
    dialog.get_content_area().add(grid)
    spins = []
    for row, (label, value, maximum) in enumerate([
            ('幅（px）', image.get_width(), 100000),
            ('高さ（px）', image.get_height(), 100000),
            ('解像度（PPI）', min(image.get_resolution()[-2],1200), 1200)]):
        spin = Gtk.SpinButton.new_with_range(1, maximum, 1)
        spin.set_value(value)
        grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
        grid.attach(spin, 1, row, 1, 1)
        spins.append(spin)
    lock = Gtk.CheckButton(label='元の縦横比を保持')
    lock.set_active(True)
    grid.attach(lock, 0, 3, 2, 1)
    busy = [False]
    ratio = image.get_width()/image.get_height()
    def changed(spin, index):
        if busy[0] or not lock.get_active(): return
        busy[0] = True
        spins[1-index].set_value(round(spin.get_value()/ratio if index == 0 else spin.get_value()*ratio))
        busy[0] = False
    spins[0].connect('value-changed', changed, 0)
    spins[1].connect('value-changed', changed, 1)
    chooser = Gtk.FileChooserButton(title='JPEGの出力先', action=Gtk.FileChooserAction.SELECT_FOLDER)
    grid.attach(Gtk.Label(label='JPEGの出力先', xalign=0), 0, 4, 1, 1)
    grid.attach(chooser, 1, 4, 1, 1)
    grid.attach(Gtk.Label(label='元画像を保持し、可視レイヤーを白地に統合した複製を処理します。\n周期7 px／円形／品質128　C45°・M75°・Y0°・K45°\nPPIのみの変更ではピクセル数は変わりません。', xalign=0), 0, 5, 2, 1)
    dialog.show_all()
    response = dialog.run()
    result = ([s.get_value_as_int() for s in spins], chooser.get_filename())
    dialog.destroy()
    if response != Gtk.ResponseType.OK: return None
    if not result[1]: raise ValueError('JPEGの出力先を選択してください。')
    return (*result[0], result[1])

def run(procedure, run_mode, image, drawables, config, data):
    try:
        Gegl.init(None)
        if data == 'gray':
            if len(drawables) != 1: raise ValueError('画像レイヤーを1枚だけ選択してください。')
            if run_mode == Gimp.RunMode.INTERACTIVE:
                args = grayscale_dialog()
                if args is None: return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            else:
                args = tuple(config.get_property(k) for k in ('period','quality','angle'))
            Gimp.progress_init('単色網点（グレースケール）')
            grayscale_screen(image,drawables[0],*args)
        elif data == 'poster':
            if len(drawables) != 1: raise ValueError('画像レイヤーを1枚だけ選択してください。')
            Gimp.progress_init('全色を抽出しています（レベル3）')
            poster_separate(image, drawables[0])
        else:
            if run_mode == Gimp.RunMode.INTERACTIVE:
                args = cmyk_dialog(image)
                if args is None: return procedure.new_return_values(Gimp.PDBStatusType.CANCEL, GLib.Error())
            else:
                args = (config.get_property('width') or image.get_width(),
                        config.get_property('height') or image.get_height(),
                        config.get_property('ppi'), config.get_property('directory'))
            Gimp.progress_init('CMYK4色分解')
            cmyk_separate(image, *args)
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())
    except Exception as error:
        traceback.print_exc()
        Gimp.message('色分解ツール：' + str(error))
        return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(error)))
    finally:
        Gimp.progress_end()

class ScreenSeparation(Gimp.PlugIn):
    def do_query_procedures(self):
        return ['python-fu-screen-cmyk', 'python-fu-screen-poster', 'python-fu-screen-gray']
    def do_set_i18n(self, name):
        return False, None, None
    def do_create_procedure(self, name):
        mode = name.rsplit('-',1)[-1]
        proc = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, run, mode)
        proc.set_image_types('RGB*, GRAY*')
        proc.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        proc.set_menu_label({'poster':'ポスタリゼーション色分解', 'gray':'単色網点（グレースケール）…', 'cmyk':'CMYK4色分解…'}[mode])
        proc.add_menu_path('<Image>/色分解ツール')
        proc.set_documentation('シルクスクリーン印刷向け色分解', '元画像を保持して色別レイヤーを作成します。', name)
        proc.set_attribution('Codex', 'GPL-3.0-or-later', '2026')
        if mode == 'gray':
            flags = GObject.ParamFlags.READWRITE
            proc.add_double_argument('period','周期（px）','基準解像度での1周期の画素数',1,200,7,flags)
            proc.add_int_argument('quality','品質','アンチエイリアスの平均サンプル数',1,128,128,flags)
            proc.add_double_argument('angle','角度（度）','網点の回転角',-180,180,45,flags)
        if mode == 'cmyk':
            flags = GObject.ParamFlags.READWRITE
            proc.add_int_argument('width','幅（px）','0で元の幅',0,100000,0,flags)
            proc.add_int_argument('height','高さ（px）','0で元の高さ',0,100000,0,flags)
            proc.add_double_argument('ppi','解像度（PPI）','出力解像度',1,1200,300,flags)
            proc.add_string_argument('directory','出力先','JPEGを保存する既存フォルダー','',flags)
        return proc

if __name__ == '__main__':
    Gimp.main(ScreenSeparation.__gtype__, sys.argv)
