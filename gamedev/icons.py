"""Небольшой pygame-рендерер официальных SVG-иконок Lucide.

Pygame сам по себе не открывает SVG. Иконки хранятся как официальные
Lucide SVG-файлы, их кривые аппроксимируются полилиниями, а контуры
растеризуются аналитически с 4× supersampling. Так сохраняются круглые
окончания/стыки и скругления SVG без Cairo и других runtime-зависимостей.
"""
from __future__ import annotations

import functools
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from .canvas import Canvas

ICON_DIR = Path(__file__).resolve().parent.parent / 'assets' / 'icons' / 'lucide'
_TOKEN_RE = re.compile(r'[AaCcHhLlMmQqSsTtVvZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?')
_ARG_COUNTS = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4,
               'Q': 4, 'T': 2, 'A': 7}


def _flatten_path(path_data: str) -> tuple[tuple[tuple[float, float], ...], ...]:
    """Flatten the path commands used in Lucide SVGs into drawable polylines."""
    tokens = _TOKEN_RE.findall(path_data)
    paths: list[list[tuple[float, float]]] = []
    current_path: list[tuple[float, float]] = []
    x = y = start_x = start_y = 0.0
    last_cubic = last_quad = None
    command = None
    i = 0

    def read_point(px, py, relative):
        if relative:
            return x + px, y + py
        return px, py

    def append_point(point):
        nonlocal x, y
        x, y = point
        if not current_path or point != current_path[-1]:
            current_path.append(point)

    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in 'Zz':
                if current_path:
                    append_point((start_x, start_y))
                    paths.append(current_path)
                    current_path = []
                x, y = start_x, start_y
                last_cubic = last_quad = None
                command = None
                continue
        if command is None:
            continue
        upper = command.upper()
        count = _ARG_COUNTS.get(upper)
        if count is None or i + count > len(tokens) or tokens[i].isalpha():
            command = None
            continue
        vals = [float(v) for v in tokens[i:i + count]]
        i += count
        relative = command.islower()
        old_x, old_y = x, y

        if upper == 'M':
            point = read_point(vals[0], vals[1], relative)
            if current_path:
                paths.append(current_path)
            current_path = []
            start_x, start_y = point
            append_point(point)
            command = 'l' if relative else 'L'
            last_cubic = last_quad = None
        elif upper == 'L':
            append_point(read_point(vals[0], vals[1], relative))
            last_cubic = last_quad = None
        elif upper == 'H':
            append_point((x + vals[0] if relative else vals[0], y))
            last_cubic = last_quad = None
        elif upper == 'V':
            append_point((x, y + vals[0] if relative else vals[0]))
            last_cubic = last_quad = None
        elif upper == 'C':
            c1 = read_point(vals[0], vals[1], relative)
            c2 = read_point(vals[2], vals[3], relative)
            end = read_point(vals[4], vals[5], relative)
            for n in range(1, 13):
                t = n / 12
                u = 1 - t
                append_point((u**3 * old_x + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0],
                              u**3 * old_y + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]))
            last_cubic, last_quad = c2, None
        elif upper == 'S':
            c1 = ((2 * old_x - last_cubic[0], 2 * old_y - last_cubic[1])
                  if last_cubic else (old_x, old_y))
            c2 = read_point(vals[0], vals[1], relative)
            end = read_point(vals[2], vals[3], relative)
            for n in range(1, 13):
                t = n / 12
                u = 1 - t
                append_point((u**3 * old_x + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0],
                              u**3 * old_y + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]))
            last_cubic, last_quad = c2, None
        elif upper == 'Q':
            control = read_point(vals[0], vals[1], relative)
            end = read_point(vals[2], vals[3], relative)
            for n in range(1, 9):
                t = n / 8
                u = 1 - t
                append_point((u*u*old_x + 2*u*t*control[0] + t*t*end[0],
                              u*u*old_y + 2*u*t*control[1] + t*t*end[1]))
            last_quad, last_cubic = control, None
        elif upper == 'T':
            control = ((2 * old_x - last_quad[0], 2 * old_y - last_quad[1])
                       if last_quad else (old_x, old_y))
            end = read_point(vals[0], vals[1], relative)
            for n in range(1, 9):
                t = n / 8
                u = 1 - t
                append_point((u*u*old_x + 2*u*t*control[0] + t*t*end[0],
                              u*u*old_y + 2*u*t*control[1] + t*t*end[1]))
            last_quad, last_cubic = control, None
        elif upper == 'A':
            end = read_point(vals[5], vals[6], relative)
            points = _arc_points((x, y), end, vals[0], vals[1], vals[2],
                                 bool(vals[3]), bool(vals[4]))
            for point in points:
                append_point(point)
            last_cubic = last_quad = None
        if upper not in ('C', 'S', 'Q', 'T'):
            if upper not in ('M',):
                last_cubic = last_quad = None

    if current_path:
        paths.append(current_path)
    return tuple(tuple(path) for path in paths if len(path) > 1)


