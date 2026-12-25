# -*- coding: utf-8 -*-
from .QuModLibs.Server import *
import math
import random


MAX_DAY = 100
READY_TAG = "z100_ai_ready"
READY_ATTR = "zombie_ai_ready"
STAGE_ATTR = "zombie_stage_day"
ROLE_ATTR = "zombie_role"
INFECTED_ATTR = "zombie_infected"
BUILDING_LOCK_ATTR = "zombie_high_building_lock"
ATTACK_SPECIAL_ATTR = "zombie_attack_special"
EVENT_LOCK_PREFIX = "z100_evt_"
HIGH_PLACE_DAY = 38
HIGH_PLACE_MIN_Y = 3.0
HIGH_PLACE_MAX_DISTANCE = 28.0
DESTROY_WALL_DAY = 31
DESTROY_STONE_DAY = 56
PUT_BLOCK_EVENT = "z100_enable_put_block"
DESTROY_WALL_EVENT = "z100_enable_destroy_wall"
DEBUG_CHAT_OUTPUT = False
DEBUG_MCP_DUMP_OUTPUT = False
DEBUG_PREPARE_COMMAND_OUTPUT = False
DEBUG_GROUP_COMMAND_OUTPUT = False
DEBUG_PREPARE_MAX_PRINT_PER_DAY = 120

DESTROY_BLACKLIST = (
    "bedrock", "obsidian", "barrier", "command_block", "structure_block",
    "jigsaw", "end_portal", "end_gateway", "portal", "spawner"
)
SOFT_DESTROY_KEYS = (
    "dirt", "grass", "sand", "gravel", "glass", "planks", "log", "wood",
    "leaves", "wool", "clay", "mud", "moss", "snow", "ice", "hay_block"
)
STONE_DESTROY_KEYS = (
    "stone", "cobblestone", "brick", "sandstone", "granite", "diorite",
    "andesite", "deepslate", "netherrack", "basalt", "tuff"
)

STAGE_START_DAYS = (
    1, 6, 11, 16, 21, 26, 31, 36, 41, 46,
    51, 56, 61, 66, 71, 76, 81, 86, 91, 96, 100
)

_game_comp = compFactory.CreateGame(levelId)
_dimension_comp = compFactory.CreateDimension(levelId)
_command_comp = compFactory.CreateCommand(levelId)
try:
    _time_comp = compFactory.CreateTime(levelId)
except Exception:
    _time_comp = None
_timers = []
_initialized_zombies = set()
_started = False
_blood_moon_active = False
_no_spawn_spawnrule_off = False
_horde_keys = set()
_last_day_debug_key = None
_debug_prepare_keys = set()
_debug_prepare_counts = {}


CustomGoalCls = serverApi.GetCustomGoalCls()


def debug_ai(message):
    try:
        print("[ZombieAI] {}".format(message))
    except Exception:
        pass
    if DEBUG_MCP_DUMP_OUTPUT:
        try:
            serverApi.SetMcpModLogCanPostDump(True)
            serverApi.PostMcpModDump("[ZombieAI] {}".format(message))
        except Exception:
            pass
    if DEBUG_CHAT_OUTPUT:
        try:
            safe_message = str(message).replace("\\", "\\\\").replace('"', '\\"')
            run_command('tellraw @a {"rawtext":[{"text":"\\u00a7c\\u00a7l[ZombieAI] ' + safe_message + '\\u00a7r"}]}')
        except Exception:
            pass


def format_debug_pos(block_pos):
    if not block_pos:
        return "None"
    try:
        if isinstance(block_pos, basestring):
            return block_pos
    except NameError:
        if isinstance(block_pos, str):
            return block_pos
    try:
        return "({}, {}, {})".format(block_pos[0], block_pos[1], block_pos[2])
    except Exception:
        return str(block_pos)


def debug_block_action(action, entity_id, block_name, block_pos, success, reason=""):
    result_text = "成功" if success else "失败"
    message = "{}{} 僵尸id={} 破坏方块={} 坐标={}".format(
        action,
        result_text,
        entity_id,
        block_name or "unknown",
        format_debug_pos(block_pos)
    )
    if reason:
        message += " 原因={}".format(reason)
    debug_ai(message)


def debug_prepare_action(entity_id, action, detail=""):
    try:
        if not is_zombie(entity_id):
            return
    except Exception:
        return

    if not should_print_prepare_action(entity_id, action, detail):
        return

    message = "准备行动 僵尸id={} 行动={} 天数={}".format(
        entity_id,
        action,
        get_real_game_day()
    )
    if detail:
        message += " {}".format(detail)
    debug_ai(message)


def debug_prepare_group_action(action, detail=""):
    if not should_print_prepare_action("group", action, detail):
        return

    message = "准备行动 僵尸群体 行动={} 天数={}".format(action, get_real_game_day())
    if detail:
        message += " {}".format(detail)
    debug_ai(message)


def should_print_prepare_action(entity_id, action, detail=""):
    global _debug_prepare_counts
    if action == "执行实体命令" and not DEBUG_PREPARE_COMMAND_OUTPUT:
        return False
    if action == "执行群体命令" and not DEBUG_GROUP_COMMAND_OUTPUT:
        return False

    day_bucket = get_real_game_day()
    count = _debug_prepare_counts.get(day_bucket, 0)
    if count >= DEBUG_PREPARE_MAX_PRINT_PER_DAY:
        return False

    detail_key = detail
    if len(detail_key) > 80:
        detail_key = detail_key[:80]
    key = (entity_id, action, detail_key, day_bucket)
    if key in _debug_prepare_keys:
        return False
    _debug_prepare_keys.add(key)
    _debug_prepare_counts[day_bucket] = count + 1

    if len(_debug_prepare_keys) > 1200:
        _debug_prepare_keys.clear()
    if len(_debug_prepare_counts) > 8:
        _debug_prepare_counts = {day_bucket: _debug_prepare_counts.get(day_bucket, 0)}
    return True


def get_entity_dimension_id(entity_id):
    try:
        return compFactory.CreateDimension(entity_id).GetEntityDimensionId()
    except Exception:
        return 0


def get_entity_block(entity_id, block_pos):
    try:
        return compFactory.CreateBlockInfo(entity_id).GetBlockNew(
            block_pos,
            get_entity_dimension_id(entity_id)
        )
    except Exception:
        return None


class ZombieHighBuildGoal(CustomGoalCls):
    def __init__(self, entityId, argsJson):
        CustomGoalCls.__init__(self, entityId, argsJson)
        self._target_id = None
        self._tick = 0

    def CanUse(self):
        entity_id = self.GetEntityId()
        if get_real_game_day() < HIGH_PLACE_DAY:
            return False
        if not is_zombie(entity_id) or not is_entity_alive(entity_id):
            return False

        try:
            zombie = Entity(entity_id)
        except Exception:
            return False

        target_id = find_high_player_for_zombie(zombie)
        if not target_id:
            return False

        self._target_id = target_id
        return True

    def CanContinueToUse(self):
        entity_id = self.GetEntityId()
        if get_real_game_day() < HIGH_PLACE_DAY:
            return False
        if not is_zombie(entity_id) or not is_entity_alive(entity_id):
            return False

        try:
            zombie = Entity(entity_id)
            target_id = self._target_id or find_high_player_for_zombie(zombie)
            if not target_id:
                return False
            if is_player_invisible(target_id):
                self._target_id = None
                return False
            target = Entity(target_id)
            if target.DimensionId != zombie.DimensionId:
                return False
            zombie_pos = zombie.FootPos or zombie.Pos
            player_pos = target.FootPos or target.Pos
        except Exception:
            return False

        if not zombie_pos or not player_pos:
            return False

        return (
            player_pos[1] - zombie_pos[1] >= 1.8 and
            get_pos_distance(zombie_pos, player_pos) <= HIGH_PLACE_MAX_DISTANCE + 4.0
        )

    def CanBeInterrupted(self):
        return False

    def Start(self):
        self._tick = 0
        entity_id = self.GetEntityId()
        apply_stage_to_zombie(entity_id, get_real_game_day())
        self._place_once()

    def Stop(self):
        entity_id = self.GetEntityId()
        clear_high_building(entity_id)
        try:
            entity = Entity(entity_id)
            entity.SetRuntimeAttr(BUILDING_LOCK_ATTR, 0)
            entity.setBlockControlAi(True, False)
        except Exception:
            pass

    def Tick(self):
        self._tick += 1
        if self._tick % 10 != 0:
            return
        self._place_once()

    def _place_once(self):
        entity_id = self.GetEntityId()
        if not entity_id or not is_entity_alive(entity_id):
            return

        try:
            zombie = Entity(entity_id)
        except Exception:
            return

        if zombie.GetRuntimeAttr(BUILDING_LOCK_ATTR, 0):
            return

        target_id = self._target_id or find_high_player_for_zombie(zombie)
        if not target_id:
            return
        if is_player_invisible(target_id):
            self._target_id = None
            return
        self._target_id = target_id

        try:
            target = Entity(target_id)
            zombie_pos = zombie.FootPos or zombie.Pos
            player_pos = target.FootPos or target.Pos
        except Exception:
            return

        if not zombie_pos or not player_pos:
            return

        place_level = max(1, get_place_level(get_real_game_day()))
        add_entity_tag(entity_id, "place")
        add_entity_tag(entity_id, "high_builder")
        add_entity_tag(entity_id, "high_building")
        run_entity_command(entity_id, "scoreboard players set @s place {}".format(place_level))
        start_high_build_action(entity_id, target_id, zombie_pos, player_pos)


