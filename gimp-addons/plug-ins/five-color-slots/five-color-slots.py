#!/usr/bin/env python3
"""GIMP 3.2 color palette using libgimp, GTK and Windows focus APIs."""
import json
import math
import os
import sys
from pathlib import Path
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('GimpUi', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, GimpUi, Gtk, Gdk, Gegl, GLib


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
        visible = self.keyboard_focus.gimp_is_active()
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
        Gtk.main_quit()
        return False


class FiveColorSlots(Gimp.PlugIn):
    def do_query_procedures(self):
        return ['extension-five-color-slots']

    def do_create_procedure(self, name):
        procedure = Gimp.Procedure.new(self, name, Gimp.PDBProcType.PERSISTENT, self.run, None)
        procedure.set_documentation('5色スロット', '起動時に5色のフローティングパネルを表示します。', name)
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
            self.panel = Slots()
            stage('state loaded')
            self.panel.show()
            stage('window shown')
            Gtk.main()
        except Exception as error:
            Gimp.message(f'5色スロット: {error}')
            return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR, GLib.Error(str(error)))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, GLib.Error())


if __name__ == '__main__':
    Gimp.main(FiveColorSlots.__gtype__, sys.argv)
