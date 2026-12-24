"""Retry a manager decision against a single immutable public observation."""

from copy import deepcopy

from .config import ROLES, SHAPES
from .football import Invalid, opening, touchline

MAX_ATTEMPTS = 10


class AttemptsExhausted(RuntimeError):
    """The manager failed the decision. A new episode is required."""


class InvalidReply(Invalid):
    """Malformed model output, distinct from a provider error."""

    def __init__(self, message, raw):
        super().__init__(message)
        # Limit the amount of untrusted output repeated in the next prompt.
        self.response = raw[:2000] if isinstance(raw, str) else None


def scripted(obs):
    return opening(obs) if obs["phase"] == "prematch" else touchline(obs)


def feedback(obs, action, reason):
    """Explain a failed constraint using only public squad numbers and state."""
    if not isinstance(action, dict):
        return reason
    if reason in ("XI does not match formation", "Reshuffle does not fit formation"):
        shape = action.get("formation", obs.get("plan", {}).get("formation"))
        if not isinstance(shape, str) or shape not in SHAPES:
            return f"Unknown formation. Choose one of {', '.join(SHAPES)}."
        if obs["phase"] == "prematch":
            pool = obs["squad"] + obs.get("market", [])
            xi = [str(i) for i in action["xi"]]
        else:
            pool = obs["xi"] + obs["bench"]
            xi = [p["id"] for p in obs["xi"]]
            for off, on in action.get("subs", []):
                if str(off) in xi:
                    xi.remove(str(off))
                xi.append(str(on))
        roles = [p["role"] for p in pool if p["id"] in xi]
        actual = ", ".join(f"{roles.count(r)} {r}" for r in ROLES)
        expected = ", ".join(
            f"{n} {r}" for n, r in zip(SHAPES[shape], ROLES, strict=True)
        )
        return f"{reason}. Selected {actual}. {shape} requires {expected}, allowing vacant outfield slots only when short-handed."
    if reason == "Ineligible substitution":
        outgoing = [p["id"] for p in obs["xi"] + obs["forced"]]
        incoming = [p["id"] for p in obs["bench"]]
        return f"{reason}. Replace a player from {outgoing} with one from {incoming}. Dismissed players cannot be replaced."
    if reason == "Hold must be explicit and exclusive":
        return (
            'To hold, send only stop and "hold": true. Omit hold when making changes.'
        )
    if reason == "Invalid substitution count":
        return f"{reason}. Use a list of at most {obs['subs']} pairs."
    return reason


def decide(obs, controller, accept, numbers=None, *, errors=None, checkpoint=None):
    """Only an explicitly delegated stop may use the scripted policy."""
    if controller is None:
        action = scripted(obs)
        return action, accept(action)
    errors = [] if errors is None else errors
    view = numbers.observe(obs) if numbers else obs
    while len(errors) < MAX_ATTEMPTS:
        correction = None
        if errors:
            previous = errors[-1]
            correction = dict(
                attempt=len(errors) + 1,
                max_attempts=MAX_ATTEMPTS,
                previous_action=previous["action"],
                error=previous["error"],
            )
            if "response" in previous:
                correction["previous_response"] = previous["response"]
        choice = None
        try:
            choice = controller(deepcopy(view), deepcopy(correction))
            action = numbers.decode(choice) if numbers else choice
            return action, accept(action)
        except Invalid as exc:
            rejection = dict(
                action=deepcopy(choice), error=feedback(view, choice, str(exc))
            )
            if isinstance(exc, InvalidReply):
                rejection["response"] = exc.response
            errors.append(rejection)
            if checkpoint:
                checkpoint(errors)
    raise AttemptsExhausted(
        f"All {MAX_ATTEMPTS} attempts were rejected at {obs.get('stop', 'week ' + str(obs.get('week')))}"
    )


def diagnostics(accepted, first, invalid, pending=False):
    assigned = accepted + int(pending)
    return dict(
        assigned_decisions=assigned,
        accepted_decisions=accepted,
        attempts=accepted + invalid,
        invalid=invalid,
        first_attempt_valid=first,
        first_attempt_validity=first / assigned if assigned else None,
    )