class ZombiePutBlockGoal(CustomGoalCls):
    def __init__(self, entityId, argsJson):
        CustomGoalCls.__init__(self, entityId, argsJson)
        self.mEntityId = entityId
        self.mTimeCounter = 0

    def CanUse(self):
        day = get_real_game_day()
        if day < HIGH_PLACE_DAY:
            return False
        if not is_zombie(self.mEntityId) or not is_entity_alive(self.mEntityId):
            return False
        if not self._has_alive_target():
            return False
        if self._check_height_difference_with_target():
            return True
        return day >= 66 and self._check_path_ahead_for_footing()

    def CanContinueToUse(self):
        return self.CanUse()

    def CanBeInterrupted(self):
        return True

    def Start(self):
        self.mTimeCounter = 0
        add_entity_tag(self.mEntityId, "high_building")
        add_entity_tag(self.mEntityId, "place")
        debug_ai(
            "僵尸开始搭方块 僵尸id={} 目标id={} 天数={} 来源=ZombiePutBlockGoal".format(
                self.mEntityId,
                self._get_attack_target(),
                get_real_game_day()
            )
        )

    def Stop(self):
        clear_high_building(self.mEntityId)

    def Tick(self):
        self.mTimeCounter += 1
        if self.mTimeCounter % 10 == 0:
            self._put_block_to_target()

    def _has_alive_target(self):
        target_id = self._get_attack_target()
        if is_player_invisible(target_id):
            return False
        return target_id is not None and is_entity_alive(target_id)

    def _get_attack_target(self):
        try:
            target_id = compFactory.CreateAction(self.mEntityId).GetAttackTarget()
        except Exception:
            return None
        if not target_id or target_id == "-1":
            return None
        return target_id

    def _check_height_difference_with_target(self):
        target_id = self._get_attack_target()
        if not target_id:
            return False
        if is_player_invisible(target_id):
            return False

        try:
            target_pos = compFactory.CreatePos(target_id).GetFootPos()
            self_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
        except Exception:
            return False

        if not target_pos or not self_pos:
            return False
        if not self._is_same_dimension(target_id):
            return False

        height_difference = target_pos[1] - self_pos[1]
        distance = get_pos_distance(self_pos, target_pos)
        return height_difference >= HIGH_PLACE_MIN_Y and distance <= HIGH_PLACE_MAX_DISTANCE

    def _check_path_ahead_for_footing(self):
        block_pos = self._get_path_ahead_for_footing_block_pos()
        if not block_pos:
            return False

        block_dict = self._get_block(block_pos)
        return is_replaceable_block(block_dict)

    def _get_path_ahead_for_footing_block_pos(self):
        target_id = self._get_attack_target()
        if not target_id:
            return None
        if is_player_invisible(target_id):
            return None

        try:
            target_pos = compFactory.CreatePos(target_id).GetFootPos()
            entity_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
        except Exception:
            return None

        if not target_pos or not entity_pos:
            return None

        dx = target_pos[0] - entity_pos[0]
        dz = target_pos[2] - entity_pos[2]
        horizontal = math.sqrt(dx * dx + dz * dz)
        if horizontal < 0.01:
            return None

        nx = dx / horizontal
        nz = dz / horizontal
        return (
            int(math.floor(entity_pos[0] + nx)),
            int(math.floor(entity_pos[1] - 0.5)),
            int(math.floor(entity_pos[2] + nz))
        )

    def _put_block_to_target(self):
        if self._check_height_difference_with_target():
            self._jump_and_put_block_on_foot()
        else:
            self._put_block_to_ahead_foot()

    def _jump_and_put_block_on_foot(self):
        try:
            entity_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
        except Exception:
            entity_pos = None

        if not entity_pos:
            return

        block_pos = (
            int(math.floor(entity_pos[0])),
            int(math.floor(entity_pos[1])),
            int(math.floor(entity_pos[2]))
        )
        debug_prepare_action(
            self.mEntityId,
            "跳起搭脚下方块",
            "目标坐标={}".format(format_debug_pos(block_pos))
        )

        try:
            compFactory.CreateAction(self.mEntityId).SetMobKnockback(0, 0, 0.65, 0.65, 1)
        except Exception:
            run_entity_command(self.mEntityId, "effect @s jump_boost 1 4 true")

        _game_comp.AddTimer(0.25, self._put_block, block_pos)

    def _put_block_to_ahead_foot(self):
        block_pos = self._get_path_ahead_for_footing_block_pos()
        if block_pos:
            self._put_block(block_pos)

    def _put_block(self, block_pos):
        if not block_pos:
            debug_block_action("搭方块", self.mEntityId, "unknown", block_pos, False, "没有可放置坐标")
            return

        block_dict = self._get_block(block_pos)
        block_name = get_block_identifier(block_dict)
        if not is_replaceable_block(block_dict):
            debug_block_action("搭方块", self.mEntityId, block_name, block_pos, False, "目标方块不可替换")
            return

        debug_prepare_action(
            self.mEntityId,
            "搭方块",
            "目标方块={} 坐标={}".format(block_name, format_debug_pos(block_pos))
        )
        try:
            result = compFactory.CreateBlockInfo(self.mEntityId).SetBlockNew(
                block_pos,
                {"name": "minecraft:cobblestone"},
                0,
                self._get_dimension_id()
            )
            if result:
                debug_block_action("搭方块", self.mEntityId, block_name, block_pos, True)
            else:
                debug_block_action("搭方块", self.mEntityId, block_name, block_pos, False, "SetBlockNew返回False")
        except Exception as error:
            if set_block_keep(self.mEntityId, block_pos, "cobblestone"):
                debug_block_action("搭方块", self.mEntityId, block_name, block_pos, True, "SetBlockNew异常后使用setblock")
            else:
                debug_block_action(
                    "搭方块",
                    self.mEntityId,
                    block_name,
                    block_pos,
                    False,
                    "SetBlockNew异常且setblock失败: {}".format(error)
                )

    def _get_block(self, block_pos):
        try:
            return compFactory.CreateBlockInfo(self.mEntityId).GetBlockNew(
                block_pos,
                self._get_dimension_id()
            )
        except Exception:
            return None

    def _get_dimension_id(self):
        try:
            return compFactory.CreateDimension(self.mEntityId).GetEntityDimensionId()
        except Exception:
            return 0

    def _is_same_dimension(self, target_id):
        try:
            return (
                compFactory.CreateDimension(self.mEntityId).GetEntityDimensionId() ==
                compFactory.CreateDimension(target_id).GetEntityDimensionId()
            )
        except Exception:
            return False


