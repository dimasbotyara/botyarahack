"""Мини-рендерер SVG-иконок Lucide для pygame.

Pygame не умеет открывать SVG напрямую, поэтому читаем используемое Lucide-подмножество
(линии, окружности, прямоугольники и полилинии) и рисуем его pygame-примитивами.
Это сохраняет векторную чёткость и не добавляет Cairo/внешних runtime-зависимостей.
"""
from __future__ import annotations

import functools
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pygame

ICON_DIR = Path(__file__).resolve().parent.parent / 'assets' / 'icons' / 'lucide'


@functools.lru_cache(maxsize=32)
def _elements(name: str):
    path = ICON_DIR / f'{name}.svg'
    root = ET.parse(path).getroot()
    vb = [float(v) for v in root.attrib.get('viewBox', '0 0 24 24').split()]
    shapes = []
    for el in root:
        tag = el.tag.rsplit('}', 1)[-1]
        attrs = el.attrib
        if tag in ('line', 'circle', 'rect'):
            keys = {'line': ('x1','y1','x2','y2'), 'circle': ('cx','cy','r'),
                    'rect': ('x','y','width','height')}[tag]
            shapes.append((tag, tuple(float(attrs[k]) for k in keys)))
        elif tag == 'polyline':
            nums = [float(n) for n in re.findall(r'-?\d+(?:\.\d+)?', attrs['points'])]
            pts = tuple(zip(nums[::2], nums[1::2]))
            shapes.append((tag, pts))
    return tuple(vb), tuple(shapes)


def draw_icon(surface: pygame.Surface, name: str, rect: pygame.Rect | tuple,
              color: tuple[int, int, int], width: int = 2) -> None:
    """Нарисовать Lucide SVG в заданном прямоугольнике."""
    rect = pygame.Rect(rect)
    (vx, vy, vw, vh), shapes = _elements(name)
    sx, sy = rect.width / vw, rect.height / vh
    scale = min(sx, sy)
    ox = rect.x + (rect.width - vw * scale) / 2 - vx * scale
    oy = rect.y + (rect.height - vh * scale) / 2 - vy * scale

    def point(x, y):
        return round(ox + x * scale), round(oy + y * scale)

    stroke = max(1, round(width * scale))
    for tag, data in shapes:
        if tag == 'line':
            pygame.draw.line(surface, color, point(data[0], data[1]),
                             point(data[2], data[3]), stroke)
        elif tag == 'polyline' and len(data) > 1:
            pygame.draw.lines(surface, color, data[0] == data[-1],
                              [point(x, y) for x, y in data], stroke)
        elif tag == 'circle':
            cx, cy, radius = data
            pygame.draw.circle(surface, color, point(cx, cy),
                               max(1, round(radius * scale)), stroke)
        elif tag == 'rect':
            x, y, w, h = data
            pygame.draw.rect(surface, color,
                             pygame.Rect(*point(x, y), round(w * scale), round(h * scale)),
                             stroke)
