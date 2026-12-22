# What this agent does

## In one sentence

This is a small **AI character in a pretend world**: it looks at its needs and nearby map, remembers some past experiences, asks a local AI model what to do, and applies that action in a simple grid simulation.

## What type of agent is it?

It is a **memory-enabled, LLM-driven simulation agent**. It is not a general-purpose chatbot, and it has no job or assigned role. The code names this character `agent_2`.

The character has needs such as hunger, thirst, energy, and health. It can choose from seven actions: move, gather, eat, drink, rest, talk, and share. The world is a small, fixed grid with food, water, rocks, and obstacles.

## How one heartbeat works

When you run heartbeat mode, the agent repeats these steps once per snapshot:

1. **Look around:** Read its current position and needs, and see nearby grid tiles.
2. **Remember:** Search its own saved memories for up to three that seem relevant.
3. **Choose:** Send the current situation and those memories to the local Ollama model (`llama3.2:1b`). The model must return one structured decision.
4. **Check and act:** The program checks the decision format, then the pretend world applies the action. For example, moving onto a blocked tile fails; drinking works only while standing on a water tile.
5. **Learn from the result:** Update the plan based on whether the action worked, then create memories of the observation, decision, and result. Talk/share messages can also be remembered.
6. **Save and log:** Save the latest state and memories in PostgreSQL, and write timing and retrieved-memory IDs to a JSONL log. The terminal also shows the chosen action, reason, outcome, updated state, and retrieved memory IDs for each snapshot.

The model suggests an action; the simulation code decides whether that action is valid and changes the world state. Memories help guide later choices, but are included as past evidence, not guaranteed current facts.

## Ways to run it

- **Heartbeat:** Repeatedly simulate the agent. The default is 3,600 snapshots (about one hour, with roughly one-second intervals).
- **Experiment:** Save a sample memory about finding water, then compare one decision with memory retrieval enabled and one without it.

Run either command from the project folder:

```powershell
python runner.py --heartbeat
python runner.py --experiment
```

For a short heartbeat test:

```powershell
python runner.py --heartbeat --duration 10
```

## What it needs

- Python packages listed in `requirements.txt`
- PostgreSQL, to save the agent's state and memories
- Ollama running locally, with `llama3.2:1b` for decisions and `all-minilm` for turning text into searchable memory vectors

In short: **the model chooses, the mock world checks and carries out the choice, and the database lets the character remember what happened.**
