#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""GIMP 3 native palette persistence. No independent windows or UI procedures."""
import json
import math
import os
import sys
from pathlib import Path
import gi
gi.require_version('Gimp', '3.0')
gi.require_version('Gegl', '0.4')
from gi.repository import Gimp, Gegl, GLib

PALETTE_NAME = 'PhotoGIMP 五色スロット'
VERSION = '4.0.0'


class Slots:
    def __init__(self, path=None):
        self.path = path or Path(Gimp.directory()) / 'five-color-slots.json'
        self.colors = [[0,0,0,1], [1,1,1,1], [1,.3,.3,1],
                       [1,.85,.2,1], [.2,.5,1,1], [1,1,1,1]]
        self.state = {}
        self.palette = None
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding='utf-8'))
            colors = self.state['colors']
            if len(colors) not in (5,6) or any(
                    len(c) != 4 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in c)
                    or not 0 <= c[3] <= 1 for c in colors):
                raise ValueError('保存色ファイルが不正です。元ファイルは変更しません。')
            self.colors = colors

    def color(self, index):
        color = Gegl.Color.new('black')
        color.set_rgba(*self.colors[index])
        return color

    def save(self):
        data = dict(self.state, version=2, colors=self.colors)
        temporary = self.path.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(temporary,self.path)
        self.state = data

    def ensure_palette(self):
        palette = Gimp.Palette.get_by_name(PALETTE_NAME)
        if palette is None: palette = Gimp.Palette.new(PALETTE_NAME)
        count = palette.get_color_count()
        if not palette.is_editable() or count not in (0,5,6):
            raise ValueError('同名パレットを安全に同期できません。既存パレットは変更しません。')
        self.palette = palette
        if count == 0:
            for i in range(len(self.colors)): palette.add_entry(f'色 {i+1}',self.color(i))
        elif self.state.get('version',1) >= 2 and count == len(self.colors):
            # Native GPL cannot retain alpha or full RGB precision.
            for i in range(count): palette.set_entry_color(i,self.color(i))
        else:
            # First migration: preserve the current native palette, including
            # a sixth entry added by the user while an older plug-in was active.
            self.colors = [list(palette.get_entry_color(i).get_rgba()) for i in range(count)]
        palette.set_columns(1)
        self.save()
        return palette

    def sync_palette(self):
        if self.palette and self.palette.is_valid() and self.palette.get_color_count() in (5,6):
            colors = [list(self.palette.get_entry_color(i).get_rgba())
                      for i in range(self.palette.get_color_count())]
            if len(colors) != len(self.colors) or any(
                    abs(a-b)>1e-6 for c,d in zip(colors,self.colors) for a,b in zip(c,d)):
                self.colors = colors
                try: self.save()
                except OSError as error: Gimp.message('パレットの保存に失敗: '+str(error))
        return True


class FiveColorSlots(Gimp.PlugIn):
    def do_set_i18n(self,name): return False,None,None

    def do_query_procedures(self):
        return ['extension-five-color-slots']

    def do_create_procedure(self,name):
        if name != 'extension-five-color-slots': return None
        procedure = Gimp.Procedure.new(self,name,Gimp.PDBProcType.PERSISTENT,self.run,None)
        procedure.set_documentation('標準パレットの保存補助',
                                    '標準ドックのパレットを同期保存します。独立画面は開きません。',name)
        procedure.set_attribution('Local customization','GPL-3.0-or-later','2026')
        return procedure

    def run(self,procedure,config,data):
        procedure.persistent_ready()
        self.persistent_enable()
        try:
            self.panel = Slots()
            self.panel.ensure_palette()
            GLib.timeout_add(500,self.panel.sync_palette)
            GLib.MainLoop().run()
        except Exception as error:
            Gimp.message('パレット同期: '+str(error))
            return procedure.new_return_values(Gimp.PDBStatusType.EXECUTION_ERROR,GLib.Error(str(error)))
        return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS,GLib.Error())


if __name__ == '__main__':
    Gimp.main(FiveColorSlots.__gtype__,sys.argv)
