#!/usr/bin/env python3
"""GIMP 3.2 color palette using libgimp, GTK and Windows focus APIs."""
import json
import math
import os
import sys
import time
from pathlib import Path
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('GimpUi', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GimpUi, Gtk, Gdk, Gegl, GLib

PALETTE_NAME = 'PhotoGIMP 五色スロット'
VERSION = '2.0.0'


class GimpKeyboardFocus:
    """Return keyboard focus to this plug-in's GIMP, never to another process."""
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes, self.types = ctypes, wintypes
        self.gimp_pid = os.getppid()
        self.last_window = None
        self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        signatures = {
            'GetForegroundWindow': ([], wintypes.HWND),
            'GetWindowThreadProcessId': ([wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            'IsWindowVisible': ([wintypes.HWND], wintypes.BOOL),
            'IsWindowEnabled': ([wintypes.HWND], wintypes.BOOL),
            'GetWindowRect': ([wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            'SetForegroundWindow': ([wintypes.HWND], wintypes.BOOL),
        }
        for name, (arguments, result) in signatures.items():
            function = getattr(self.user32, name)
            function.argtypes, function.restype = arguments, result
        self.enum_callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self.user32.EnumWindows.argtypes = [self.enum_callback, wintypes.LPARAM]
        self.user32.EnumWindows.restype = wintypes.BOOL

    def owner_pid(self, hwnd):
        pid = self.types.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self.ctypes.byref(pid))
        return pid.value

    def belongs_to_gimp(self, hwnd):
        return self.owner_pid(hwnd) == self.gimp_pid

    def gimp_is_active(self):
        # Include this palette and its temporary eyedropper input window.
        hwnd = self.user32.GetForegroundWindow()
        return bool(hwnd and self.owner_pid(hwnd) in (self.gimp_pid, os.getpid()))

    def available(self, hwnd):
        return bool(hwnd and self.belongs_to_gimp(hwnd) and
                    self.user32.IsWindowVisible(hwnd) and self.user32.IsWindowEnabled(hwnd))

    def remember(self):
        hwnd = self.user32.GetForegroundWindow()
        if self.available(hwnd):
            self.last_window = hwnd
        return True

    def restore(self):
        self.remember()
        if not self.available(self.last_window):
            candidates = []
            @self.enum_callback
            def collect(hwnd, unused):
                if self.available(hwnd):
                    rect = self.types.RECT()
                    if self.user32.GetWindowRect(hwnd, self.ctypes.byref(rect)):
                        candidates.append(((rect.right-rect.left)*(rect.bottom-rect.top), hwnd))
                return True
            self.user32.EnumWindows(collect, 0)
            if candidates:
                self.last_window = max(candidates, key=lambda candidate: candidate[0])[1]
        return bool(self.available(self.last_window) and
                    self.user32.SetForegroundWindow(self.last_window))


class Slots:
    def __init__(self, path=None):
        self.path = path or Path(Gimp.directory()) / 'five-color-slots.json'
        self.colors = [[0, 0, 0, 1], [1, 1, 1, 1], [1, .3, .3, 1], [1, .85, .2, 1], [.2, .5, 1, 1]]
        self.position = [12, 680]
        self.areas = []
        self.status = None
        self.keyboard_focus = None
        self.palette = None
        self.window = None
        self.closed = True
        self.request_path = self.path.with_name('five-color-slots-show.request')
        self.last_request = self.request_path.read_text() if self.request_path.exists() else ''
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding='utf-8'))
            colors = data['colors']
            if len(colors) != 5 or any(len(c) != 4 or any(not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in c) for c in colors):
                raise ValueError('保存色ファイルの形式が不正です。元ファイルは変更しません。')
            self.colors = colors
            self.position = data.get('position', self.position)

    def color(self, index):
        color = Gegl.Color.new('black')
        color.set_rgba(*self.colors[index])
        return color

    def save(self):
        temporary = self.path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps({'version': 1, 'colors': self.colors, 'position': self.position}, indent=2), encoding='utf-8')
        os.replace(temporary, self.path)

    def ensure_palette(self):
        palette = Gimp.Palette.get_by_name(PALETTE_NAME)
        if palette is None:
            palette = Gimp.Palette.new(PALETTE_NAME)
        if not palette.is_editable() or palette.get_color_count() not in (0, 5):
            raise ValueError('同名パレットが五色用ではありません。既存パレットは変更しません。')
        self.palette = palette
        if palette.get_color_count() == 0:
            for i in range(5): palette.add_entry(f'色 {i+1}', self.color(i))
        else:
            for i in range(5): palette.set_entry_color(i, self.color(i))
        palette.set_columns(1)
        if not self.path.exists(): self.save()
        return palette

    def sync_palette(self):
        try:
            request = self.request_path.read_text() if self.request_path.exists() else ''
            if request != self.last_request:
                self.last_request = request
                self.show()
        except OSError:
            pass
        # Changes made with the native dock editor are retained in the JSON too.
        if self.palette and self.palette.is_valid() and self.palette.get_color_count() == 5:
            colors = [list(self.palette.get_entry_color(i).get_rgba()) for i in range(5)]
            if any(abs(a-b)>1e-6 for c,d in zip(colors,self.colors) for a,b in zip(c,d)):
                self.colors = colors
                for i, area in enumerate(self.areas): area.set_color(self.color(i))
                try: self.save()
                except OSError as error: Gimp.message('五色の保存に失敗: '+str(error))
        return True

    def use(self, button, index):
        if not Gimp.context_set_foreground(self.color(index)):
            raise RuntimeError('前景色の設定に失敗しました')
        if self.status:
            self.status.set_text(f'色 {index + 1} を前景色に設定')
        if self.keyboard_focus:
            GLib.idle_add(self.return_to_gimp)

    def return_to_gimp(self):
        if not self.keyboard_focus.restore() and self.status:
            self.status.set_text('GIMPの画像ウィンドウを選んでください')
        return False

    def picked(self, button, color, index):
        # The public PickButton emits a Gegl.Color in screen color space.
        if not Gimp.context_set_foreground(color):
            raise RuntimeError('前景色の設定に失敗しました')
        self.colors[index] = list(color.get_rgba())
        if self.palette:
            self.palette.set_entry_color(index, color)
        if self.areas:
            self.areas[index].set_color(color)
        try:
            self.save()
        except OSError as error:
            Gimp.message(f'色は取得しましたが保存に失敗しました: {error}')
            return
        if self.status:
            self.status.set_text(f'色 {index + 1} を取得・保存しました')
        if self.keyboard_focus:
            GLib.idle_add(self.return_to_gimp)

    def show(self):
        self.closed = False
        if self.window is not None:
            self.window.show_all()
            self.window.present()
            return
        GimpUi.init('five-color-slots')
        if os.name == 'nt':
            self.keyboard_focus = GimpKeyboardFocus()
            self.keyboard_focus.remember()
        self.window = Gtk.Window(title='5色スロット')
        # Accept mouse activation normally, then return focus after the callback.
        # Disabling activation makes palette buttons unresponsive on this build.
        self.window.set_focus_on_map(False)
        self.window.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        self.window.set_resizable(False)
        self.window.set_size_request(240, -1)
        self.window.set_skip_taskbar_hint(False)
        self.window.set_keep_above(True)
        self.window.set_border_width(7)
        # Startup extensions have no stable originating image-window handle.
        # A normal floating utility stays accessible without using that handle.
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.window.add(box)
        for index in range(5):
            row = Gtk.Box(spacing=5)
            button = Gtk.Button()
            button.set_focus_on_click(False)
            content = Gtk.Box(spacing=6)
            area = GimpUi.ColorArea.new(self.color(index), GimpUi.ColorAreaType.FLAT, Gdk.ModifierType(0))
            area.set_size_request(27, 23)
            self.areas.append(area)
            content.pack_start(area, False, False, 0)
            content.pack_start(Gtk.Label(label=f'色 {index + 1}'), False, False, 0)
            button.add(content)
            button.connect('clicked', self.use, index)
            button.set_tooltip_text('前景色に設定 → Alt+Backspaceで塗りつぶし')
            row.pack_start(button, True, True, 0)
            pick = GimpUi.PickButton.new()
            pick.set_focus_on_click(False)
            pick.set_tooltip_text(f'色 {index + 1}: キャンバスの表示色を取得（Escで中止）')
            pick.connect('color-picked', self.picked, index)
            row.pack_start(pick, False, False, 0)
            box.pack_start(row, False, False, 0)
        self.status = Gtk.Label(label='取得: スポイト → 画面')
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(16)
        box.pack_start(self.status, False, False, 2)
        self.window.connect('configure-event', self.moved)
        self.window.connect('delete-event', self.close)
        self.window.move(*self.position)
        self.window.show_all()
        if self.keyboard_focus:
            self.sync_visibility()
            GLib.timeout_add(150, self.sync_visibility)
        self.save()

    def sync_visibility(self):
        self.keyboard_focus.remember()
        visible = not self.closed and self.keyboard_focus.gimp_is_active()
        if visible != self.window.get_visible():
            # set_focus_on_map(False) prevents reappearance from stealing input.
            self.window.set_visible(visible)
        return True

    def moved(self, window, event):
        position = list(window.get_position())
        if position != self.position:
            self.position = position
            try:
                self.save()
            except OSError:
                pass
        return False

    def close(self, *args):
        self.closed = True
        self.window.hide()
        return True


class FiveColorSlots(Gimp.PlugIn):
    def do_set_i18n(self, name):
        return False, None, None

    def do_query_procedures(self):
        return ['extension-five-color-slots', 'photo-five-color-slots-show']

    def do_create_procedure(self, name):
        if name == 'photo-five-color-slots-show':
            procedure = Gimp.ImageProcedure.new(self, name, Gimp.PDBProcType.PLUGIN, self.request_show, None)
            procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.ALWAYS)
            procedure.set_menu_label('五色パネル：編集・スポイト…')
            procedure.set_documentation('五色パネルを再表示', '閉じた五行スポイトを再起動せず開きます。常設タブはウィンドウ→ドッキング可能なダイアログ→パレットから五色の見本をダブルクリック。',name)
            procedure.set_attribution('Local customization','GPL-3.0-or-later','2026')
            procedure.add_menu_path('<Image>/色分解ツール')
            return procedure
        procedure = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PERSISTENT, self.run, None)
        procedure.set_documentation('5色スロット', '標準パレットドックと五行スポイトを同期します。', name)
        procedure.set_attribution('Local customization', 'Local customization', '2026')
        return procedure

    def run(self, procedure, config, data):
        log = Path(Gimp.directory()) / 'five-color-slots-startup.log'
        def stage(message):
            with log.open('a', encoding='utf-8') as stream:
                stream.write(message + '\n')
        stage('run')
        # Release GIMP startup before initializing GTK or doing any PDB calls.
        procedure.persistent_ready()
        stage('ready')
        self.persistent_enable()
        stage('persistent enabled')
        try:
            GimpUi.init('five-color-slots')
            self.panel = Slots()
            stage('state loaded')
            self.panel.ensure_palette()
            GLib.timeout_add(500, self.panel.sync_palette)
            stage('native palette and reopen menu ready')
            Gtk.main()
        except Exception as error:
            Gimp.message(f'5色スロット: {error}')
            return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(error)))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())

    def request_show(self, procedure, run_mode, image, drawables, config, data):
        try:
            (Path(Gimp.directory())/'five-color-slots-show.request').write_text(str(time.time_ns()))
            return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())
        except Exception as error:
            return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(error)))


if __name__ == '__main__':
    Gimp.main(FiveColorSlots.__gtype__, sys.argv)