class ZombieDestroyWallGoal(CustomGoalCls):
    def __init__(self, entityId, argsJson):
        CustomGoalCls.__init__(self, entityId, argsJson)
        self.mEntityId = entityId
        self.mTimeCounter = 0
        self.mTargetBlockDestroyTime = 1.0

    def CanUse(self):
        if get_real_game_day() < DESTROY_WALL_DAY:
            return False
        if not is_zombie(self.mEntityId) or not is_entity_alive(self.mEntityId):
            return False
        if not self._has_alive_target():
            return False
        return self._has_reachable_destroy_block()

    def CanContinueToUse(self):
        return self.CanUse()

    def CanBeInterrupted(self):
        return True

    def Start(self):
        self.mTimeCounter = 0
        self._face_to_target()
        self._reset_destroy_time()
        debug_prepare_action(self.mEntityId, "开始破墙AI")
        add_entity_tag(self.mEntityId, "z100_destroying_wall")

    def Stop(self):
        run_entity_command(self.mEntityId, "tag @s remove z100_destroying_wall")

    def Tick(self):
        self.mTimeCounter += 1
        if self.mTimeCounter >= int(self.mTargetBlockDestroyTime * 20):
            self._destroy_front_block()
            self._reset_destroy_time()

    def _has_alive_target(self):
        target_id = self._get_attack_target()
        if is_player_invisible(target_id):
            return False
        return target_id is not None and is_entity_alive(target_id)

    def _get_attack_target(self):
        try:
            target_id = compFactory.CreateAction(self.mEntityId).GetAttackTarget()
        except Exception:
            return None
        if not target_id or target_id == "-1":
            return None
        return target_id

    def _has_reachable_destroy_block(self):
        block_dict = self._get_first_block_from_ray()
        if not block_dict:
            return False

        block_pos = block_dict.get("pos")
        try:
            self_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
        except Exception:
            self_pos = None

        if not block_pos or not self_pos:
            return False

        distance_to_block = get_pos_distance(block_pos, self_pos)
        if distance_to_block > 2.6:
            return False

        return self._get_target_block_destroy_time(block_dict) > 0

    def _get_target_block_destroy_time(self, block_dict):
        block_name = get_block_identifier(block_dict)
        if not can_zombie_destroy_block(block_name, get_real_game_day()):
            return 0

        fallback_time = 1.4
        if is_stone_like_block(block_name):
            fallback_time = 4.0 if get_real_game_day() < 96 else 2.5

        try:
            carried_item = compFactory.CreateItem(self.mEntityId).GetEntityItem(
                serverApi.GetMinecraftEnum().ItemPosType.CARRIED,
                0
            )
            item_name = None if not carried_item else carried_item.get("itemName")
            destroy_time = compFactory.CreateBlockInfo(self.mEntityId).GetDestroyTotalTime(
                block_name,
                item_name
            )
            if destroy_time and destroy_time > 0:
                return max(0.4, min(float(destroy_time), fallback_time))
        except Exception:
            pass

        return fallback_time

    def _face_to_target(self):
        target_id = self._get_attack_target()
        if not target_id:
            return
        if is_player_invisible(target_id):
            return

        try:
            target_pos = compFactory.CreatePos(target_id).GetFootPos()
            entity_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
        except Exception:
            return

        if not target_pos or not entity_pos:
            return

        diff_pos = (
            target_pos[0] - entity_pos[0],
            target_pos[1] - entity_pos[1],
            target_pos[2] - entity_pos[2]
        )
        try:
            compFactory.CreateRot(self.mEntityId).SetRot(serverApi.GetRotFromDir(diff_pos))
        except Exception:
            pass

    def _destroy_front_block(self):
        block_dict = self._get_first_block_from_ray()
        if not block_dict:
            debug_block_action("破坏方块", self.mEntityId, "unknown", None, False, "射线没有命中方块")
            return

        block_name = get_block_identifier(block_dict)
        if self._get_target_block_destroy_time(block_dict) <= 0:
            debug_block_action("破坏方块", self.mEntityId, block_name, block_dict.get("pos"), False, "当前天数不能破坏该方块")
            return

        block_pos = block_dict.get("pos")
        if not block_pos:
            debug_block_action("破坏方块", self.mEntityId, block_name, block_pos, False, "没有方块坐标")
            return

        debug_prepare_action(
            self.mEntityId,
            "破坏方块",
            "目标方块={} 坐标={}".format(block_name, format_debug_pos(block_pos))
        )
        try:
            result = compFactory.CreateBlockInfo(self.mEntityId).SetBlockNew(
                block_pos,
                {"name": "minecraft:air"},
                0,
                self._get_dimension_id()
            )
            if result:
                debug_block_action("破坏方块", self.mEntityId, block_name, block_pos, True)
            else:
                debug_block_action("破坏方块", self.mEntityId, block_name, block_pos, False, "SetBlockNew返回False")
        except Exception as error:
            result = run_entity_command(
                self.mEntityId,
                "setblock {} {} {} air destroy".format(
                    block_pos[0],
                    block_pos[1],
                    block_pos[2]
                )
            )
            if result:
                debug_block_action("破坏方块", self.mEntityId, block_name, block_pos, True, "SetBlockNew异常后使用setblock")
            else:
                debug_block_action(
                    "破坏方块",
                    self.mEntityId,
                    block_name,
                    block_pos,
                    False,
                    "SetBlockNew异常且setblock失败: {}".format(error)
                )

    def _reset_destroy_time(self):
        block_dict = self._get_first_block_from_ray()
        if not block_dict:
            self.mTargetBlockDestroyTime = 1.0
            self.mTimeCounter = 0
            return

        destroy_time = self._get_target_block_destroy_time(block_dict)
        self.mTargetBlockDestroyTime = destroy_time if destroy_time > 0 else 1.0
        self.mTimeCounter = 0

    def _get_first_block_from_ray(self):
        target_id = self._get_attack_target()
        if not target_id:
            return None
        if is_player_invisible(target_id):
            return None

        try:
            target_pos = compFactory.CreatePos(target_id).GetFootPos()
            entity_pos = compFactory.CreatePos(self.mEntityId).GetFootPos()
            _, collision_height = compFactory.CreateCollisionBox(self.mEntityId).GetSize()
            _, target_collision_height = compFactory.CreateCollisionBox(target_id).GetSize()
        except Exception:
            return None

        if not target_pos or not entity_pos:
            return None

        entity_eye_pos = (
            entity_pos[0],
            entity_pos[1] + collision_height - 0.2,
            entity_pos[2]
        )
        target_eye_pos = (
            target_pos[0],
            target_pos[1] + target_collision_height - 0.2,
            target_pos[2]
        )
        direction = (
            target_eye_pos[0] - entity_eye_pos[0],
            target_eye_pos[1] - entity_eye_pos[1],
            target_eye_pos[2] - entity_eye_pos[2]
        )
        distance = int(max(1.0, get_vector_length(direction) - 1.0))

        try:
            block_list = serverApi.getEntitiesOrBlockFromRay(
                self._get_dimension_id(),
                entity_eye_pos,
                direction,
                distance,
                False,
                serverApi.GetMinecraftEnum().RayFilterType.OnlyBlocks
            )
        except Exception:
            return None

        if not block_list:
            return None
        return block_list[0]

    def _get_dimension_id(self):
        try:
            return compFactory.CreateDimension(self.mEntityId).GetEntityDimensionId()
        except Exception:
            return 0


def on_load_server_addon(args):
    print("Zombie100Days server addon loaded")
    start_zombie_ai()


def on_server_destroy():
    stop_zombie_ai()
    print("Zombie100Days server destroyed")


def on_add_entity(args):
    if args.get("engineTypeStr") != "minecraft:zombie":
        return

    entity_id = args.get("id")
    if entity_id:
        _game_comp.AddTimer(0.0, initialize_zombie, entity_id)


def on_entity_remove(args):
    entity_id = args.get("id")
    if entity_id in _initialized_zombies:
        _initialized_zombies.discard(entity_id)


def on_damage(args):
    day = get_real_game_day()
    src_id = args.get("srcId")
    victim_id = args.get("entityId")

    if day >= 21 and is_player(victim_id) and is_zombie(src_id):
        maybe_infect_player(victim_id, day, src_id)

    if day >= 41 and is_zombie(victim_id):
        chance = 95 if day >= 96 else 45
        if roll_percent(chance):
            call_nearby_zombies(victim_id, day)


