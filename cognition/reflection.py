"""Evidence-linked reflection from actual completed outcomes."""

def reflect(outcomes):
    if not outcomes:
        return None
    lines = []
    for turn_id, outcome in reversed(outcomes):
        result = "succeeded" if outcome.get("success") else "failed"
        reason = outcome.get("reason", "no reason reported")
        lines.append(f"Turn {turn_id}: {outcome.get('action','action')} {result}; {reason}.")
    failures = [o for _, o in outcomes if not o.get("success")]
    adjustment = "Reobserve and choose a feasible alternative." if failures else "Continue checking current observations."
    return " ".join(lines + [adjustment])
