# -*- coding: utf-8 -*-
#
import client.extraClientApi as clientApi
CustomUIScreenProxy = clientApi.GetUIScreenProxyCls()

class HudScreenProxy(CustomUIScreenProxy):
    def __init__(self, screenName, screenNode):
        CustomUIScreenProxy.__init__(self, screenName, screenNode)

    def OnCreate(self):
        print("ScreenProxy Create")

    def OnDestroy(self):
        print("ScreenProxy Destroy")

    # def Button(self,args):
    #     screen = self.GetScreenNode()
    #     button_name="open_window"
    #     buttonPath="/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/safezone_screen_panel/root_screen_panel/{}".format(button_name)
    #     open_window_button=screen.GetBaseUIControl(buttonPath).asButton()
    #     open_window_button.AddTouchEventParams({"isSwallow": True})
    #     open_window_button.SetButtonTouchDownCallback(self.PressedModButton)
    #     if open_window_button==None:
    #         print("不是按钮")
    #     else:
    #         print ("是按钮")
    #
    # def PressedModButton(self,args):
    #     print "成功！！！:{}".format(args)