def start_zombie_ai():
    global _started
    if _started:
        return

    _started = True
    setup_objectives()
    _timers.append(_game_comp.AddRepeatedTimer(1.0, update_early_spawn_rule))
    _timers.append(_game_comp.AddRepeatedTimer(5.0, update_zombie_scores))
    _timers.append(_game_comp.AddRepeatedTimer(10.0, update_blood_moon_state))
    _timers.append(_game_comp.AddRepeatedTimer(15.0, refresh_loaded_zombie_stages))
    _timers.append(_game_comp.AddRepeatedTimer(30.0, update_stage_spawn_pressure))
    _timers.append(_game_comp.AddRepeatedTimer(90.0, update_early_night_spawn))
    _timers.append(_game_comp.AddRepeatedTimer(6.0, update_high_target_builders))
    _timers.append(_game_comp.AddRepeatedTimer(3.0, update_base_raider_targets))
    _game_comp.AddTimer(1.0, initialize_loaded_zombies)
    update_early_spawn_rule()
    update_zombie_scores()
    update_blood_moon_state()
    print("Zombie100Days staged zombie ai started")


def stop_zombie_ai():
    global _started
    global _blood_moon_active
    global _no_spawn_spawnrule_off

    for timer in list(_timers):
        if timer:
            try:
                _game_comp.CancelTimer(timer)
            except Exception:
                pass
    del _timers[:]
    _initialized_zombies.clear()
    _horde_keys.clear()
    _debug_prepare_keys.clear()
    _debug_prepare_counts.clear()
    if _no_spawn_spawnrule_off:
        run_command("gamerule doMobSpawning true")
        _no_spawn_spawnrule_off = False
    _started = False
    _blood_moon_active = False


def setup_objectives():
    run_command("scoreboard objectives add day dummy")
    run_command("scoreboard objectives add alive dummy")
    run_command("scoreboard objectives add level dummy")
    run_command("scoreboard objectives add speed dummy")
    run_command("scoreboard objectives add place dummy")
    run_command("scoreboard objectives add stage dummy")


def initialize_loaded_zombies():
    try:
        actors = serverApi.GetEngineActor()
    except Exception as error:
        print("[ZombieAI] GetEngineActor failed: {}".format(error))
        return

    for entity_id, data in actors.items():
        if data.get("identifier") == "minecraft:zombie":
            _game_comp.AddTimer(0.0, initialize_zombie, entity_id)


def refresh_loaded_zombie_stages(timer_id=None):
    day = get_real_game_day()
    try:
        actors = serverApi.GetEngineActor()
    except Exception as error:
        print("[ZombieAI] refresh actors failed: {}".format(error))
        return

    for entity_id, data in actors.items():
        if data.get("identifier") == "minecraft:zombie":
            apply_stage_to_zombie(entity_id, day)


def initialize_zombie(entity_id):
    day = get_real_game_day()
    apply_stage_to_zombie(entity_id, day, True)


def apply_stage_to_zombie(entity_id, day, force=False):
    if not entity_id or not is_entity_alive(entity_id):
        return

    entity = Entity(entity_id)
    first_apply = not entity.GetRuntimeAttr(READY_ATTR, 0)
    stage_key = get_stage_start_day(day)
    old_stage = entity.GetRuntimeAttr(STAGE_ATTR, 0)

    if not force and not first_apply and old_stage == stage_key:
        return

    debug_prepare_action(
        entity_id,
        "应用阶段能力",
        "阶段={} force={}".format(stage_key, force)
    )
    stabilize_zombie_shape(entity_id)
    _initialized_zombies.add(entity_id)
    entity.SetRuntimeAttr(READY_ATTR, 1)
    entity.SetRuntimeAttr(STAGE_ATTR, stage_key)

    apply_health_level(entity_id, get_health_level(day))
    apply_speed_level(entity_id, day)
    apply_mandatory_stage_abilities(entity_id, day)
    apply_special_stage_roles(entity_id, day, first_apply or old_stage != stage_key)
    apply_existing_role(entity_id)

    if is_blood_moon_night() or day >= 96:
        trigger_zombie_event_once(entity_id, "aware")

    add_entity_tag(entity_id, READY_TAG)


def apply_mandatory_stage_abilities(entity_id, day):
    if day >= 6 and (is_night_time() or day >= 11):
        trigger_zombie_event_once(entity_id, "aware")

    if day >= 11:
        add_entity_tag(entity_id, "runner")

    if day >= 16:
        add_entity_tag(entity_id, "door_breaker")
        trigger_zombie_event_once(entity_id, "door_breaker")
        trigger_zombie_event_once(entity_id, "breaker_nav")

    if day >= 96:
        set_infected_zombie(entity_id)

    if day >= 31:
        add_entity_tag(entity_id, "miner")
        trigger_zombie_event_once(entity_id, DESTROY_WALL_EVENT, "z100_destroy_wall_added")

    if day >= HIGH_PLACE_DAY:
        add_entity_tag(entity_id, "high_builder")
        trigger_zombie_event_once(entity_id, PUT_BLOCK_EVENT, "z100_put_block_added")

    if day >= 66:
        add_entity_tag(entity_id, "place")

    if day >= 76:
        chance = 100 if day >= 96 else 35
        if roll_percent(chance):
            trigger_zombie_event(entity_id, "sunproof")
            run_entity_command(entity_id, "effect @s fire_resistance 999999 0 true")

    if day >= 86:
        add_entity_tag(entity_id, "base_raider")

    if day >= 100:
        trigger_zombie_event_once(entity_id, "aware")
        add_entity_tag(entity_id, "final_horde")


def apply_special_stage_roles(entity_id, day, may_roll):
    if not may_roll:
        return

    role = Entity(entity_id).GetRuntimeAttr(ROLE_ATTR, "")
    if role:
        return

    if day >= 100:
        if roll_percent(10):
            set_zombie_role(entity_id, random.choice(("tank", "giant", "summoner")))
            return
        if roll_percent(35):
            apply_attack_special(entity_id, day)
        if roll_percent(30):
            apply_elite_skill(entity_id)
        return

    if day >= 91 and roll_percent(14):
        set_zombie_role(entity_id, random.choice(("giant", "summoner", "tank")))
        return

    if day >= 26 and roll_percent(get_tank_chance(day)):
        set_zombie_role(entity_id, "tank")
        return

    if day >= 21 and roll_percent(get_infected_chance(day)):
        set_infected_zombie(entity_id)

    if day >= 36 and roll_percent(get_climber_chance(day)):
        add_entity_tag(entity_id, "climber")
        trigger_zombie_event_once(entity_id, "climber")

    if day >= 41 and roll_percent(get_warner_chance(day)):
        add_entity_tag(entity_id, "warner")
        trigger_zombie_event_once(entity_id, "revealer")

    if day >= 46:
        apply_attack_special(entity_id, day)

    if day >= 71 and roll_percent(get_elite_chance(day)):
        apply_elite_skill(entity_id)


def apply_attack_special(entity_id, day):
    entity = Entity(entity_id)
    if entity.GetRuntimeAttr(ATTACK_SPECIAL_ATTR, ""):
        return

    if day >= 61 and roll_percent(get_spitter_chance(day)):
        debug_prepare_action(entity_id, "变成远程僵尸", "技能=spitter")
        entity.SetRuntimeAttr(ATTACK_SPECIAL_ATTR, "spitter")
        add_entity_tag(entity_id, "spitter")
        trigger_zombie_event_once(entity_id, "spit")
        return

    if day >= 46 and roll_percent(get_bomber_chance(day)):
        debug_prepare_action(entity_id, "变成爆裂僵尸", "技能=bomber")
        entity.SetRuntimeAttr(ATTACK_SPECIAL_ATTR, "bomber")
        add_entity_tag(entity_id, "bomber")
        trigger_zombie_event_once(entity_id, "kaboom")