def _arc_points(start, end, rx, ry, rotation, large_arc, sweep):
    """SVG endpoint-arc conversion; returns sampled points excluding start."""
    x1, y1 = start
    x2, y2 = end
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or start == end:
        return (end,)
    phi = math.radians(rotation % 360)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp = cos_phi * dx + sin_phi * dy
    yp = -sin_phi * dx + cos_phi * dy
    scale = xp*xp/(rx*rx) + yp*yp/(ry*ry)
    if scale > 1:
        factor = math.sqrt(scale)
        rx, ry = rx * factor, ry * factor
    denom = rx*rx*yp*yp + ry*ry*xp*xp
    numer = max(0.0, rx*rx*ry*ry - denom)
    sign = -1 if large_arc == sweep else 1
    coef = sign * math.sqrt(numer / denom) if denom else 0.0
    cxp = coef * rx * yp / ry
    cyp = coef * -ry * xp / rx
    cx = cos_phi * cxp - sin_phi * cyp + (x1 + x2) / 2
    cy = sin_phi * cxp + cos_phi * cyp + (y1 + y2) / 2
    ux, uy = (xp - cxp) / rx, (yp - cyp) / ry
    vx, vy = (-xp - cxp) / rx, (-yp - cyp) / ry
    theta = math.atan2(uy, ux)
    delta = math.atan2(ux*vy - uy*vx, ux*vx + uy*vy)
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    steps = max(3, math.ceil(abs(delta) / (math.pi / 12)))
    points = []
    for n in range(1, steps + 1):
        angle = theta + delta * n / steps
        px = rx * math.cos(angle)
        py = ry * math.sin(angle)
        points.append((cx + cos_phi*px - sin_phi*py,
                       cy + sin_phi*px + cos_phi*py))
    points[-1] = end
    return points


@functools.lru_cache(maxsize=32)
def _elements(name: str):
    root = ET.parse(ICON_DIR / f'{name}.svg').getroot()
    vb = [float(v) for v in root.attrib.get('viewBox', '0 0 24 24').split()]
    shapes = []
    for el in root:
        tag = el.tag.rsplit('}', 1)[-1]
        attrs = el.attrib
        if tag == 'path':
            shapes.extend(('polyline', path) for path in _flatten_path(attrs['d']))
        elif tag == 'line':
            keys = ('x1', 'y1', 'x2', 'y2')
            shapes.append((tag, tuple(float(attrs[k]) for k in keys)))
        elif tag == 'circle':
            circle = tuple(float(attrs[k]) for k in ('cx', 'cy', 'r'))
            if circle[2] > 0:
                shapes.append((tag, circle))
        elif tag == 'rect':
            x, y, w, h = (float(attrs.get(k, 0))
                          for k in ('x', 'y', 'width', 'height'))
            if w <= 0 or h <= 0:
                continue
            # В SVG заданный только rx (или только ry) применяется к обеим
            # осям. У Lucide углы круглые, поэтому частый случай rx == ry
            # ниже растеризуется точно, без аппроксимации дуг полилинией.
            rx_value = attrs.get('rx')
            ry_value = attrs.get('ry')
            rx = abs(float(rx_value if rx_value is not None else ry_value or 0))
            ry = abs(float(ry_value if ry_value is not None else rx_value or 0))
            rx, ry = min(rx, w / 2), min(ry, h / 2)
            if rx == 0 or ry == 0:
                rx = ry = 0
            if math.isclose(rx, ry, abs_tol=1e-9):
                shapes.append((tag, (x, y, w, h, rx)))
            else:
                data = (
                    f'M{x + rx} {y} H{x + w - rx} '
                    f'A{rx} {ry} 0 0 1 {x + w} {y + ry} '
                    f'V{y + h - ry} A{rx} {ry} 0 0 1 {x + w - rx} {y + h} '
                    f'H{x + rx} A{rx} {ry} 0 0 1 {x} {y + h - ry} '
                    f'V{y + ry} A{rx} {ry} 0 0 1 {x + rx} {y} Z'
                )
                shapes.extend(('polyline', path)
                              for path in _flatten_path(data))
        elif tag in ('polyline', 'polygon'):
            nums = [float(n) for n in re.findall(
                r'[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?', attrs['points'])]
            points = list(zip(nums[::2], nums[1::2]))
            if tag == 'polygon' and points and points[0] != points[-1]:
                points.append(points[0])
            shapes.append(('polyline', tuple(points)))
    return tuple(vb), tuple(shapes)


