"""K230 board-side GPIO input setup for T36.

CanMV does not route every pin to GPIO by default: ``FPIOA.set_function`` must
be called before ``Pin`` is created.  The official 03-Machine/pin_irq.py shows
the same sequence, and the T36 report records the runtime probe of GPIO52.
"""

from machine import Pin, FPIOA


def setup_input_pin(pin_num, edge="falling"):
    """Map ``pin_num`` to its GPIO function and return an input Pin.

    The external T35 circuit already provides a 10 kOhm pull-up for the
    low-active (falling-edge) case; the internal pull is only a second line of
    defence and can be overridden by the board wiring.  For a rising-edge
    configuration the internal pull is down, because the external circuit is
    then assumed to idle low.
    """
    if edge not in ("falling", "rising"):
        raise ValueError("edge must be 'falling' or 'rising'")

    fpioa = FPIOA()
    function_name = "GPIO%d" % pin_num
    function = getattr(FPIOA, function_name, None)
    if function is None:
        raise ValueError("FPIOA has no %s function" % function_name)

    before = fpioa.get_pin_func(pin_num)
    fpioa.set_function(pin_num, function)
    after = fpioa.get_pin_func(pin_num)

    pull = Pin.PULL_UP if edge == "falling" else Pin.PULL_DOWN
    pin = Pin(pin_num, Pin.IN, pull=pull, drive=7)
    info = {
        "pin": pin_num,
        "edge": edge,
        "function_before": before,
        "function_set": function,
        "function_after": after,
        "pull": "up" if edge == "falling" else "down",
        "initial_level": pin.value(),
        "active_level": 0 if edge == "falling" else 1,
    }
    return pin, info


def read_level(pin):
    return pin.value()