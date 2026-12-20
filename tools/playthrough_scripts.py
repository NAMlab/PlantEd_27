"""Scripts for tools/playthrough.py: each yields (condition, action) pairs.

condition(manager) -> bool decides when action(manager) runs; one pair at a time.
"""
import pygame

from tools.playthrough import SCREEN


def after_frames(n):
    count = {"n": 0}

    def condition(manager):
        count["n"] += 1
        return count["n"] >= n
    return condition


def in_scene(name):
    return lambda manager: type(manager.scene).__name__ == name


def game_hours(manager):
    scene = manager.scene
    if not hasattr(scene, "gametime"):
        return 0
    return scene.gametime.get_time() / 1000 / 3600


def at_hour(h):
    return lambda manager: game_hours(manager) >= h


def shot(d, name):
    return lambda manager: d.shot(manager.screen, name)


def explore(d):
    """Menus, then the first game day at normal speed with a screenshot every 2 s."""
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(30), shot(d, "title")
    yield after_frames(1), lambda m: d.move(centre)
    yield after_frames(15), shot(d, "title_card_hover")
    yield after_frames(1), lambda m: d.click(centre)
    yield in_scene("DefaultGameScene"), lambda m: None
    for i in range(15):
        yield after_frames(60), shot(d, f"start_{i:02d}")


SCRIPTS = {"explore": explore}


# --- the full game -----------------------------------------------------------------
SPEED = {"play": (115, 842), "fast": (155, 842), "fastest": (197, 842)}
SHOP = {"leaf": (1440, 220), "root": (1537, 220), "branch": (1440, 305), "flower": (1537, 305),
        "water": (1440, 400), "nitrate": (1537, 400), "spray": (1440, 470)}
MENU = (340, 842)
STOMATA = (1350, 30)
SLIDER_X = {"leaf": 57, "stem": 167, "root": 277, "starch": 387}
SLIDER_TOP, SLIDER_BOTTOM = 250, 430


def state(manager):
    s = manager.scene
    if not hasattr(s, "plant"):
        return {}
    p = s.plant
    stem = p.organs[1]
    return {
        "hour": round(game_hours(manager), 1),
        "thumbs": p.upgrade_points,
        "leaves": len(p.organs[0].leaves),
        "branches": len(stem.curve.branches),
        "flowers": len(p.organs[3].flowers),
        "roots": p.organs[2].get_organ_amount(),
        "free_spots": stem.curve.get_free_spots(),
        "masses_g": [round(o.get_mass(), 4) for o in p.organs],
        "sliders": [round(o.percentage, 1) for o in p.organs[:3]] + [round(p.organ_starch.percentage, 1)],
    }


def free_spot(manager):
    """Screen position of the first free spot on the stem, or None."""
    from PlantEd import config
    s = manager.scene
    for branch in s.plant.organs[1].curve.branches:
        for point, spot in zip(branch.points, branch.free_spots):
            if spot == config.FREE_SPOT:
                return int(point[0]), int(point[1] + s.camera.offset_y)
    return None


def buy_on_stem(d, item):
    """Shop click, then place on a free stem spot like a player; notes what changed."""
    def action(manager):
        before = state(manager)
        pos = free_spot(manager)
        if pos is None:
            d.note(f"{before['hour']} h: no free spot for {item}")
            return
        d.click(SHOP[item])
        d.pending = (item, before, pos)
    return action


def place(d):
    def action(manager):
        item, before, pos = d.pending
        d.move((pos[0] + 5, pos[1] + 5))
        d.move(pos)
        import pygame
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
        d.check = (item, before)
    return action


def check(d):
    def action(manager):
        item, before = d.check
        after = state(manager)
        d.note(f"{before['hour']} h buy {item}: thumbs {before['thumbs']}->{after['thumbs']}, "
               f"leaves {before['leaves']}->{after['leaves']}, branches {before['branches']}->"
               f"{after['branches']}, flowers {before['flowers']}->{after['flowers']}, "
               f"roots {before['roots']}->{after['roots']}")
    return action


