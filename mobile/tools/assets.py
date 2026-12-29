"""Exporter le logo commun depuis le code Qt, sans ouvrir de fenêtre."""
import ast
import sys
from pathlib import Path
from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).resolve().parents[1]
tree = ast.parse((root.parent / 'art65.py').read_text(encoding="utf-8"))
logo = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
            and getattr(n.targets[0], 'id', '') == 'LOGO')
dest = root / 'public'
(dest / 'logo.svg').write_text(logo, encoding='utf8')
renderer = QSvgRenderer(QByteArray(logo.encode()))
assert renderer.isValid()
for size, file in [(180, 'apple'), (192, '192'), (512, '512')]:
    image = QImage(size, size, QImage.Format.Format_RGB32)
    image.fill(0x143a36)
    paint = QPainter(image)
    side = size * .89
    pad = (size-side)/2
    renderer.render(paint, QRectF(pad, pad, side, side))
    paint.end()
    assert image.save(str(dest / (file+'.png')))
