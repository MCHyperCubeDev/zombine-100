# -*- coding: utf-8 -*-
import client.extraClientApi as clientApi
from client.ui.viewBinder import ViewBinder


ScreenNode = clientApi.GetScreenNodeCls()


class HudScreen(ScreenNode):
    def __init__(self, namespace, name, param):
        ScreenNode.__init__(self, namespace, name, param)
        self.instance = param.get("instance") if isinstance(param, dict) else None
        self.click_count = 0
        print("HudScreen init")

    def Create(self):
        print("HudScreen Create")

    @ViewBinder.binding(ViewBinder.BF_ButtonClickUp, "#exit_button_clicked")
    def on_exit_button_clicked(self, args):
        self.click_count += 1
        print("Exit button clicked {} times".format(self.click_count))

    def OnDestroy(self):
        print("HudScreen Destroy")