def draw_icon(surface: pygame.Surface | Canvas, name: str, rect: pygame.Rect | tuple,
              color: tuple[int, int, int], width: int = 2) -> None:
    """Нарисовать Lucide SVG без промежуточного масштабирования растра.

    Canvas получает логический rect, но иконка сразу растеризуется в его
    реальный размер в окне. Иначе цепочка «4× → logical → window» делает
    тонкие штрихи одновременно рваными и мыльными на нецелых масштабах.
    """
    rect = pygame.Rect(rect)
    if rect.width <= 0 or rect.height <= 0:
        return
    target = surface
    if not isinstance(surface, pygame.Surface):
        from .canvas import Canvas
        if isinstance(surface, Canvas):
            rect = surface._rect(rect)
            target = surface.real
            if rect.width <= 0 or rect.height <= 0:
                return
    image = _raster_icon(name, rect.width, rect.height, tuple(color), width)
    target.blit(image, rect.topleft)


@functools.lru_cache(maxsize=512)
def _raster_icon(name: str, width_px: int, height_px: int,
                 color: tuple[int, int, int], stroke_width: int) -> pygame.Surface:
    """Растеризовать SVG-контур в реальные пиксели с 4× SSAA.

    Расстояние до каждого сегмента даёт круглые linecap/linejoin, как в
    Lucide. В отличие от pygame.draw.rect/circle, обводка располагается по
    центру пути, а не смещается внутрь фигуры. Готовый coverage сводится
    точным box-filter'ом с округлением, поэтому тонкие линии не темнеют.
    """
    supersample = 4
    out_w, out_h = max(1, width_px), max(1, height_px)
    high_w, high_h = out_w * supersample, out_h * supersample
    (vx, vy, vw, vh), shapes = _elements(name)
    scale = min(high_w / vw, high_h / vh)
    ox = (high_w - vw * scale) / 2 - vx * scale
    oy = (high_h - vh * scale) / 2 - vy * scale
    radius = max(0.0, stroke_width * scale / 2)
    radius_sq = radius * radius
    coverage = bytearray(high_w * high_h)

    def bounds(lo: float, hi: float, limit: int) -> tuple[int, int]:
        # Один запасной сэмпл на краю оставляет проверку расстояния точной,
        # в том числе когда граница проходит ровно через центр сэмпла.
        return (max(0, math.floor(lo - radius)),
                min(limit, math.ceil(hi + radius) + 1))

    def stroke_segment(start, end) -> None:
        x1, y1 = ox + start[0] * scale, oy + start[1] * scale
        x2, y2 = ox + end[0] * scale, oy + end[1] * scale
        x0, x_end = bounds(min(x1, x2), max(x1, x2), high_w)
        y0, y_end = bounds(min(y1, y2), max(y1, y2), high_h)
        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy
        inv_length = 1.0 / length_sq if length_sq else 0.0
        for yy in range(y0, y_end):
            py = yy + 0.5
            row = yy * high_w
            for xx in range(x0, x_end):
                index = row + xx
                if coverage[index]:
                    continue
                px = xx + 0.5
                t = ((px - x1) * dx + (py - y1) * dy) * inv_length
                if t <= 0.0:
                    dist_x, dist_y = px - x1, py - y1
                elif t >= 1.0:
                    dist_x, dist_y = px - x2, py - y2
                else:
                    dist_x = px - (x1 + t * dx)
                    dist_y = py - (y1 + t * dy)
                if dist_x * dist_x + dist_y * dist_y <= radius_sq:
                    coverage[index] = 1

    def stroke_circle(data) -> None:
        cx, cy, ring_radius = data
        cx, cy = ox + cx * scale, oy + cy * scale
        ring_radius *= scale
        outer = ring_radius + radius
        inner_sq = max(0.0, ring_radius - radius) ** 2
        outer_sq = outer * outer
        x0, x_end = bounds(cx - outer, cx + outer, high_w)
        y0, y_end = bounds(cy - outer, cy + outer, high_h)
        for yy in range(y0, y_end):
            dy = yy + 0.5 - cy
            dy_sq = dy * dy
            row = yy * high_w
            for xx in range(x0, x_end):
                index = row + xx
                if coverage[index]:
                    continue
                dx = xx + 0.5 - cx
                dist_sq = dx * dx + dy_sq
                if inner_sq <= dist_sq <= outer_sq:
                    coverage[index] = 1

    def stroke_rect(data) -> None:
        x, y, w, h, corner = data
        x1, y1 = ox + x * scale, oy + y * scale
        x2, y2 = x1 + w * scale, y1 + h * scale
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        corner *= scale
        inner_x = (x2 - x1) / 2 - corner
        inner_y = (y2 - y1) / 2 - corner
        outer_x = (x2 - x1) / 2 + radius
        outer_y = (y2 - y1) / 2 + radius
        x0, x_end = bounds(cx - outer_x, cx + outer_x, high_w)
        y0, y_end = bounds(cy - outer_y, cy + outer_y, high_h)
        outer_sq = (corner + radius) ** 2
        inner_sq = max(0.0, corner - radius) ** 2
        for yy in range(y0, y_end):
            qy = abs(yy + 0.5 - cy) - inner_y
            row = yy * high_w
            for xx in range(x0, x_end):
                index = row + xx
                if coverage[index]:
                    continue
                qx = abs(xx + 0.5 - cx) - inner_x
                if qx > 0.0 and qy > 0.0:
                    dist_sq = qx * qx + qy * qy
                    inside = inner_sq <= dist_sq <= outer_sq
                else:
                    # Signed distance до прямых сторон скруглённого rect.
                    distance = max(qx, qy) - corner
                    inside = abs(distance) <= radius
                if inside:
                    coverage[index] = 1

    for tag, data in shapes:
        if tag == 'line':
            stroke_segment((data[0], data[1]), (data[2], data[3]))
        elif tag == 'polyline':
            for start, end in zip(data, data[1:]):
                stroke_segment(start, end)
        elif tag == 'circle':
            stroke_circle(data)
        elif tag == 'rect':
            stroke_rect(data)

    # Все штрихи одного цвета: усреднять достаточно coverage, а RGB можно
    # оставить неизменным даже на полупрозрачной кромке (без тёмного ореола).
    sample_count = supersample * supersample
    alpha_lut = bytes((count * 255 + sample_count // 2) // sample_count
                      for count in range(sample_count + 1))
    alpha = bytearray(out_w * out_h)
    for yy in range(out_h):
        rows = [(yy * supersample + step) * high_w
                for step in range(supersample)]
        for xx in range(out_w):
            x0 = xx * supersample
            count = sum(sum(coverage[row + x0:row + x0 + supersample])
                        for row in rows)
            alpha[yy * out_w + xx] = alpha_lut[count]

    pixel_count = out_w * out_h
    rgba = bytearray(pixel_count * 4)
    for channel in range(3):
        rgba[channel::4] = bytes([color[channel]]) * pixel_count
    rgba[3::4] = alpha
    return pygame.image.frombytes(bytes(rgba), (out_w, out_h), 'RGBA')
