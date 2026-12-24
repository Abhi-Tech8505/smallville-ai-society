from collections import Counter
from automation import BASIC_AUTO, MANUAL
import os
from contextlib import nullcontext
from uuid import uuid4
from time import perf_counter, sleep

import pygame as pg

from settings import COLS, ROWS, TILE, WIDTH, HEIGHT, HEADER, WINDOW, FPS
from terrain import make_map
from rendering import COLORS, ResourcePicker, render_map, with_grid
from interface import Panel
from craft_menu import CraftMenu
from build_menu import BuildMenu, BUILD_BUTTON, draw_structures
from construction import CHEST
from farm_menu import FarmMenu, draw_plots, KEYS
from resources import ResourceManager
from interactions import World
from registry import new_world
from controllers import Controllers
from walker import draw_walker
from atmosphere import Atmosphere
from environment import Calendar, config
from environment_panel import EnvironmentPanel
from viewport import Display, PREFERENCES, POINTER_EVENTS, logical_point

ARROWS = {pg.K_LEFT: (-1,0), pg.K_RIGHT: (1,0),
          pg.K_UP: (0,-1), pg.K_DOWN: (0,1)}
ACTIONS = {pg.K_c: "collect", pg.K_d: "drink", pg.K_t: "transfer", pg.K_m: "message",
           pg.K_e: "eat", pg.K_r: "rest"}


def selected_item(world, active, chosen):
    items = [k for k,v in world.entities[active].inventory.items() if v]
    return items[chosen[active] % len(items)] if items else None


def tile_at(position):
    x, y = position
    y -= HEADER
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        return x // TILE, y // TILE
    return None