def apply_elite_skill(entity_id):
    add_entity_tag(entity_id, "elite")
    skill = random.choice(("speed", "fire", "regen", "armor", "jump"))
    debug_prepare_action(entity_id, "获得精英技能", "技能={}".format(skill))
    if skill == "speed":
        run_entity_command(entity_id, "effect @s speed 999999 4 true")
        add_entity_tag(entity_id, "elite_speed")
    elif skill == "fire":
        run_entity_command(entity_id, "effect @s fire_resistance 999999 1 true")
        trigger_zombie_event(entity_id, "sunproof")
        add_entity_tag(entity_id, "elite_fire")
    elif skill == "regen":
        run_entity_command(entity_id, "effect @s regeneration 999999 1 true")
        add_entity_tag(entity_id, "elite_regen")
    elif skill == "armor":
        run_entity_command(entity_id, "effect @s resistance 999999 1 true")
        add_entity_tag(entity_id, "elite_armor")
    else:
        add_entity_tag(entity_id, "jumper")
        trigger_zombie_event_once(entity_id, "mlg")
        add_entity_tag(entity_id, "elite_jump")


def set_zombie_role(entity_id, role):
    debug_prepare_action(entity_id, "设置特殊角色", "角色={}".format(role))
    Entity(entity_id).SetRuntimeAttr(ROLE_ATTR, role)
    apply_existing_role(entity_id)


def set_infected_zombie(entity_id):
    debug_prepare_action(entity_id, "变成感染僵尸")
    Entity(entity_id).SetRuntimeAttr(INFECTED_ATTR, 1)
    add_entity_tag(entity_id, "infected")


def apply_existing_role(entity_id):
    role = Entity(entity_id).GetRuntimeAttr(ROLE_ATTR, "")
    if role == "tank":
        add_entity_tag(entity_id, "tank")
        trigger_zombie_event_once(entity_id, "tank")
        run_entity_command(entity_id, "effect @s slowness 999999 1 true")
    elif role == "giant":
        add_entity_tag(entity_id, "giant")
        trigger_zombie_event_once(entity_id, "as_giant")
    elif role == "summoner":
        add_entity_tag(entity_id, "summoner")
        trigger_zombie_event_once(entity_id, "summoner")


def stabilize_zombie_shape(entity_id):
    trigger_zombie_event(entity_id, "z100_stabilize")
    run_entity_command(entity_id, "tag @s remove crawler")


def apply_health_level(entity_id, level):
    if level <= 0:
        return

    event_by_level = {
        1: "two",
        2: "three",
        3: "four",
        4: "five"
    }
    trigger_zombie_event(entity_id, event_by_level.get(level, "five"))


def apply_speed_level(entity_id, day):
    amplifier = get_speed_amplifier(day)
    if amplifier < 0:
        return

    run_entity_command(
        entity_id,
        "effect @s speed 999999 {} true".format(amplifier)
    )
    run_entity_command(
        entity_id,
        "scoreboard players set @s speed {}".format(amplifier + 1)
    )


def update_zombie_scores(timer_id=None):
    day = get_real_game_day()
    level = get_miner_level(day)
    place_level = get_place_level(day)
    stage_key = get_stage_start_day(day)

    run_command("scoreboard players set @a day {}".format(day))
    run_command("scoreboard players set @a stage {}".format(stage_key))
    run_command("scoreboard players set @e[type=zombie] alive 1")

    if day >= 31:
        run_command("tag @e[type=zombie] add miner")
        run_zombie_event_once("@e[type=zombie,tag=!z100_destroy_wall_added]", DESTROY_WALL_EVENT, "z100_destroy_wall_added")
    else:
        run_command("tag @e[type=zombie] remove miner")

    if day >= HIGH_PLACE_DAY:
        run_command("tag @e[type=zombie] add high_builder")
        run_zombie_event_once("@e[type=zombie,tag=!z100_put_block_added]", PUT_BLOCK_EVENT, "z100_put_block_added")
    else:
        run_command("tag @e[type=zombie] remove high_builder")

    if day >= 66:
        run_command("tag @e[type=zombie] add place")
    else:
        run_command("tag @e[type=zombie,tag=!high_building] remove place")

    if day >= 86:
        run_command("tag @e[type=zombie] add base_raider")
    else:
        run_command("tag @e[type=zombie] remove base_raider")

    if day >= 16:
        run_zombie_event_once("@e[type=zombie]", "door_breaker")
    if day >= 76:
        run_command("event entity @e[type=zombie,tag=final_horde] sunproof")
    if day >= 96:
        run_zombie_event_once("@e[type=zombie]", "aware")
        run_command("event entity @e[type=zombie] sunproof")

    run_command("scoreboard players set @e[type=zombie,tag=miner] level {}".format(level))
    run_command("scoreboard players set @e[type=zombie,tag=!miner] level 0")
    run_command("scoreboard players set @e[type=zombie,tag=place] place {}".format(place_level))
    run_command("scoreboard players set @e[type=zombie,tag=!place,tag=!high_building] place 0")
    if day >= 16:
        run_zombie_event_once("@e[type=zombie,tag=!climber]", "breaker_nav")


def update_blood_moon_state(timer_id=None):
    global _blood_moon_active

    active = is_blood_moon_night()
    if active and not _blood_moon_active:
        _blood_moon_active = True
        run_command('tellraw @a {"rawtext":[{"text":"\u00a7c\u00a7l\u8840\u6708\u5347\u8d77\uff0c\u50f5\u5c38\u5f00\u59cb\u72c2\u66b4\u3002\u00a7r"}]}')
        run_command("tag @a add bloodmoon")
        run_command("tag @a add moon")
        run_zombie_event_once("@e[type=zombie]", "aware")
        spawn_horde_for_all_players(get_real_game_day(), 4, 28, None)
        return

    if _blood_moon_active and not active:
        _blood_moon_active = False
        run_command('tellraw @a {"rawtext":[{"text":"\u00a7c\u00a7l\u8840\u6708\u6d88\u9000\uff0c\u4f46\u5371\u9669\u8fd8\u672a\u7ed3\u675f\u3002\u00a7r"}]}')
        run_command("tag @a remove bloodmoon")
        run_command("tag @a remove moon")


def update_early_night_spawn(timer_id=None):
    day = get_real_game_day()
    if day > 3:
        return
    if not is_night_time():
        return
    spawn_horde_for_all_players(day, 1, get_spawn_radius(day), None)


def update_early_spawn_rule(timer_id=None):
    """第 1~3 天关闭自然刷怪，第 4 天恢复。指令没有执行成功时，下一秒会再试。"""
    global _no_spawn_spawnrule_off
    day = get_real_game_day()
    if day <= 3:
        if not _no_spawn_spawnrule_off and run_command("gamerule doMobSpawning false"):
            _no_spawn_spawnrule_off = True
    elif _no_spawn_spawnrule_off and run_command("gamerule doMobSpawning true"):
        _no_spawn_spawnrule_off = False


def update_stage_spawn_pressure(timer_id=None):
    day = get_real_game_day()
    time_of_day = get_time_of_day()

    maybe_trigger_fixed_horde(day, time_of_day)

    count = get_pressure_spawn_count(day, time_of_day)
    if count <= 0:
        return

    spawn_horde_for_all_players(day, count, get_spawn_radius(day), None)


def update_high_target_builders(timer_id=None):
    day = get_real_game_day()
    if day < HIGH_PLACE_DAY:
        run_command("scoreboard players set @e[type=zombie,tag=high_building] place 0")
        run_command("tag @e[type=zombie,tag=high_building] remove high_building")
        return

    try:
        actors = serverApi.GetEngineActor()
    except Exception as error:
        print("[ZombieAI] high target scan failed: {}".format(error))
        return

    for entity_id, data in actors.items():
        if data.get("identifier") != "minecraft:zombie":
            continue
        update_single_high_target_builder(entity_id, day)


def update_single_high_target_builder(entity_id, day):
    if not entity_id or not is_entity_alive(entity_id):
        return

    try:
        zombie = Entity(entity_id)
    except Exception:
        return

    if zombie.GetRuntimeAttr(BUILDING_LOCK_ATTR, 0):
        return

    target_id = find_high_player_for_zombie(zombie)
    if not target_id:
        clear_high_building(entity_id)
        return

    zombie_pos = zombie.FootPos or zombie.Pos
    target = Entity(target_id)
    player_pos = target.FootPos or target.Pos
    if not zombie_pos or not player_pos:
        clear_high_building(entity_id)
        return

    height_diff = player_pos[1] - zombie_pos[1]
    distance = get_pos_distance(zombie_pos, player_pos)
    if height_diff >= HIGH_PLACE_MIN_Y and distance <= HIGH_PLACE_MAX_DISTANCE:
        place_level = max(1, get_place_level(day))
        add_entity_tag(entity_id, "place")
        add_entity_tag(entity_id, "high_building")
        run_entity_command(entity_id, "scoreboard players set @s place {}".format(place_level))
        start_high_build_action(entity_id, target_id, zombie_pos, player_pos)
        return

    clear_high_building(entity_id)


