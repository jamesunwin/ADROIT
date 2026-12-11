"""The home page's plan account (OR-05, 1.0.3): for each provider a plan's tool is offered for
(``agents.subscription.ENABLED``), a button that starts the tool's own sign-in in the person's browser and, once the
tool reports that it is signed in to a plan, a switch: the provider's model requests on an API key (off, the
default) or on the person's own plan through that tool (on); and, signed in, a button that signs the tool out
again. On the home page, under the auto-approve switch (the
owner, 2026-12-10: not a page of its own; the switch is not shown before the sign-in).

The sign-in is the tool's, not ADROIT's: the button runs the tool's own sign-in command (``codex login``), the tool
opens its provider's page and keeps what it is given, and ADROIT reads only the tool's status afterwards. No key
and no sign-in is read, shown or stored here.

The choice is the workbench's own, for the runs it starts from then on: it is kept in this process's settings and
environment (``ADROIT_OPENAI_ACCOUNT``), which every run it starts inherits, and nowhere on disk."""
from __future__ import annotations

import asyncio
import os

from nicegui import run, ui

from adroit.agents import subscription
from adroit.core.config import get_settings

NAMES = {"anthropic": "Anthropic", "openai": "OpenAI"}
NOTE = ("On: {name}'s model requests are run by {tool} on this machine, on your own sign-in to it; ADROIT never sees "
        "or stores it. Each is counted against a run's cap at the model's API price and billed to no API key. If the "
        "plan's limit is reached the run stops and can be resumed. Screenshots and papers need an API key.")
SIGN_IN_NOTE = ("Opens {tool}'s own sign-in in your browser. You sign in to {tool} with your own plan; ADROIT never "
                "sees or stores the sign-in. Then {name}'s models can be used on your plan instead of an API key.")
POLL_S = 2.0                               # how often the tool is asked whether the person has signed in


def choose(provider: str, account: str) -> str:
    """Take a provider's account for the runs this workbench starts from now on; what was chosen, in words."""
    setattr(get_settings(), f"{provider}_account", account)
    route = subscription.route_for(provider)                 # refuses anything but the API key or the provider's tool
    os.environ[f"ADROIT_{provider.upper()}_ACCOUNT"] = account
    return "an API key" if route == subscription.API else subscription.route_words(route)


def switch() -> None:
    """Each offered provider's plan account: its tool's sign-in, then its switch."""
    for provider in subscription.offered_providers():
        _account(provider)


def _account(provider: str) -> None:
    """One provider's controls. Nothing is shown until the tool's status is read (no model request: its version
    and sign-in commands). Not signed in to a plan: the sign-in button. Signed in: the switch, with the tool's own
    words for its sign-in. A choice already made is always shown with its switch, so that it can be turned off."""
    name, tool = NAMES[provider], subscription.offered(provider)
    state = {"cancelled": False}
    with ui.column().classes("items-center gap-0 mt-2"):
        button = ui.button(f"Sign in to use {tool.plan} for {name}'s models").props("outline no-caps") \
            .mark(f"sign_in_{tool.key}")
        hint = ui.label(SIGN_IN_NOTE.format(tool=tool.name, name=name)) \
            .classes("text-xs text-gray-500 max-w-2xl text-center")
        with ui.row().classes("items-center gap-2") as waiting:
            ui.spinner(size="sm")
            ui.label(f"Waiting for you to sign in to {tool.name} in your browser")
            cancel = ui.button("Cancel").props("flat dense no-caps").mark(f"cancel_sign_in_{tool.key}")
        control = ui.switch(f"Use {tool.plan} for {name}'s models, through {tool.name}",
                            value=_current(provider) == tool.key).mark(f"account_{provider}")
        note = ui.label(NOTE.format(name=name, tool=tool.name)).classes("text-xs text-gray-500 max-w-2xl text-center")
        said = ui.label("").classes("text-sm text-gray-700").mark(f"status_{tool.key}")
        out = ui.button(f"Sign out of {tool.name}").props("flat dense no-caps").classes("text-xs") \
            .mark(f"sign_out_{tool.key}")
        with ui.dialog() as ask, ui.card():
            ui.label(f"Sign out of {tool.name}?").classes("text-lg font-medium")
            ui.label(f"This signs {tool.name} out on this machine, for everything that uses it, not only ADROIT. "
                     f"{name}'s requests go back to an API key.").classes("text-sm text-gray-700")
            with ui.row().classes("justify-end w-full"):
                ui.button("Cancel", on_click=ask.close).props("flat no-caps")
                confirm = ui.button("Sign out").props("no-caps").mark(f"confirm_sign_out_{tool.key}")
        for element in (button, hint, waiting, control, note, out):
            element.set_visibility(False)

        def show(found: subscription.Status, also: str = "") -> None:
            chosen = _current(provider) == tool.key
            for element in (control, note):
                element.set_visibility(found.usable or chosen)
            for element in (button, hint):
                element.set_visibility(not found.usable)
            waiting.set_visibility(False)
            out.set_visibility(found.usable)
            said.text = also + (found.words() if found.usable or chosen or also else "")

        async def read() -> None:
            found = await run.io_bound(subscription.status, tool.key)
            if found is not None:                              # None: the workbench is stopping
                show(found)

        async def sign_in() -> None:
            began = await run.io_bound(subscription.begin_sign_in, tool.key)
            if began is None:
                return
            why, mine = began                     # this page follows and ends its own sign-in only (W1-02)
            if why:
                said.text = why
                ui.notify(why)
                return
            state["cancelled"] = False
            for element in (button, hint):
                element.set_visibility(False)
            waiting.set_visibility(True)
            said.text = ""
            found = None
            for _ in range(max(1, int(subscription.SIGN_IN_TIMEOUT_S / POLL_S))):
                await asyncio.sleep(POLL_S)
                ended = not subscription.signing_in(tool.key, mine)   # read before the status: the status is its last
                found = await run.io_bound(subscription.status, tool.key)
                if found is None or found.usable or state["cancelled"] or ended:
                    break
            await run.io_bound(subscription.stop_sign_in, tool.key, mine)
            if found is None:
                return
            if found.usable:
                show(found)
                ui.notify(f"{found.words()}. Turn the switch on to use it")
            else:
                show(found, "The sign-in was cancelled. " if state["cancelled"] else "The sign-in was not completed. ")

        def stop() -> None:
            state["cancelled"] = True

        async def sign_out() -> None:
            ask.close()
            why = await run.io_bound(subscription.sign_out, tool.key)
            if why is None:
                return
            if why:
                said.text = why
                ui.notify(why)
                return
            control.value = False                # the person signed out: the provider's requests are on a key again
            found = await run.io_bound(subscription.status, tool.key)
            if found is not None:
                show(found)
            ui.notify(f"Signed out of {tool.name}")

        def changed(event) -> None:
            chosen = choose(provider, tool.key if event.value else subscription.API)
            ui.notify(f"{name}: runs started from now on use {chosen}")

        button.on_click(sign_in)
        cancel.on_click(stop)
        out.on_click(ask.open)
        confirm.on_click(sign_out)
        control.on_value_change(changed)
        ui.timer(0.1, read, once=True)


def _current(provider: str) -> str:
    try:
        return subscription.route_for(provider)
    except ValueError:
        return subscription.API