def stem_purchase(d, item):
    yield after_frames(2), buy_on_stem(d, item)
    yield after_frames(5), lambda m: place(d)(m) if getattr(d, "pending", None) else None
    yield after_frames(15), lambda m: check(d)(m) if getattr(d, "pending", None) else None
    yield after_frames(1), lambda m: setattr(d, "pending", None)


def simple_purchase(d, item, target, drag_to=None):
    def start(m):
        d.check = (item, state(m))
        d.click(SHOP[item])
    yield after_frames(2), start
    if drag_to:
        yield after_frames(5), lambda m: d.drag(target, drag_to, steps=20)
    else:
        yield after_frames(5), lambda m: d.click(target)
    yield after_frames(15), check(d)


def set_slider(d, name, percent):
    def action(m):
        organ = {"leaf": 0, "stem": 1, "root": 2}.get(name)
        current = m.scene.plant.organ_starch.percentage if organ is None else m.scene.plant.organs[organ].percentage
        if name == "starch":  # starch slider goes from -100 (bottom) to +100 (top)
            y = lambda p: SLIDER_BOTTOM - (p + 100) / 200 * (SLIDER_BOTTOM - SLIDER_TOP)
        else:
            y = lambda p: SLIDER_BOTTOM - p / 100 * (SLIDER_BOTTOM - SLIDER_TOP)
        d.drag((SLIDER_X[name], int(y(current))), (SLIDER_X[name], int(y(percent))))
    return action


def keep_fastest(d):
    """The game falls back to an old speed after a slow answer: note it and click again."""
    def action(m):
        speed = m.scene.gametime.GAMESPEED
        if speed != 4800:
            d.note(f"{game_hours(m):.1f} h: speed was {speed}, clicked fastest again")
            d.click(SPEED["fastest"])
    return action


