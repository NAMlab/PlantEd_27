import pygame

from PlantEd import config


class Hover_Message:
    def __init__(self, font, line_height, margin):
        self.rect = None
        self.font = font
        self.line_height = line_height
        self.margin = margin
        self.hover_surface = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.timer = 1
        self.w = 0
        self.h = 0

    def update(self, dt):
        self.timer -= dt if self.timer > 0 else 0

    def set_message(self, message):
        lines = message.split("*")
        self.w, h = (
            0,
            len(lines) * (self.line_height + self.margin) + self.margin,
        )
        labels = []

        # init label and remember widest
        for i in range(len(lines)):
            self.font.render("ls", True, config.BLACK)
            label = self.font.render("{}".format(lines[i]), True, config.BLACK)
            self.w = (
                label.get_width() if self.w < label.get_width() else self.w
            )
            labels.append(label)
        self.w += 2 * self.margin
        self.h = h
        self.hover_surface = pygame.Surface((self.w, h), pygame.SRCALPHA)
        pygame.draw.rect(
            self.hover_surface,
            config.WHITE,
            (0, 0, self.w, h),
            border_radius=2,
        )
        for i in range(len(labels)):
            self.hover_surface.blit(
                labels[i],
                (
                    self.margin,
                    (self.line_height + self.margin) * i + self.margin,
                ),
            )

    def handle_event(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN:
            self.timer = 1.5
            #self.hover_surface.fill((0, 0, 0, 0))
        if e.type == pygame.MOUSEMOTION:
            self.timer = 1.5
            self.hover_surface.fill((0, 0, 0, 0))

    def draw(self, screen):
        if self.timer <= 0:
            # next to the cursor, but always whole on the screen (issue #56)
            x, y = pygame.mouse.get_pos()
            width, height = screen.get_size()
            x = max(0, min(x, width - self.w))
            y = max(0, min(y, height - self.h))
            screen.blit(self.hover_surface, (x, y))
