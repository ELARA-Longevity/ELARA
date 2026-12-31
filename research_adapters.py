"""Pure transport projections. Call after host authentication, before host delivery."""

from research import handle, render


def web_request(body):
    return handle(body)


def telegram_text(text, *, technical=False):
    """Return plain text. The host retains the authenticated return address."""
    return render(handle({"question": text, "technical": technical}))


def omega_lookup(question):
    """One-argument JSON string bridge suitable for a host Python call."""
    import json

    return json.dumps(
        handle({"question": question, "technical": True}), ensure_ascii=False
    )
