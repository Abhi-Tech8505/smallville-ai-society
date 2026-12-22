"""Native application smoke test with fresh scenarios and a separate timed run."""
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import pygame as pg

import main
from capture import demo
from database import Store
from environment import config, configure
from runtime import Runtime


def capture(label,hour,sky,season):
    settings = config()
    settings["time"].update(start_hour=hour,simulation_speed=1,sync_with_real_clock=False,
                            world_day_real_seconds=86400)
    settings["weather"].update(mode="manual",manual_condition=sky)
    settings["seasons"]["current"] = season
    original = main.Panel.draw_clock
    times = []
    def inspect(panel,screen):
        original(panel,screen)
        c = panel.world.clock
        assert (c.world_time,c.weather,c.season)==(f"{hour:02}:00",sky,season)
        times.append(c.phase_name)
        if len(times)==2 and label=="settings":
            pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_F10))
        if len(times)==12:
            print(label,c.world_time,c.phase_name,c.weather,c.season)
            pg.event.post(pg.event.Event(pg.QUIT))
    flip = pg.display.flip
    def record():
        flip()
        if len(times)==12:
            pg.image.save(pg.display.get_surface(),"phase26_"+label+".png")
    with patch.object(main,"config",return_value=settings),patch.object(main.Panel,"draw_clock",inspect),patch.object(pg.display,"flip",record):
        main.main()


def benchmark():
    flip = pg.display.flip
    times = []
    def record():
        flip()
        times.append(perf_counter())
        demo(len(times))
        if len(times)==361:
            print("Windows driver",pg.display.get_driver(),"FPS",360/(times[-1]-times[0]),
                  "first 180",180/(times[180]-times[0]))
            pg.event.post(pg.event.Event(pg.QUIT))
    with Store("graphics-"+uuid4().hex[:10],test=True,configured=True) as store:
        data = config()
        data["weather"].update(mode="manual",manual_condition="Rainy")
        data["seasons"]["current"]="Monsoon"
        configure(store.world,data)
        with patch.object(pg.display,"flip",record),Runtime(store) as runtime:
            main.main(runtime=runtime)


if __name__=="__main__":
    for name,hour in (("morning",6),("afternoon",12),("evening",18),("night",19),("summer",15)):
        capture(name,hour,"Sunny","Summer")
    capture("cloudy",23,"Cloudy","Winter")
    capture("rain",0,"Rainy","Monsoon")
    capture("monsoon",10,"Rainy","Monsoon")
    capture("settings",9,"Sunny","Spring")
    benchmark()
