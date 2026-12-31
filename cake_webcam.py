"""Webcam support for Cake games, using pygame's built-in camera module."""

import os
import re
import time


class CakeWebcam:
    def __init__(self, runtime):
        self.runtime = runtime
        self.module = None
        self.device = None
        self.frame = None
        self.names = []

    def list(self):
        """Names of the connected cameras ([] if none or unsupported)."""
        try:
            import pygame.camera
            pygame.camera.init()
            self.module = pygame.camera
            self.names = [str(name) for name in pygame.camera.list_cameras()]
        except Exception:  # camera backends raise many different error types
            self.names = []
        return list(self.names)

    def open(self, index):
        self.close()
        if not self.names:
            self.list()
        index = int(index)
        if not 0 <= index < len(self.names):
            return False
        try:
            device = self.module.Camera(self.names[index], (640, 480))
            device.start()
        except Exception:
            return False
        self.device = device
        return True

    def draw(self, x, y, width, height, mirror=True):
        """Draw the live picture, cropped to fill the box. False until a frame arrives."""
        pg = self.runtime.pg
        if self.device:
            try:
                self.frame = self.device.get_image()
            except Exception:
                self.close()
        if self.frame is None:
            return False
        fw, fh = self.frame.get_size()
        width, height = int(width), int(height)
        scale = max(width / fw, height / fh)
        picture = pg.transform.smoothscale(self.frame.convert(24), (round(fw * scale), round(fh * scale)))
        if mirror:
            picture = pg.transform.flip(picture, True, False)
        area = pg.Rect((picture.get_width() - width) // 2, (picture.get_height() - height) // 2, width, height)
        self.runtime._surface().blit(picture, (x, y), area)
        return True

    def folder(self, name):
        """Create (if needed) and return Pictures/CakePhotoBooth/<name>."""
        safe = re.sub(r"[^\w@.+ -]", "_", str(name)).strip(" .")[:60] or "Guest"
        if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", safe):
            safe = "_" + safe
        base = os.path.join(os.path.expanduser("~"), "Pictures")
        path = os.path.join(base, "CakePhotoBooth", safe)
        os.makedirs(path, exist_ok=True)
        return path

    def save(self, name, x, y, width, height):
        """Save part of the screen as a PNG in the person's folder; returns the file name."""
        surface = self.runtime._surface()
        area = self.runtime.pg.Rect(int(x), int(y), int(width), int(height)).clip(surface.get_rect())
        filename = "photo-" + time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1000000:06d}.png"
        try:
            self.runtime.pg.image.save(surface.subsurface(area), os.path.join(self.folder(name), filename))
        except Exception:
            return ""
        return filename

    def close(self):
        if self.device:
            try:
                self.device.stop()
            except Exception:
                pass
        self.device = None
        self.frame = None
