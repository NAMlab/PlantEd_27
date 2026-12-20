import pygame


class Singleton:
    """
    A non-thread-safe helper class to ease implementing singletons.
    This should be used as a decorator -- not a metaclass -- to the
    class that should be a singleton.

    The decorated class can define one `__init__` function that
    takes only the `self` argument. Also, the decorated class cannot be
    inherited from. Other than that, there are no restrictions that apply
    to the decorated class.

    To get the singleton instance, use the `instance` method. Trying
    to use `__call__` will result in a `TypeError` being raised.

    """

    def __init__(self, decorated):
        self._decorated = decorated

    def instance(self):
        """
        Returns the singleton instance. Upon its first call, it creates a
        new instance of the decorated class and calls its `__init__` method.
        On all subsequent calls, the already created instance is returned.

        """
        try:
            return self._instance
        except AttributeError:
            self._instance = self._decorated()
            return self._instance

    def __call__(self):
        raise TypeError("Singletons must be accessed through `instance()`.")

    def __instancecheck__(self, inst):
        return isinstance(inst, self._decorated)


def get_time():
    return pygame.time.get_ticks()


# Speeds: game milliseconds per real millisecond, minus 1 (get_time adds real time itself).
NORMAL_SPEED = 360
FASTER_SPEED = 2400
FASTEST_SPEED = 4800
PAUSED_SPEED = -1


@Singleton
class GameTime:
    """The game clock.

    The clock stops while there is at least one reason to pause ("player": the pause menu,
    "server": waiting for the simulation, "connection": no connection). The speed the player
    chose is kept apart from the pauses, so a pause never undoes it, and a pause for one
    reason never ends another (issue #16).
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.starttime = pygame.time.get_ticks()
        self.currenttime = self.starttime
        self.GAMESPEED = NORMAL_SPEED
        self.chosen_speed = NORMAL_SPEED
        self.pause_reasons = set()
        self.timediff = 0  # game time gained through speeds other than real time
        self.deltatime = self.starttime  # when the speed last changed
        self.set_speed(self.GAMESPEED)

    def set_speed(self, speed):
        """Low level: change the running speed now. Use choose_speed, pause and unpause."""
        ticks = pygame.time.get_ticks()
        self.timediff += (ticks - self.deltatime) * self.GAMESPEED
        self.deltatime = ticks
        self.GAMESPEED = speed

    @property
    def paused(self) -> bool:
        return bool(self.pause_reasons)

    def choose_speed(self, speed):
        """The player's speed; takes effect at once, or when the last pause ends."""
        self.chosen_speed = speed
        if not self.paused:
            self.set_speed(speed)

    def pause(self, reason="player"):
        if not self.pause_reasons:
            self.set_speed(PAUSED_SPEED)
        self.pause_reasons.add(reason)

    def unpause(self, reason="player"):
        self.pause_reasons.discard(reason)
        if not self.pause_reasons and self.GAMESPEED != self.chosen_speed:
            self.set_speed(self.chosen_speed)

    def play(self):
        self.choose_speed(NORMAL_SPEED)

    def faster(self):
        self.choose_speed(FASTER_SPEED)

    def fastest(self):
        self.choose_speed(FASTEST_SPEED)

    def get_time(self):
        return (
            pygame.time.get_ticks()
            - self.starttime
            + self.timediff
            + ((pygame.time.get_ticks() - self.deltatime) * self.GAMESPEED)
        )

    @property
    def time_since_start_in_hours(self) -> float:
        """
        Method to get the number of hours elapsed in the game since the game was started.

        Returns: The passed hours as :py:class:`float`.

        """
        ticks = self.get_time()
        hour = 1000 * 60 * 60
        hours = ticks / hour

        return hours