def full_game(d):
    """A whole season at the fastest speed, buying like a careful player."""
    d.report["days"] = []
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(20), shot(d, "title")
    yield after_frames(1), lambda m: d.move(centre)
    yield after_frames(5), lambda m: d.click(centre)
    yield in_scene("DefaultGameScene"), lambda m: None
    yield after_frames(30), shot(d, "game_start")
    yield after_frames(1), lambda m: d.click(SPEED["fastest"])
    yield at_hour(2), lambda m: None
    yield from simple_purchase(d, "root", (SCREEN[0] // 2 - 150, 820))
    yield after_frames(5), shot(d, "after_root")
    plan = {
        12: [("slider", "leaf", 60), ("slider", "root", 40)],
        13: [("stem", "leaf"), ("stem", "leaf")],
        15: [("stem", "branch"), ("stem", "leaf")],
        17: [("water", None)],
        18: [("stem", "branch"), ("pause", None)],
        20: [("nitrate", None), ("stomata", None)],
        22: [("slider", "stem", 50), ("stem", "flower"), ("stem", "flower")],
        24: [("stem", "flower"), ("stem", "flower"), ("stem", "flower")],
        26: [("stem", "flower"), ("stem", "flower"), ("slider", "starch", 0)],
    }
    for day in range(1, 26):
        yield at_hour(day * 24 - 12), lambda m, day=day: (
            d.report["days"].append(state(m)), d.shot(m.screen, f"day_{day + 9:02d}_noon"))
        yield after_frames(1), keep_fastest(d)
        for kind, a, *b in plan.get(day + 9, []):
            if kind == "stem":
                yield from stem_purchase(d, a)
            elif kind == "slider":
                yield after_frames(2), set_slider(d, a, b[0])
                yield after_frames(5), lambda m, a=a: d.note(f"slider {a}: {state(m)['sliders']}")
            elif kind == "water":
                yield from simple_purchase(d, "water", (SCREEN[0] // 2 - 200, 600), (SCREEN[0] // 2 + 200, 600))
            elif kind == "nitrate":
                yield from simple_purchase(d, "nitrate", (SCREEN[0] // 2, 820))
            elif kind == "stomata":
                yield after_frames(2), lambda m: d.click(STOMATA)
            elif kind == "pause":
                yield after_frames(2), lambda m: d.key(pygame.K_ESCAPE)
                yield after_frames(10), shot(d, "pause_menu")
                yield after_frames(2), lambda m: d.key(pygame.K_ESCAPE)
        yield after_frames(10), lambda m, day=day: d.shot(m.screen, f"day_{day + 9:02d}_after")
    yield in_scene("EndScene"), lambda m: None
    yield after_frames(60), shot(d, "end_scene")
    yield after_frames(200), shot(d, "end_scene_later")


SCRIPTS["full_game"] = full_game


def speed_check(d):
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(20), lambda m: d.move(centre)
    yield after_frames(5), lambda m: d.click(centre)
    yield in_scene("DefaultGameScene"), lambda m: None
    yield after_frames(30), lambda m: d.note(str([(type(b).__name__, tuple(b.rect)) for b in m.scene.ui.button_sprites]))
    yield after_frames(1), lambda m: d.click(SPEED["fastest"])
    yield after_frames(5), lambda m: d.note(f"speed {m.scene.gametime.GAMESPEED}")
    yield after_frames(60), lambda m: d.note(f"speed {m.scene.gametime.GAMESPEED}, hour {game_hours(m)}")


SCRIPTS["speed_check"] = speed_check


def menus(d):
    """Every menu screen: credits, options, scores (offline), back to the title."""
    for name, pos in [("credits", (450, 865)), ("options", (700, 865)), ("scores", (950, 865))]:
        yield after_frames(20), lambda m: d.move((5, 5))
        yield after_frames(5), lambda m, pos=pos: d.click(pos)
        yield after_frames(30), lambda m, name=name: (d.shot(m.screen, name), d.note(f"{name}: {type(m.scene).__name__}"))
        yield after_frames(5), lambda m: d.key(pygame.K_ESCAPE)
        yield after_frames(20), lambda m, name=name: (d.shot(m.screen, f"after_{name}_escape"),
                                                      d.note(f"escape from {name}: {type(m.scene).__name__}"))


SCRIPTS["menus"] = menus


def watch_hours(d):
    """Start a game at the fastest speed and record the game hour every 2 s for 40 s."""
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(20), lambda m: d.move(centre)
    yield after_frames(5), lambda m: d.click(centre)
    yield in_scene("DefaultGameScene"), lambda m: None
    yield after_frames(150), lambda m: d.click(SPEED["fastest"])
    for i in range(20):
        yield after_frames(60), lambda m: d.note(f"hour {game_hours(m):.1f}, plant {state(m)['masses_g']}")
    yield after_frames(1), shot(d, "after_failure")


SCRIPTS["watch_hours"] = watch_hours


def banner(m):
    return getattr(m.scene, "connection_text", None)


def start_fastest(d):
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(20), lambda m: d.move(centre)
    yield after_frames(5), lambda m: d.click(centre)
    yield in_scene("DefaultGameScene"), lambda m: None
    yield after_frames(5), lambda m: d.click(SPEED["fastest"])


def quit_from_pause_menu(d):
    yield after_frames(2), lambda m: d.key(pygame.K_ESCAPE)
    quit_button = (SCREEN[0] // 2 + 150, int(SCREEN[1] / 3.4 + 430 + 20 + 25))  # ui.py pause menu
    yield after_frames(10), lambda m: d.click(quit_button)
    yield after_frames(120), lambda m: (d.shot(m.screen, "after_quit"), d.note(f"scene after quit: {type(m.scene).__name__}"))


def fault(d):
    """Run with --fail-at-step or --drop-steps: record the clock, the banner and the plant."""
    yield from start_fastest(d)
    shown = {"shot": False}
    for i in range(25):
        def look(m, i=i):
            d.note(f"{i * 2:2d} s: hour {game_hours(m):.2f}, speed {m.scene.gametime.GAMESPEED}, "
                   f"banner {banner(m)!r}, leaf+root g {state(m)['masses_g'][0] + state(m)['masses_g'][2]:.4f}")
            if banner(m) and not shown["shot"]:
                d.shot(m.screen, "banner")
                shown["shot"] = True
        yield after_frames(60), look
    yield after_frames(1), shot(d, "end_of_watch")
    yield from quit_from_pause_menu(d)


def server_crash(d):
    """The server process dies mid-game: the client keeps retrying and the player can quit."""
    yield from start_fastest(d)
    yield after_frames(150), lambda m: (d.note(f"killing server at hour {game_hours(m):.2f}"), d.server.kill())
    for i in range(8):
        yield after_frames(60), lambda m, i=i: d.note(f"hour {game_hours(m):.2f}, banner {banner(m)!r}")
    yield after_frames(1), shot(d, "server_gone")
    yield from quit_from_pause_menu(d)


SCRIPTS["fault"] = fault
SCRIPTS["server_crash"] = server_crash


def uploads_recorded(d):
    path = d.out / "blocked_calls.jsonl"
    return len(path.read_text().splitlines()) if path.exists() else 0


def upload_consent(d):
    """Quit a short game, then check the end screen uploads only on request (issue #17)."""
    yield from start_fastest(d)
    yield after_frames(200), lambda m: None
    yield from quit_from_pause_menu(d)
    yield after_frames(60), lambda m: (d.shot(m.screen, "end_screen"),
                                       d.note(f"uploads before asking: {uploads_recorded(d)}"))
    upload = (SCREEN[0] // 2 - 170, SCREEN[1] - SCREEN[1] // 10 + 35)
    menu = (SCREEN[0] // 2 + 170, SCREEN[1] - SCREEN[1] // 10 + 35)
    yield after_frames(1), lambda m: d.click(upload)
    yield after_frames(90), lambda m: (d.shot(m.screen, "after_upload"),
                                       d.note(f"after one click: {uploads_recorded(d)}, state {m.scene.upload_state}"))
    yield after_frames(1), lambda m: d.click(upload)
    yield after_frames(90), lambda m: d.note(f"after two clicks: {uploads_recorded(d)}, state {m.scene.upload_state}")
    yield after_frames(1), lambda m: d.click(menu)
    yield after_frames(30), lambda m: d.note(f"menu button: {type(m.scene).__name__}")


SCRIPTS["upload_consent"] = upload_consent


def sizes(d):
    """Screens at the current --size, and how long loading takes."""
    import time as _time
    d.report["timing"] = {}
    started = {}
    yield after_frames(1), lambda m: d.report["timing"].update(title_shown_s=round(_time.time() - d.started, 1))
    yield after_frames(20), shot(d, "title")
    centre = (SCREEN[0] // 2, SCREEN[1] // 2)
    yield after_frames(1), lambda m: d.move(centre)
    yield after_frames(5), lambda m: (started.update(t=_time.time()), d.click(centre))
    yield in_scene("DefaultGameScene"), lambda m: d.report["timing"].update(
        game_scene_s=round(_time.time() - started["t"], 1))
    yield (lambda m: m.scene.level_loaded), lambda m: d.report["timing"].update(
        level_loaded_s=round(_time.time() - started["t"], 1))
    yield (lambda m: m.scene.level_loaded and game_hours(m) > 1.2 and not m.scene.request_running), \
        lambda m: d.report["timing"].update(first_step_s=round(_time.time() - started["t"], 1))
    yield after_frames(60), shot(d, "game")
    yield after_frames(1), lambda m: d.key(pygame.K_ESCAPE)
    yield after_frames(10), shot(d, "pause")
    yield after_frames(1), lambda m: d.key(pygame.K_ESCAPE)
    yield from quit_from_pause_menu(d)


SCRIPTS["sizes"] = sizes
