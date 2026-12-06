"""Offline fake of media.media for the T04 simulation."""


class MediaManager:
    initialized = False
    init_count = 0
    deinit_count = 0

    @classmethod
    def init(cls):
        cls.initialized = True
        cls.init_count += 1

    @classmethod
    def deinit(cls):
        cls.initialized = False
        cls.deinit_count += 1