def start_high_build_action(entity_id, target_id, zombie_pos, player_pos):
    debug_ai(
        "僵尸开始搭方块 僵尸id={} 目标id={} 天数={} 僵尸坐标={} 玩家坐标={} 来源=high_build_timer".format(
            entity_id,
            target_id,
            get_real_game_day(),
            format_debug_pos(zombie_pos),
            format_debug_pos(player_pos)
        )
    )
    Entity(entity_id).SetRuntimeAttr(BUILDING_LOCK_ATTR, 1)
    try:
        Entity(entity_id).setBlockControlAi(False, True)
    except Exception:
        pass

    build_towards_high_target(entity_id, target_id, zombie_pos, player_pos)
    _game_comp.AddTimer(0.45, build_from_current_position, entity_id, target_id)
    _game_comp.AddTimer(0.9, finish_high_build_action, entity_id)


def finish_high_build_action(entity_id):
    if not entity_id or not is_entity_alive(entity_id):
        return

    try:
        entity = Entity(entity_id)
        entity.SetRuntimeAttr(BUILDING_LOCK_ATTR, 0)
        entity.setBlockControlAi(True, False)
    except Exception:
        pass
    run_entity_command(entity_id, "effect @s clear levitation")


def find_high_player_for_zombie(zombie):
    zombie_pos = zombie.Pos
    if not zombie_pos:
        return None

    best_player_id = None
    best_distance = HIGH_PLACE_MAX_DISTANCE + 1.0
    for player_id in get_player_list():
        if is_player_invisible(player_id):
            continue

        try:
            player = Entity(player_id)
            if player.DimensionId != zombie.DimensionId:
                continue
            player_pos = player.Pos
        except Exception:
            continue

        if not player_pos:
            continue

        zombie_foot_pos = zombie.FootPos or zombie_pos
        player_foot_pos = player.FootPos or player_pos
        height_diff = player_foot_pos[1] - zombie_foot_pos[1]
        if height_diff < HIGH_PLACE_MIN_Y:
            continue

        distance = get_pos_distance(zombie_foot_pos, player_foot_pos)
        if distance <= HIGH_PLACE_MAX_DISTANCE and distance < best_distance:
            best_player_id = player_id
            best_distance = distance

    return best_player_id


def build_towards_high_target(entity_id, target_id, zombie_pos, player_pos):
    debug_prepare_action(
        entity_id,
        "向高处玩家搭方块",
        "目标id={} 僵尸坐标={} 玩家坐标={}".format(
            target_id,
            format_debug_pos(zombie_pos),
            format_debug_pos(player_pos)
        )
    )
    run_entity_command(entity_id, "replaceitem entity @s slot.weapon.mainhand 0 cobblestone")
    run_entity_command(entity_id, "effect @s jump_boost 2 5 true")
    run_entity_command(entity_id, "effect @s levitation 1 1 true")

    for block_pos in get_high_target_build_positions(zombie_pos, player_pos):
        block_name = get_block_identifier(get_entity_block(entity_id, block_pos))
        if set_block_keep(entity_id, block_pos, "cobblestone"):
            debug_block_action("搭方块", entity_id, block_name, block_pos, True, "high_build_timer")
        else:
            debug_block_action("搭方块", entity_id, block_name, block_pos, False, "setblock keep失败")

    _game_comp.AddTimer(0.25, place_support_block, entity_id)


def get_high_target_build_positions(zombie_pos, player_pos):
    dx = player_pos[0] - zombie_pos[0]
    dz = player_pos[2] - zombie_pos[2]
    horizontal = math.sqrt(dx * dx + dz * dz)
    if horizontal < 0.01:
        dx = 1.0
        dz = 0.0
        horizontal = 1.0

    nx = dx / horizontal
    nz = dz / horizontal
    y = int(math.floor(zombie_pos[1]))

    positions = [
        (
            int(math.floor(zombie_pos[0])),
            y - 1,
            int(math.floor(zombie_pos[2]))
        ),
        (
            int(math.floor(zombie_pos[0] + nx * 1.2)),
            y,
            int(math.floor(zombie_pos[2] + nz * 1.2))
        )
    ]

    if player_pos[1] - zombie_pos[1] >= 5.0:
        positions.append((
            int(math.floor(zombie_pos[0] + nx * 2.2)),
            y + 1,
            int(math.floor(zombie_pos[2] + nz * 2.2))
        ))

    return dedupe_positions(positions)


def build_from_current_position(entity_id, target_id):
    if not entity_id or not is_entity_alive(entity_id):
        return

    try:
        zombie = Entity(entity_id)
        target = Entity(target_id)
        zombie_pos = zombie.FootPos or zombie.Pos
        player_pos = target.FootPos or target.Pos
    except Exception:
        return

    if not zombie_pos or not player_pos:
        return

    debug_prepare_action(
        entity_id,
        "继续搭方块追高处玩家",
        "目标id={} 僵尸坐标={} 玩家坐标={}".format(
            target_id,
            format_debug_pos(zombie_pos),
            format_debug_pos(player_pos)
        )
    )
    for block_pos in get_high_target_build_positions(zombie_pos, player_pos):
        block_name = get_block_identifier(get_entity_block(entity_id, block_pos))
        if set_block_keep(entity_id, block_pos, "cobblestone"):
            debug_block_action("搭方块", entity_id, block_name, block_pos, True, "high_build_timer")
        else:
            debug_block_action("搭方块", entity_id, block_name, block_pos, False, "setblock keep失败")
    place_support_block(entity_id)


def place_support_block(entity_id, zombie_pos=None, player_pos=None):
    if not entity_id or not is_entity_alive(entity_id):
        return
    if zombie_pos and player_pos:
        for block_pos in get_high_target_build_positions(zombie_pos, player_pos):
            block_name = get_block_identifier(get_entity_block(entity_id, block_pos))
            if set_block_keep(entity_id, block_pos, "cobblestone"):
                debug_block_action("搭方块", entity_id, block_name, block_pos, True, "support_block")
            else:
                debug_block_action("搭方块", entity_id, block_name, block_pos, False, "support_block setblock keep失败")
        return

    try:
        entity_pos = compFactory.CreatePos(entity_id).GetFootPos()
    except Exception:
        entity_pos = None

    if not entity_pos:
        debug_block_action("搭方块", entity_id, "unknown", None, False, "support_block没有僵尸坐标")
        return

    block_pos = (
        int(math.floor(entity_pos[0])),
        int(math.floor(entity_pos[1] - 1.0)),
        int(math.floor(entity_pos[2]))
    )
    block_name = get_block_identifier(get_entity_block(entity_id, block_pos))
    debug_prepare_action(
        entity_id,
        "放置脚下支撑方块",
        "目标方块={} 坐标={}".format(block_name, format_debug_pos(block_pos))
    )
    if set_block_keep(entity_id, block_pos, "cobblestone"):
        debug_block_action("搭方块", entity_id, block_name, block_pos, True, "support_block")
    else:
        debug_block_action("搭方块", entity_id, block_name, block_pos, False, "support_block setblock keep失败")


def set_block_keep(entity_id, block_pos, block_name):
    return run_entity_command(
        entity_id,
        "setblock {} {} {} {} keep".format(
            block_pos[0],
            block_pos[1],
            block_pos[2],
            block_name
        )
    )


def dedupe_positions(positions):
    result = []
    exists = set()
    for pos in positions:
        if pos in exists:
            continue
        exists.add(pos)
        result.append(pos)
    return result


def clear_high_building(entity_id):
    run_entity_command(entity_id, "scoreboard players set @s[tag=high_building] place 0")
    if get_real_game_day() < 66:
        run_entity_command(entity_id, "tag @s[tag=high_building] remove place")
    run_entity_command(entity_id, "tag @s remove high_building")


