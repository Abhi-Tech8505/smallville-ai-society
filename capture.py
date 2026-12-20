"""Run the real app, measure 180 frame intervals and save a displayed frame."""
from time import perf_counter
from unittest.mock import patch

import pygame as pg
import main
from settings import HEADER, TILE


def demo(frame):
    """Use only ordinary mouse and keyboard events for the local test scenario."""
    commands = {
        5: (pg.K_1, (2,15), pg.K_c),
        10: (pg.K_1, (4,12), None),
        30: (pg.K_2, (5,13), pg.K_c),
        60: (pg.K_3, (12,10), pg.K_d),
        110: (pg.K_1, (5,12), pg.K_t),
        130: (pg.K_1, (11,10), pg.K_m),
        145: (pg.K_2, (5,13), pg.K_i),
    }
    if frame not in commands:
        return
    key, (x,y), action = commands[frame]
    pos = (x*TILE + TILE//2, HEADER + y*TILE + TILE//2)
    pg.event.post(pg.event.Event(pg.KEYDOWN,key=key))
    pg.event.post(pg.event.Event(pg.MOUSEMOTION,pos=pos))
    if action is None:
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN,button=3,pos=pos))
    else:
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=action))


def capture(day=6, initial_seconds=0, label="daytime"):
    flip = pg.display.flip
    times = []

    def record():
        flip()
        times.append(perf_counter())
        if day in (5,7):
            demo(len(times))
        if day == 4 and len(times) == 5:
            pos = (17*TILE + TILE//2, HEADER + 2*TILE + TILE//2)
            pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=3, pos=pos))
        if day == 3 and len(times) in (10, 20, 30, 40, 50):
            # Exercise the regular input path on the first apple tree.
            x, y = next((x,y) for y,row in enumerate(main.make_map())
                        for x,kind in enumerate(row) if kind == "Fruit tree")
            pos = (x*TILE + TILE//2, HEADER + y*TILE + TILE//2)
            pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=pos))
        if len(times) == 181:
            surface = pg.display.get_surface()
            name = f"day6_{label}.png" if day == 6 else f"day{day}.png"
            print(name, pg.display.get_driver(), surface.get_size(), 180/(times[-1]-times[0]), "FPS")
            pg.image.save(surface, name)
            pg.event.post(pg.event.Event(pg.QUIT))

    with patch.object(pg.display, "flip", record):
        if day == 7:
            from uuid import uuid4
            from database import Store
            from runtime import Runtime
            with Store("window-"+uuid4().hex[:10],test=True) as store, Runtime(store) as runtime:
                print("Test run",store.run_id)
                main.main(runtime=runtime)
        else:
            main.main(initial_seconds)


if __name__ == "__main__":
    capture()
    capture(initial_seconds=390, label="nighttime")
