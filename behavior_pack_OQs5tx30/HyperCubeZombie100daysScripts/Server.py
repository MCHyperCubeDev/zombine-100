# -*- coding: utf-8 -*-
from .QuModLibs.Server import *
from . import ZombieAI


@Listen("LoadServerAddonScriptsAfter")
def on_load_server_addon(args):
    ZombieAI.on_load_server_addon(args)


@DestroyFunc
def on_server_destroy():
    ZombieAI.on_server_destroy()


@Listen("AddEntityServerEvent")
def on_add_entity(args):
    ZombieAI.on_add_entity(args)


@Listen("EntityRemoveEvent")
def on_entity_remove(args):
    ZombieAI.on_entity_remove(args)


@Listen("DamageEvent")
def on_damage(args):
    ZombieAI.on_damage(args)