def maybe_trigger_fixed_horde(day, time_of_day):
    if 81 <= day <= 85 and 18000 <= time_of_day < 18600:
        key = "small_{}".format(day)
        if key not in _horde_keys:
            _horde_keys.add(key)
            run_command('tellraw @a {"rawtext":[{"text":"\u00a7c\u00a7l\u5c0f\u578b\u5c38\u6f6e\u6b63\u5728\u903c\u8fd1\uff01\u00a7r"}]}')
            spawn_horde_for_all_players(day, 12, 30, None)

    if day == 100 and 12000 <= time_of_day < 13200:
        key = "final_{}".format(day)
        if key not in _horde_keys:
            _horde_keys.add(key)
            run_command('tellraw @a {"rawtext":[{"text":"\u00a7c\u00a7l\u7b2c100\u5929\u6700\u7ec8\u5c38\u6f6e\u964d\u4e34\uff01\u00a7r"}]}')
            spawn_horde_for_all_players(day, 18, 34, None)
            spawn_horde_for_all_players(day, 2, 30, "tank")
            spawn_horde_for_all_players(day, 1, 32, "summoner")
            spawn_horde_for_all_players(day, 1, 32, "giant")


def spawn_horde_for_all_players(day, count, radius, forced_role):
    players = [player_id for player_id in get_player_list() if not is_player_invisible(player_id)]
    if not players:
        return

    debug_prepare_group_action(
        "生成尸潮",
        "玩家数={} 数量={} 半径={} 强制角色={}".format(len(players), count, radius, forced_role)
    )
    for player_id in players:
        spawn_zombies_near_player(player_id, count, radius, day, forced_role)


def spawn_zombies_near_player(player_id, count, radius, day, forced_role=None):
    try:
        player = Entity(player_id)
        pos = player.Pos
        dimension_id = player.DimensionId
    except Exception:
        return

    if not pos:
        return

    for i in range(count):
        spawn_pos = get_random_spawn_pos(pos, radius)
        debug_prepare_group_action(
            "生成僵尸",
            "玩家id={} 坐标={} 第{}/{}只 强制角色={}".format(
                player_id,
                format_debug_pos(spawn_pos),
                i + 1,
                count,
                forced_role
            )
        )
        try:
            zombie_id = Entity.CreateEngineEntityByTypeStr(
                "minecraft:zombie",
                spawn_pos,
                (0.0, random.uniform(0.0, 360.0)),
                dimension_id
            )
        except Exception as error:
            print("[ZombieAI] spawn failed: {}".format(error))
            zombie_id = None

        if not zombie_id:
            continue

        _game_comp.AddTimer(0.1, initialize_zombie, zombie_id)
        _game_comp.AddTimer(0.4, trigger_zombie_event_once, zombie_id, "aware")

        role = forced_role
        if role is None and day >= 100 and roll_percent(12):
            role = random.choice(("tank", "giant", "summoner"))
        if role:
            _game_comp.AddTimer(0.5, set_zombie_role, zombie_id, role)


def get_random_spawn_pos(center_pos, radius):
    angle = random.random() * math.pi * 2.0
    distance = random.uniform(max(8.0, radius * 0.45), float(radius))
    x = center_pos[0] + math.cos(angle) * distance
    z = center_pos[2] + math.sin(angle) * distance
    y = center_pos[1] + 1.0
    return (x, y, z)


