"""Offline fake of media.display for the T04 simulation."""

import os


class Display:
    ST7701 = 0
    LAYER_OSD0 = 0
    _initialized = False
    _width = 800
    _height = 480
    frames_shown = 0

    @classmethod
    def init(cls, display_type, width=0, height=0, fps=0, flag=0,
             osd_num=1, to_ide=False, quality=90):
        cls._initialized = True
        cls._width = width
        cls._height = height
        cls.frames_shown = 0

    @classmethod
    def show_image(cls, image, x=0, y=0, layer=None, alpha=None,
                   pixel_format=None, flag=0):
        if not cls._initialized:
            raise RuntimeError("Display.init() was not called")
        if image.width > cls._width or image.height > cls._height:
            raise ValueError("image exceeds display size")
        cls.frames_shown += 1

    @classmethod
    def width(cls):
        return cls._width

    @classmethod
    def height(cls):
        return cls._height

    @classmethod
    def list_modes(cls):
        return [(cls.ST7701, 800, 480, 60)]

    @classmethod
    def deinit(cls):
        cls._initialized = False