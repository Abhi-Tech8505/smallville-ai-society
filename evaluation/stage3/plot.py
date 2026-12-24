"""Plot only recorded five-minute checkpoints, without extrapolation."""
import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(sys.argv[1])
rows=[json.loads(line) for line in (out/"checkpoints.jsonl").read_text().splitlines()]
if (out/"interrupted-restore.json").exists():
    partial=json.loads((out/"interrupted-restore.json").read_text())
    rows.extend(dict(tick=partial["restored_tick"],agent=owner,**r) for owner,r in partial["agents"].items())
fig,axes=plt.subplots(2,2,figsize=(12,7),sharex=True,layout="constrained")
for ax,key in zip(axes.flat,("health","hunger","thirst","energy")):
    for owner,name,style in [("agent_1","Shivmurti / Qwen","o-"),("agent_2","Indrajeet / Llama","x--")]:
        points=[r for r in rows if r["agent"]==owner]
        ax.plot([r["tick"] for r in points],[r[key] for r in points],style,label=name,ms=5,lw=1.6)
    ax.set(xlim=(0,max(r["tick"] for r in rows)),ylim=(-3,103),title=key.capitalize(),ylabel="Points",xlabel="Simulation tick")
    ax.grid(alpha=.25)
    if key in ("hunger","thirst"):
        ax.axhline(80,color="#8a4b38",alpha=.6,linestyle=":")
    elif key=="energy":
        ax.axhline(20,color="#8a4b38",alpha=.6,linestyle=":")
axes[0,0].legend(loc="lower left")
fig.suptitle("Smallville survival at recorded checkpoints")
fig.savefig(out/"survival.png",dpi=160)