def get_pos_distance(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def get_vector_length(vec):
    return math.sqrt(vec[0] * vec[0] + vec[1] * vec[1] + vec[2] * vec[2])


def get_block_identifier(block_dict):
    if not block_dict:
        return "minecraft:air"
    name = block_dict.get("identifier") or block_dict.get("name") or "minecraft:air"
    if ":" not in name:
        name = "minecraft:" + name
    return name


def is_replaceable_block(block_dict):
    block_name = get_block_identifier(block_dict)
    return block_name in (
        "minecraft:air",
        "minecraft:cave_air",
        "minecraft:void_air",
        "minecraft:water",
        "minecraft:flowing_water",
        "minecraft:lava",
        "minecraft:flowing_lava",
        "minecraft:snow_layer",
        "minecraft:tallgrass",
        "minecraft:double_plant"
    )


def can_zombie_destroy_block(block_name, day):
    if not block_name:
        return False

    block_name = block_name.lower()
    for key in DESTROY_BLACKLIST:
        if key in block_name:
            return False

    if day >= 96:
        return any(key in block_name for key in SOFT_DESTROY_KEYS + STONE_DESTROY_KEYS)

    if day >= DESTROY_STONE_DAY and any(key in block_name for key in STONE_DESTROY_KEYS):
        return True

    if day >= DESTROY_WALL_DAY and any(key in block_name for key in SOFT_DESTROY_KEYS):
        return True

    return False


def is_stone_like_block(block_name):
    block_name = (block_name or "").lower()
    return any(key in block_name for key in STONE_DESTROY_KEYS)


def update_base_raider_targets(timer_id=None):
    day = get_real_game_day()
    if day < 86:
        return

    debug_prepare_group_action("基地破坏扫描", "目标=门/箱子/床/光源")
    blocks = (
        "wooden_door", "iron_door", "chest", "trapped_chest", "barrel",
        "bed", "torch", "lantern", "glowstone", "sea_lantern",
        "redstone_lamp", "lit_redstone_lamp"
    )
    for block_name in blocks:
        run_command(
            "execute as @e[type=zombie,tag=base_raider] at @s anchored eyes "
            "positioned ^ ^ ^1 if block ~ ~ ~ {} run setblock ~ ~ ~ air destroy".format(block_name)
        )
        run_command(
            "execute as @e[type=zombie,tag=base_raider] at @s anchored eyes "
            "positioned ^ ^-1 ^1 if block ~ ~ ~ {} run setblock ~ ~ ~ air destroy".format(block_name)
        )


def maybe_infect_player(player_id, day, zombie_id):
    if day < 96 and not Entity(zombie_id).GetRuntimeAttr(INFECTED_ATTR, 0):
        return

    chance = 35
    if day >= 96:
        chance = 85
    elif day >= 51:
        chance = 50

    if not roll_percent(chance):
        return

    debug_prepare_action(
        zombie_id,
        "感染玩家",
        "玩家id={} 几率={} 天数={}".format(player_id, chance, day)
    )
    hunger_level = 2 if day >= 96 else 1
    weakness_level = 1 if day >= 96 else 0
    duration = 40 if day >= 96 else 22
    run_entity_command(player_id, "effect @s hunger {} {} true".format(duration, hunger_level))
    run_entity_command(player_id, "effect @s weakness {} {} true".format(duration, weakness_level))
    if day >= 96:
        run_entity_command(player_id, "effect @s poison 8 0 true")


def call_nearby_zombies(zombie_id, day):
    radius = 48 if day >= 96 else 32
    debug_prepare_action(zombie_id, "呼叫附近僵尸", "范围={}".format(radius))
    aware_lock_tag = get_event_lock_tag("aware")
    temp_tag = get_event_temp_tag("aware")
    run_entity_command(
        zombie_id,
        "execute at @s run tag @e[type=zombie,r={},tag=!{}] add {}".format(
            radius,
            aware_lock_tag,
            temp_tag
        )
    )
    run_entity_command(
        zombie_id,
        "execute at @s run tag @e[type=zombie,r={},tag={}] add {}".format(
            radius,
            temp_tag,
            aware_lock_tag
        )
    )
    run_entity_command(
        zombie_id,
        "execute at @s run event entity @e[type=zombie,r={},tag={}] aware".format(
            radius,
            temp_tag
        )
    )
    run_entity_command(
        zombie_id,
        "execute at @s run tag @e[type=zombie,r={},tag={}] remove {}".format(
            radius,
            temp_tag,
            temp_tag
        )
    )
    run_entity_command(
        zombie_id,
        "execute at @s run playsound ranzie.horde @a ~~~ 0.7"
    )


def get_passed_game_time():
    if _time_comp:
        try:
            return int(_time_comp.GetTime())
        except Exception:
            pass

    try:
        return int(_dimension_comp.GetLocalTime(0))
    except Exception:
        return 0


def get_real_game_day():
    passed_time = get_passed_game_time()
    day = int(passed_time / 24000) + 1
    debug_day_time_once(passed_time, day)
    return day


def get_time_of_day():
    return get_passed_game_time() % 24000


def debug_day_time_once(passed_time, day):
    global _last_day_debug_key
    key = (day, int(passed_time / 24000))
    if _last_day_debug_key == key:
        return
    _last_day_debug_key = key
    debug_ai("服务端天数校准 passed_time={} day={} time_of_day={}".format(
        passed_time,
        day,
        passed_time % 24000
    ))


def is_night_time():
    time_of_day = get_time_of_day()
    return 12000 <= time_of_day < 23000


def get_stage_start_day(day):
    stage = 1
    for start_day in STAGE_START_DAYS:
        if day >= start_day:
            stage = start_day
    return stage


def get_health_level(day):
    if day >= 76:
        return 4
    if day >= 51:
        return 3
    if day >= 21:
        return 2
    if day >= 6:
        return 1
    return 0


def get_speed_amplifier(day):
    if day >= 96:
        return 4
    if day >= 76:
        return 3
    if day >= 51:
        return 2
    if day >= 11:
        return 1
    if day >= 6:
        return 0
    return -1


def get_miner_level(day):
    if day >= 96:
        return 4
    if day >= 66:
        return 3
    if day >= 56:
        return 2
    if day >= 31:
        return 1
    return 0


def get_place_level(day):
    if day >= 96:
        return 3
    if day >= 86:
        return 2
    if day >= 66:
        return 1
    return 0


def get_pressure_spawn_count(day, time_of_day):
    night = 12000 <= time_of_day < 23000

    if night:
        if day <= 3:
            return 0
        if day <= 5:
            return 1
        if day <= 10:
            return 2
        if day <= 50:
            return 3
        if day <= 55:
            return 6
        if day <= 80:
            return 5
        if day <= 95:
            return 7
        if day <= 99:
            return 10
        return 14

    if day < 11:
        return 0
    if day <= 15:
        return 1 if roll_percent(30) else 0
    if day < 76:
        return 1 if roll_percent(15) else 0
    if day <= 80:
        return 2
    if day <= 95:
        return 3
    if day <= 99:
        return 8
    return 12


def get_spawn_radius(day):
    if day >= 96:
        return 34
    if day >= 51:
        return 30
    return 26


def get_tank_chance(day):
    if day >= 91:
        return 8
    if day >= 51:
        return 5
    if day >= 26:
        return 12
    return 0


def get_climber_chance(day):
    if day >= 96:
        return 28
    if day >= 66:
        return 18
    return 14


def get_warner_chance(day):
    if day >= 96:
        return 30
    return 12


def get_infected_chance(day):
    if day >= 96:
        return 100
    if day >= 51:
        return 45
    if day >= 21:
        return 28
    return 0


def get_bomber_chance(day):
    if day >= 96:
        return 18
    if day >= 81:
        return 12
    return 7


def get_spitter_chance(day):
    if day >= 96:
        return 24
    if day >= 81:
        return 16
    return 11


def get_elite_chance(day):
    if day >= 96:
        return 35
    if day >= 81:
        return 26
    return 18


def is_blood_moon_night():
    passed_time = get_passed_game_time()
    day = int(passed_time / 24000) + 1  # 与屏幕显示的天数一致，从第 1 天开始
    time_of_day = passed_time % 24000
    return day >= 4 and day % 8 == 0 and 12000 <= time_of_day < 23000


def roll_percent(percent):
    return random.random() < max(0.0, min(100.0, float(percent))) * 0.01


def get_player_list():
    try:
        return serverApi.GetPlayerList()
    except Exception:
        return []


def add_entity_tag(entity_id, tag):
    return run_entity_command(entity_id, "tag @s add {}".format(tag))


def trigger_zombie_event(entity_id, event_name):
    debug_prepare_action(entity_id, "触发生物事件", "事件={}".format(event_name))
    try:
        return Entity(entity_id).callEvent(event_name)
    except Exception as error:
        print("[ZombieAI] event failed {} {}: {}".format(entity_id, event_name, error))
        return False


def trigger_zombie_event_once(entity_id, event_name, lock_tag=None):
    debug_prepare_action(entity_id, "尝试触发一次性生物事件", "事件={}".format(event_name))
    lock_tag = lock_tag or get_event_lock_tag(event_name)
    temp_tag = get_event_temp_tag(event_name)
    run_entity_command(entity_id, "tag @s remove {}".format(temp_tag))
    run_entity_command(
        entity_id,
        "execute as @s[tag=!{}] run tag @s add {}".format(lock_tag, temp_tag)
    )
    run_entity_command(
        entity_id,
        "execute as @s[tag={}] run tag @s add {}".format(temp_tag, lock_tag)
    )
    result = run_entity_command(
        entity_id,
        "execute as @s[tag={}] run event entity @s {}".format(temp_tag, event_name)
    )
    run_entity_command(entity_id, "tag @s remove {}".format(temp_tag))
    return result


def run_zombie_event_once(selector, event_name, lock_tag=None):
    debug_prepare_group_action(
        "尝试触发一次性群体事件",
        "选择器={} 事件={}".format(selector, event_name)
    )
    lock_tag = lock_tag or get_event_lock_tag(event_name)
    temp_tag = get_event_temp_tag(event_name)
    selector = add_selector_filter(selector, "tag=!{}".format(lock_tag))
    run_command("tag @e[type=zombie,tag={}] remove {}".format(temp_tag, temp_tag))
    run_command("execute as {} run tag @s add {}".format(selector, temp_tag))
    run_command("execute as @e[type=zombie,tag={}] run tag @s add {}".format(temp_tag, lock_tag))
    result = run_command(
        "execute as @e[type=zombie,tag={}] run event entity @s {}".format(
            temp_tag,
            event_name
        )
    )
    run_command("tag @e[type=zombie,tag={}] remove {}".format(temp_tag, temp_tag))
    return result


def get_event_lock_tag(event_name):
    return EVENT_LOCK_PREFIX + sanitize_tag_name(event_name)


def get_event_temp_tag(event_name):
    return "z100_tmp_" + sanitize_tag_name(event_name)


def sanitize_tag_name(name):
    safe_name = []
    for char in name:
        if char.isalnum() or char == "_":
            safe_name.append(char)
        else:
            safe_name.append("_")
    return "".join(safe_name)


def add_selector_filter(selector, filter_text):
    if selector.endswith("]"):
        return selector[:-1] + "," + filter_text + "]"
    return selector + "[" + filter_text + "]"


def is_zombie_group_command(command):
    if not command:
        return False
    lower_command = command.lower()
    if "tellraw @a" in lower_command:
        return False
    return "type=zombie" in lower_command or "@e[type=zombie" in lower_command


def run_entity_command(entity_id, command):
    if command and "tellraw @a" not in command:
        debug_prepare_action(entity_id, "执行实体命令", "命令={}".format(command))
    return run_command(command, entity_id)


def run_command(command, entity_id=None):
    try:
        command = normalize_command(command)
        if not entity_id and is_zombie_group_command(command):
            debug_prepare_group_action("执行群体命令", "命令={}".format(command))
        if entity_id:
            return _command_comp.SetCommand(command, entity_id, False)
        return _command_comp.SetCommand(command)
    except Exception as error:
        print("[ZombieAI] command failed {}: {}".format(command, error))
        return False


def normalize_command(command):
    if command.startswith("/"):
        return command
    return "/" + command


def is_entity_alive(entity_id):
    try:
        return serverApi.IsEntityAlive(entity_id)
    except Exception:
        return True


def is_zombie(entity_id):
    if not entity_id or entity_id == "-1":
        return False
    try:
        return Entity(entity_id).Identifier == "minecraft:zombie"
    except Exception:
        return False


def is_player(entity_id):
    if not entity_id or entity_id == "-1":
        return False
    try:
        return Entity(entity_id).Identifier == "minecraft:player"
    except Exception:
        return False


def is_player_invisible(player_id):
    if not is_player(player_id):
        return False
    try:
        return compFactory.CreateEffect(player_id).HasEffect("invisibility")
    except Exception:
        try:
            effects = compFactory.CreateEffect(player_id).GetAllEffects() or []
        except Exception:
            effects = []
        for effect in effects:
            if effect.get("effectName") == "invisibility":
                return True
    return False
