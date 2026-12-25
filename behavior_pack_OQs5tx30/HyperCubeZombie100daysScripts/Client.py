# -*- coding: utf-8 -*-
from .QuModLibs.Client import *
from . import config


UI_KEY = "pccontrols"
UI_SCREEN = "pccontrols.days_remain"
UI_CLASS_PATH = "{}.ui.hud.HudScreen".format(config.mod_name)
DAY_TIP_TEMPLATE = u"\u5f53\u524d\u6e38\u620f\u65e5\uff1a\u7b2c{}\u5929"

_dimension_comp = compFactory.CreateDimension(levelId)
_game_comp = compFactory.CreateGame(levelId)
_timer_id = None
_ui_started = False


@Listen("LoadClientAddonScriptsAfter")
def on_load_client_addon(args):
    print("Zombie100Days client addon loaded")


@Listen("UiInitFinished")
def on_ui_init_finished(args):
    start_day_tracker()


@DestroyFunc
def on_client_destroy():
    stop_day_tracker()
    print("Zombie100Days client destroyed")


def start_day_tracker():
    global _timer_id
    global _ui_started
    if _ui_started:
        return

    _ui_started = True
    register_day_ui()
    _timer_id = _game_comp.AddRepeatedTimer(1.0, update_day_ui)
    update_day_ui()
    print("Zombie100Days day tracker started")


def stop_day_tracker():
    global _timer_id
    if _timer_id is None:
        return
    _game_comp.CancelTimer(_timer_id)
    _timer_id = None


def register_day_ui():
    clientApi.RegisterUI(config.mod_name, UI_KEY, UI_CLASS_PATH, UI_SCREEN)
    clientApi.CreateUI(config.mod_name, UI_KEY, {
        "instance": None,
        "isHud": 1,
        "isSwallow": True
    })


def update_day_ui(timer_id=None):
    real_game_day = get_real_game_day()
    _game_comp.SetTipMessage(DAY_TIP_TEMPLATE.format(real_game_day))

    ui_node = clientApi.GetUI(config.mod_name, UI_KEY)
    if not ui_node:
        return

    ge = real_game_day % 10
    shi = (real_game_day // 10) % 10
    bai = (real_game_day // 100) % 10

    yws = ui_node.GetBaseUIControl("/days_yws").asImage()
    lws = ui_node.GetBaseUIControl("/days_lws").asImage()
    sws = ui_node.GetBaseUIControl("/days_sws").asImage()
    yws.SetVisible(real_game_day < 10)
    lws.SetVisible(10 <= real_game_day < 100)
    sws.SetVisible(real_game_day >= 100)

    if real_game_day < 10:
        set_day_sprite(ui_node, "/days_yws/days", ge)
    elif real_game_day < 100:
        set_day_sprite(ui_node, "/days_lws/geweishu", ge)
        set_day_sprite(ui_node, "/days_lws/shiweishu", shi)
    elif real_game_day < 1000:
        set_day_sprite(ui_node, "/days_sws/geweishu", ge)
        set_day_sprite(ui_node, "/days_sws/shiweishu", shi)
        set_day_sprite(ui_node, "/days_sws/baiweishu", bai)
    else:
        set_day_sprite(ui_node, "/days_sws/geweishu", 9)
        set_day_sprite(ui_node, "/days_sws/shiweishu", 9)
        set_day_sprite(ui_node, "/days_sws/baiweishu", 9)


def get_real_game_day():
    passed_time = _dimension_comp.GetLocalTime()
    return int(passed_time / 24000) + 1


def set_day_sprite(ui_node, control_path, number):
    ui_node.GetBaseUIControl(control_path).asImage().SetSprite(
        "textures/hud/{}.png".format(number)
    )