def main(initial_seconds=0, runtime=None, display_path=PREFERENCES, population='llama'):
    controllers = None
    # Let SDL use the monitor's physical pixels even with Windows scaling enabled.
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS","permonitorv2")
    pg.display.init()
    pg.font.init()
    try:
        display = Display(display_path)
        screen = display.canvas
        pg.display.set_caption("Smallville | Willow Creek")
        world = runtime.world if runtime else new_world(population, Calendar(config()), factory=World)
        if not runtime:
            controllers = Controllers(world)
        resources = world.resources
        grid = resources.grid
        counts = Counter(tile for row in grid for tile in row)
        if not runtime:
            world.update(initial_seconds)
        depleted = resources.depleted_positions()
        picker = ResourcePicker(grid)
        base = render_map(grid, False, depleted, picker)
        maps = {False: base, True: with_grid(base)}
        atmosphere = Atmosphere(world.clock.cycle.seed)
        active = next(iter(world.entities),None)
        movement = world.entities[active].movement if active else None
        chosen = {key: 0 for key in world.entities}
        held = []
        overlay = True
        panel = Panel(counts, world)
        menu = CraftMenu(world)
        build = BuildMenu(world)
        farm = FarmMenu()
        editor = None
        def pick(point):
            if point is None or menu.covers(point):
                return None, None
            tile = tile_at(point)
            if resources.structure_at(tile) or tile in world.farm.plots:
                return point, tile
            return point, picker.target(point,tile)

        pointer, selected = pick(display.pointer())
        lines = False
        previous = perf_counter()
        while True:
            start = perf_counter()
            with runtime.frame() if runtime else nullcontext():
                if not runtime:
                    world.update(start - previous)
                    controllers.pump()
                keys = list(world.entities)
                if active not in keys:
                    active = next(iter(keys),None)
                    movement = world.entities[active].movement if active else None
                    held.clear()
                    farm.open = menu.open = build.open = False
                if active:
                    chosen.setdefault(active,0)
                previous = start
                for event in pg.event.get():
                    if event.type == pg.QUIT:
                        return
                    if event.type == pg.KEYDOWN and event.key == pg.K_F11:
                        if not getattr(event,"repeat",False):
                            display.switch(not display.fullscreen)
                            if editor:
                                editor.fullscreen = display.fullscreen
                            held.clear()
                            pointer, selected = pick(display.pointer())
                        continue
                    if event.type in (pg.VIDEORESIZE,pg.WINDOWSIZECHANGED,pg.WINDOWRESIZED,
                                      pg.WINDOWMAXIMIZED,pg.WINDOWRESTORED):
                        display.refresh()
                        pointer, selected = pick(display.pointer())
                        continue
                    if event.type in POINTER_EVENTS:
                        pos = logical_point(display.rect,event.pos)
                        if pos is None:
                            pointer = selected = None
                            continue
                        event = pg.event.Event(event.type,dict(event.dict,pos=pos))
                    if editor:
                        if editor.handle(event):
                            editor = None
                            pointer, selected = pick(display.pointer())
                        continue
                    if event.type == pg.KEYDOWN and event.key == pg.K_F10:
                        editor = EnvironmentPanel(world,display)
                        held.clear()
                        farm.open = build.open = menu.open = False
                        continue
                    if event.type == pg.WINDOWLEAVE:
                        pointer = None
                        selected = None
                    if event.type == pg.WINDOWFOCUSLOST:
                        held.clear()
                    if event.type == pg.KEYUP and event.key in held:
                        held.remove(event.key)
                    if event.type in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN):
                        pointer, selected = pick(event.pos)
                    keydown = event.type == pg.KEYDOWN and not getattr(event,"repeat",False)
                    left = event.type == pg.MOUSEBUTTONDOWN and event.button == 1
                    if keydown and event.key == pg.K_a and active and not world.entities[active].owner:
                        mode = world.entities[active].control.mode
                        world.set_mode(active,BASIC_AUTO if mode==MANUAL else MANUAL)
                        held.clear()
                        farm.open = build.open = menu.open = False
                        panel.show_controls = True
                        continue
                    if keydown and event.key == pg.K_v:
                        panel.show_controls = not panel.show_controls
                        continue
                    if keydown and keys and (pg.K_1 <= event.key <= pg.K_9 or event.key==pg.K_n):
                        index = (keys.index(active)+1)%len(keys) if event.key==pg.K_n else event.key-pg.K_1
                        if index>=len(keys):
                            continue
                        active = keys[index]
                        chosen.setdefault(active,0)
                        movement = world.entities[active].movement
                        held.clear()
                        if world.entities[active].control.mode != MANUAL:
                            farm.open = build.open = menu.open = False
                        continue
                    if not active or world.entities[active].control.mode != MANUAL:
                        # Global display, inspection and clock commands stay available.
                        if left and event.pos[1] < HEADER:
                            panel.clock_click(event.pos)
                        if not keydown or event.key not in (pg.K_ESCAPE,pg.K_TAB,pg.K_g,pg.K_p,pg.K_i):
                            continue
                    if keydown and event.key == pg.K_f:
                        farm.open = not farm.open
                        build.open = menu.open = False
                        continue
                    if keydown and event.key in (pg.K_b,pg.K_k):
                        farm.open = False
                    if farm.open:
                        if keydown and event.key in (pg.K_LEFTBRACKET,pg.K_RIGHTBRACKET):
                            farm.index = 1 - farm.index
                            continue
                        if left and event.pos[0] >= WIDTH and event.pos[1] >= HEADER:
                            if 345 <= event.pos[1] < 405:
                                farm.index = int(event.pos[0] >= 1125)
                            continue
                        if (keydown and event.key in KEYS) or (left and tile_at(event.pos) is not None):
                            action = "plant" if left else KEYS[event.key]
                            pos = tile_at(pointer) if pointer else None
                            result = world.interact(uuid4().hex,active,action,pos,item=farm.crop)
                            panel.feedback(active,result)
                            continue
                    if (keydown and event.key == pg.K_b) or (left and not build.open and BUILD_BUTTON.collidepoint(event.pos)):
                        build.open = bool(build.names) and not build.open
                        menu.open = False
                        continue
                    if keydown and event.key == pg.K_k:
                        build.open = False
                    if build.open:
                        if build.select(event):
                            continue
                        if left and tile_at(event.pos) is not None:
                            selected = tile_at(event.pos)
                            result = world.interact(uuid4().hex,active,"build",selected,item=build.name)
                            panel.feedback(active,result)
                            if result.success:
                                build.open = False
                            continue
                    if keydown and event.key in (pg.K_j,pg.K_l,pg.K_o):
                        target = tile_at(pointer) if pointer else None
                        chest = resources.structure_at(target)
                        if event.key == pg.K_o:
                            build.chest_index += 1
                            continue
                        action = "deposit" if event.key == pg.K_j else "withdraw"
                        item = selected_item(world, active, chosen)
                        if action == "withdraw":
                            item = build.chest_item(chest) if chest and chest.kind == CHEST else None
                        result = world.interact(uuid4().hex,active,action,target,item=item)
                        panel.feedback(active,result)
                        continue
                    if event.type == pg.KEYDOWN or (event.type == pg.MOUSEBUTTONDOWN and menu.covers(event.pos)):
                        recipe = menu.handle(event)
                        if recipe:
                            result = world.interact(uuid4().hex,active,"craft",item=recipe)
                            panel.feedback(active,result)
                            if result.success:
                                items = [k for k,v in world.entities[active].inventory.items() if v]
                                chosen[active] = items.index(recipe)
                        if event.type == pg.MOUSEBUTTONDOWN or recipe:
                            continue
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 1 and event.pos[1] < HEADER:
                        panel.clock_click(event.pos)
                        held.clear()
                        continue
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 3 and selected is not None and world.clock.running:
                        held.clear()
                        movement.navigate(tile_at(event.pos))
                    if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                        if resources.at(selected):
                            panel.feedback("Debug", world.debug_collect(selected))
                    if event.type == pg.KEYDOWN:
                        if event.key == pg.K_i and active:
                            chosen[active] += 1
                        if event.key == pg.K_TAB:
                            panel.show_terrain = not panel.show_terrain
                        if event.key in ACTIONS and not getattr(event, "repeat", False):
                            target = selected
                            action = ACTIONS[event.key]
                            nearby = (action in ("collect", "drink")
                                      and not (getattr(event, "mod", 0) & pg.KMOD_SHIFT))
                            if event.key in (pg.K_t, pg.K_m):
                                # A person can stand in front of a tree canopy.
                                physical = tile_at(pointer) if pointer else None
                                target = next((e.id for e in world.entities.values()
                                               if e.position == physical), None)
                            result = world.interact(uuid4().hex, active, action,
                                                    target, item=selected_item(world, active, chosen),
                                                    text="Hello!", nearby=nearby)
                            panel.feedback(active, result)
                            if result.success and action == "rest":
                                held.clear()
                            if result.success and event.key == pg.K_c:
                                items = [k for k,v in world.entities[active].inventory.items() if v]
                                collected = next(iter(result.changes["inventory"][active]))
                                chosen[active] = items.index(collected)
                        if event.key == pg.K_ESCAPE:
                            return
                        if event.key == pg.K_g:
                            lines = not lines
                        if event.key == pg.K_p:
                            overlay = not overlay
                        if event.key in ARROWS and event.key not in held and world.clock.running:
                            held.append(event.key)
                            movement.step(ARROWS[event.key])
                if held and not movement.path and world.clock.running:
                    movement.step(ARROWS[held[-1]])
                current = resources.depleted_positions()
                if current != depleted:
                    depleted = current
                    base = render_map(grid, False, depleted, picker)
                    pointer, selected = pick(pointer)
                    maps = {False: base, True: with_grid(base)}
                screen.blit(maps[lines], (0, HEADER))
                draw_plots(screen,world.farm)
                draw_structures(screen,world)
                panel.active = active
                panel.item = selected_item(world, active, chosen) if active else None
                panel.build = build
                for entity in world.entities.values():
                    draw_walker(screen, entity.movement, overlay and entity.id == active)
                if editor:
                    editor.preview.tick = world.clock.tick
                    editor.preview._phase = world.clock._phase
                    editor.preview.offset = editor.hour*60-editor.preview.elapsed_seconds*1440/editor.preview.cycle.day_seconds
                atmosphere.draw(screen, editor.preview if editor else world.clock)
                for entity in world.entities.values():
                    panel.badge(screen, entity)
                panel.draw(screen, grid, selected, lines, movement, overlay)
                if active and world.entities[active].control.mode == MANUAL:
                    menu.draw(screen, panel)
                    build.draw(screen,panel,tile_at(pointer) if pointer else None)
                if farm.open:
                    farm.draw(screen,panel,tile_at(pointer) if pointer else None)
                panel.floating_notice(screen)
                if editor:
                    editor.draw(screen,panel)
            display.present()
            if runtime:
                runtime.monitor.frames += 1
            sleep(max(0, 1/FPS - (perf_counter()-start)))
    finally:
        if controllers:
            controllers.close()
        pg.quit()


def launch():
    import argparse
    import psycopg
    from database import Store, WriterBusy
    from runtime import Runtime, Interrupted

    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="default")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--population", choices=("duo","qwen","llama","empty","demo"), default="duo")
    args = parser.parse_args()
    if args.offline:
        main(population=args.population)
        return
    try:
        with Store(args.run, args.test, configured=True, population=args.population) as store, Runtime(store) as runtime:
            print("Logging to",store.database,store.run_id,"from tick",store.world.clock.tick)
            main(runtime=runtime)
    except (psycopg.Error, WriterBusy, Interrupted, ValueError) as exc:
        raise SystemExit(f"LOGGING INTERRUPTED: {exc}") from exc


if __name__ == "__main__":
    launch()
