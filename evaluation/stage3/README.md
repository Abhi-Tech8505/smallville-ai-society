# Stage 3 real-time evaluation

The runner uses the same Runtime as the window and headless application. Each elapsed real-second boundary commits a heartbeat and snapshot. At 1x from a fresh checkpoint, the heartbeat IDs and ticks must both match the requested range. A backlog of eight seconds stops the run, and each database connection uses a three-second lock timeout, 4.5-second statement timeout, and five-second transaction timeout. Saves use synchronous commit. Paused and accelerated production runs still log by real second, so their tick values can repeat or advance by more than one.

From the repository root, run the bounded verification with:

    .venv/Scripts/python.exe evaluation/stage3/run.py --ticks 600

The default is 120 ticks. The 3,600-tick option remains available. The 86,400-tick option additionally requires the explicit --approve-simulated-day flag. It is for an authorized one-day evaluation and is not launched automatically. Input is checked before provisioning databases or creating evidence files.

The runner uses the designated Smallville test cluster, creates three unique databases, and enables local sanitized Qwen diagnostics in the run evidence directory. It stops scheduling new decisions before the cap, then drains only executed terminal feedback. A route still in progress is preserved and reported as an interrupted shutdown. A failed or ambiguous database commit leaves recovery to the last committed checkpoint. Do not run automatic cleanup against prior evidence.
