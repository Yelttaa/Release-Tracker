"""Icônes vectorielles et composants communs de Release Tracker."""
from functools import lru_cache
from PySide6.QtCore import Qt, QPointF, QSize, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QColor, QPainter, QPen, QLinearGradient, QPainterPath, QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QStyle, QStyleOptionSpinBox,
    QDialog, QToolTip, QCheckBox, QComboBox, QGraphicsDropShadowEffect, QSizePolicy, QStyleFactory, QStyledItemDelegate)

INK="#edf2f8"
DIM="#98a6ba"
CARD="#161b22"
BG="#0d1117"
COLORS={"green":"#64e4c1","orange":"#f5b761","blue":"#78b6ff","purple":"#bb9aff","red":"#ff858d","gray":"#9dacc1"}
paths={
"home":"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
"repos":"M4 19V5q0-2 2-2h14v14H6a2 2 0 0 0 0 4h14v-4 M9 3v7l2-1 2 1V3",
"update":"M20 10a8 8 0 0 0-14-3L3 10m0-5v5h5 M4 14a8 8 0 0 0 14 3l3-3m0 5v-5h-5",
"down":"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
"bell":"M5 10a7 7 0 0 1 14 0q0 5 2 7H3q2-2 2-7M10 20q2 2 4 0",
"time":"M4 6a9 9 0 1 1-1 9m1-13v5h5 M12 7v5l4 2",
"box":"M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10M8 4l9 5",
"stats":"M3 21h18M5 16v-6m7 6V3m7 13v-9",
"settings":"M9 4l1-2h4l1 2 2 1 2-.3 2 3.5-1.6 2v3.6l1.6 2-2 3.5-2-.3-2 1-1 2h-4l-1-2-2-1-2 .3-2-3.5 1.6-2v-3.6L3 8.2l2-3.5 2 .3z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
"star":"M12 2l3 6.4 7 1-5 4.9 1.2 7-6.2-3.4-6.2 3.4 1.2-7-5-4.9 7-1z",
"menu":"M3 5h18M3 12h13M3 19h18",
"plus":"M12 5v14M5 12h14",
"right":"M9 5l7 7-7 7",
"left":"M15 5l-7 7 7 7",
"close":"M5 5l14 14M5 19 19 5",
"pause":"M8 5v14m8 0V5",
"play":"M6 4l14 8-14 8z",
"folder":"M3 6a2 2 0 0 1 2-2h5l2 3h8q1 0 1 2v9q0 2-2 2H5q-2 0-2-2z M3 10h18",
"clock":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l4 2",
"check":"M5 12l5 5L20 6",
"ok":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6",
"alert":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v6m0 3v.2",
"open":"M14 4h6v6m0-6-10 10M10 5H5q-1 0-1 1v13q0 1 1 1h13q1 0 1-1v-5",
"find":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
"power":"M12 3v9M6 6a9 9 0 1 0 12 0",
"shield":"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5",
"pulse":"M2 12h5l3-8 4 16 3-8h5",
"copy":"M8 8h13v13H8z M4 15H3V3h12v1",
"device":"M3 5h18v12H3z M12 17v4 M7 21h10",
"tag":"M3 3h9l10 10-9 9L3 12z M8 8h.1",
"dot":"M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
}
LOGO="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
<defs><linearGradient id="a" x2="1" y2="1"><stop stop-color="#98ffda"/><stop offset="1" stop-color="#26bba9"/></linearGradient></defs>
<rect width="48" height="48" rx="14" fill="#143a36"/>
<path d="M37 18a14.5 14.5 0 1 0 0 13" fill="none" stroke="url(#a)" stroke-width="4.3" stroke-linecap="round"/>
<path d="m23 7 9 9-9 8V7Z" fill="#8df3d3" transform="translate(9 -1) rotate(26 28 16)"/>
<path d="m17 25 6 6 12-14" fill="none" stroke="#adffe4" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/></svg>"""


@lru_cache(maxsize=256)
def icon(key,color=DIM,filled=False):
    svg=LOGO if key=="logo" else (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{paths[key]}" '
        f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" fill="{color if filled else "none"}"/></svg>')
    renderer=QSvgRenderer(QByteArray(svg.encode()))
    result=QIcon()
    for size in ([16,20,24,32,40,48,64,96,192,256] if key=="logo" else [20,32,48,72]):
        pix=QPixmap(size,size)
        pix.fill(Qt.transparent)
        p=QPainter(pix)
        renderer.render(p)
        p.end()
        result.addPixmap(pix)
    return result


def line(horizontal=False,gap=10,pad=0):
    w=QWidget()
    layout=(QHBoxLayout if horizontal else QVBoxLayout)(w)
    layout.setSpacing(gap)
    layout.setContentsMargins(*((pad,)*4 if isinstance(pad,int) else pad))
    return w,layout


def text(value,size=13,color=INK,bold=False,*,wrap=False,elide=False):
    w=ElidedLabel(value) if elide else QLabel(str(value))
    if wrap:w.setWordWrap(True)
    w.setTextFormat(Qt.PlainText)
    w.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{600 if bold else 400};background:transparent;")
    return w


class ElidedLabel(QLabel):
    """Keep long identifiers available without widening nearby controls."""
    def __init__(self,value):
        super().__init__()
        self.full=str(value)
        self.setText(self.full)
        self.setToolTip(self.full)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.setText(self.fontMetrics().elidedText(self.full,Qt.ElideRight,self.contentsRect().width()))


def set_avatar(label,source):
    """Clip both cached and asynchronously loaded portraits at screen resolution."""
    dpr=label.devicePixelRatioF()
    side=round(label.width()*dpr)
    image=source.scaled(side,side,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
    image.setDevicePixelRatio(1)
    result=QPixmap(side,side)
    result.fill(Qt.transparent)
    mask=QPainterPath()
    radius=side*.22
    mask.addRoundedRect(0,0,side,side,radius,radius)
    with QPainter(result) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setClipPath(mask)
        painter.drawPixmap((side-image.width())//2,(side-image.height())//2,image)
    result.setDevicePixelRatio(dpr)
    label.setStyleSheet("background:transparent")
    label.setPixmap(result)


def glyph(key,color=DIM,size=18,filled=False):
    w=QLabel()
    w.setFixedSize(size,size)
    w.setPixmap(icon(key,color,filled).pixmap(QSize(size,size),w.devicePixelRatioF()))
    return w


def badge(title,color):
    w=text(title)
    w.setStyleSheet(f"font-size:12px;font-weight:600;color:{color};background:{color.replace('#','#19')};border-radius:10px;padding:3px 9px")
    w.setAlignment(Qt.AlignCenter)
    w.setFixedHeight(24)
    w.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Fixed)
    return w


def button(title,fn,key=None,kind="",color=INK):
    b=QPushButton(title)
    b.setObjectName(kind)
    if key:
        b.setIcon(icon(key,BG if kind=="main" else color))
        b.setIconSize(QSize(17,17))
    if not title:
        b.setFixedSize(34,34)
        b.setStyleSheet("padding:0;text-align:center;min-height:32px")
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False:fn())
    return b


def choose_item(parent,title,prompt,items,current=0,editable=False):
    """Use the same chevron and popup in dialogs and on the main pages."""
    dialog=QDialog(parent)
    dialog.setWindowTitle(title)
    layout=QVBoxLayout(dialog)
    layout.setContentsMargins(18,16,18,16)
    layout.setSpacing(12)
    label=QLabel(prompt)
    label.setWordWrap(True)
    layout.addWidget(label)
    field=ComboBox()
    field.setAccessibleName(prompt)
    field.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    field.setEditable(editable)
    field.setInsertPolicy(QComboBox.NoInsert)
    field.addItems(items)
    field.setCurrentIndex(current)
    if editable:
        field.lineEdit().selectAll()
    layout.addWidget(field)
    buttons=QHBoxLayout()
    buttons.addStretch()
    buttons.addWidget(button("Annuler",dialog.reject))
    confirm=button("Confirmer",dialog.accept,"check","main")
    confirm.setDefault(True)
    buttons.addWidget(confirm)
    layout.addLayout(buttons)
    dialog.resize(min(460,parent.screen().availableGeometry().width()-36),dialog.sizeHint().height())
    field.setFocus()
    try:
        accepted=dialog.exec()==QDialog.Accepted
        return field.currentText(),accepted
    finally:
        dialog.deleteLater()


class NumberField(QSpinBox):
    """Keep the spin box’s native input and draw symbols in its actual hit areas."""
    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setProperty("rtSteps",True)

    def stepBy(self,steps):
        super().stepBy(steps)
        # Qt selects the number after stepping. Keep selection for explicit editing only.
        self.lineEdit().deselect()

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        # A mouse step is complete. Only the editable centre needs a caret.
        if event.button()==Qt.LeftButton:
            option=QStyleOptionSpinBox()
            self.initStyleOption(option)
            hit=self.style().hitTestComplexControl(QStyle.CC_SpinBox,option,event.position().toPoint(),self)
            if hit in (QStyle.SC_SpinBoxDown,QStyle.SC_SpinBoxUp):
                self.clearFocus()

    def paintEvent(self,event):
        super().paintEvent(event)
        option=QStyleOptionSpinBox()
        self.initStyleOption(option)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            for up,control,flag in (
                (False,QStyle.SC_SpinBoxDown,self.StepEnabledFlag.StepDownEnabled),
                (True,QStyle.SC_SpinBoxUp,self.StepEnabledFlag.StepUpEnabled),
            ):
                rect=self.style().subControlRect(QStyle.CC_SpinBox,option,control,self)
                center=QPointF(rect.center())+QPointF(.5,.5)
                enabled=self.isEnabled() and bool(option.stepEnabled & flag)
                painter.setPen(QPen(QColor(INK if enabled else "#667587"),1.65,
                                    Qt.SolidLine,Qt.RoundCap))
                painter.drawLine(center-QPointF(5,0),center+QPointF(5,0))
                if up:painter.drawLine(center-QPointF(0,5),center+QPointF(0,5))


class ComboItem(QStyledItemDelegate):
    def sizeHint(self,option,index):
        size=super().sizeHint(option,index)
        size.setHeight(max(size.height(),30))
        return size


class ComboBox(QComboBox):
    """Draw the arrow in logical pixels, independent of the Windows theme."""
    def __init__(self):
        super().__init__()
        self.setProperty("rtChevron",True)
        self.currentTextChanged.connect(self.setToolTip)
        # Avoid the system accent marker inside an otherwise themed popup.
        view=self.view()
        style=QStyleFactory.create("Fusion")
        style.setParent(view)
        view.setStyle(style)
        self.setItemDelegate(ComboItem(self))

    def paintEvent(self,event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(INK if self.isEnabled() else DIM),1.5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            x,y=self.width()-16,self.height()/2
            path=QPainterPath(QPointF(x-4,y-2))
            path.lineTo(x,y+2)
            path.lineTo(x+4,y-2)
            painter.drawPath(path)


class Card(QFrame):
    def __init__(self,fn=None,pad=18,gap=10):
        super().__init__()
        self.setObjectName("card" if not fn else "click")
        self.col=QVBoxLayout(self)
        self.col.setContentsMargins(pad,pad,pad,pad)
        self.col.setSpacing(gap)
        self.fn=fn
        if fn:self.setCursor(Qt.PointingHandCursor)
        effect=QGraphicsDropShadowEffect(self)
        effect.setOffset(0,3)
        effect.setColor(QColor(0,0,0,38))
        effect.setBlurRadius(10)
        self.setGraphicsEffect(effect)

    def mouseReleaseEvent(self,e):
        if self.fn and e.button()==Qt.LeftButton and self.rect().contains(e.pos()):
            self.fn()
        else:super().mouseReleaseEvent(e)


class Switch(QCheckBox):
    def __init__(self,value,fn,accent):
        super().__init__()
        self.setChecked(value)
        self.setFixedSize(40,24)
        self.setCursor(Qt.PointingHandCursor)
        self.accent=accent
        self.toggled.connect(fn)

    def hitButton(self,p):
        return self.rect().contains(p)

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():p.setOpacity(.55)
        p.setPen(QPen(QColor(INK),1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(self.accent if self.isChecked() else "#424e60"))
        p.drawRoundedRect(1,2,38,21,10,10)
        p.setBrush(QColor(BG if self.isChecked() else INK))
        p.drawEllipse(21 if self.isChecked() else 4,5,15,15)
        p.end()


class Trend(QWidget):
    def __init__(self,data,accent):
        super().__init__()
        self.data=data
        self.accent=accent
        self.setMinimumHeight(138)
        self.setMouseTracking(True)
        self.hover=-1

    def mouseMoveEvent(self,e):
        self.hover=max(0,min(len(self.data)-1,round((e.position().x()-30)*(len(self.data)-1)/(self.width()-52))))
        sample=self.data[self.hover]
        value=sample.publications
        details="Aucun contrôle réussi" if value is None else f"{value} publication{'s' if value>1 else ''}"
        if sample.measured and sample.measured<sample.active:
            details+=f"   ·   {sample.measured}/{sample.active} dépôts mesurés"
        QToolTip.showText(e.globalPosition().toPoint(),sample.day.strftime("%d/%m")+"   ·   "+details,self)
        self.update()

    def leaveEvent(self,e):
        self.hover=-1
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Segoe UI",8))
        data=self.data
        mx=max([4]+[d.publications for d in data if d.publications is not None])
        mx=((mx+3)//4)*4
        bottom=self.height()-26
        for n in range(5):
            y=int(bottom-(bottom-10)*n/4)
            p.setPen(QColor("#29323f"))
            p.drawLine(30,y,self.width()-20,y)
            p.setPen(QColor(DIM))
            p.drawText(2,y+4,str(mx*n//4))
        points=[]
        for i,sample in enumerate(data):
            day,value=sample.day,sample.publications
            x=30+(self.width()-52)*i/(len(data)-1)
            if len(data)==7 or i%5==0 or i==len(data)-1:
                p.setPen(QColor(DIM))
                p.drawText(int(x)-14,bottom+21,day.strftime("%d/%m"))
            if value is None:
                points.append(None)
            else:points.append(QPointF(x,bottom-(bottom-10)*value/mx))
        grad=QLinearGradient(0,0,0,bottom)
        grad.setColorAt(0,QColor("#60"+self.accent[1:]))
        grad.setColorAt(1,QColor("#02"+self.accent[1:]))
        for i,q in enumerate(points):
            if q is None:continue
            if i and points[i-1] is not None:
                a=points[i-1]
                curve=QPainterPath(a)
                mid=(a.x()+q.x())/2
                curve.cubicTo(mid,a.y(),mid,q.y(),q.x(),q.y())
                p.setPen(QPen(QColor(self.accent),2.6))
                p.drawPath(curve)
                curve.lineTo(q.x(),bottom)
                curve.lineTo(a.x(),bottom)
                p.fillPath(curve,grad)
        for i,q in enumerate(points):
            if q is None:continue
            # Sur 30 jours un point isolé n'a aucune courbe pour le rendre visible.
            if i!=self.hover and len(points)>7 and (
                    (i>0 and points[i-1] is not None) or (i+1<len(points) and points[i+1] is not None)):
                continue
            p.setPen(QPen(QColor(self.accent),2))
            p.setBrush(QColor(INK if i==self.hover else CARD))
            r=5 if i==self.hover else 3.5
            p.drawEllipse(q,r,r)
        if all(v is None for v in points):
            p.setPen(QColor(DIM))
            p.drawText(self.rect(),Qt.AlignCenter,"Données insuffisantes")
        p.end()


def theme(accent):
    return """
* {font-family:'Segoe UI Variable Text','Segoe UI';font-size:13px;color:#e8eef6;outline:none}
QMainWindow,QDialog,QMessageBox {background:#0d1117}
QWidget#sidebar {background:#10151d;border-right:1px solid #222b38}
QFrame#card,QFrame#click {background:#161b22;border:1px solid #27313d;border-radius:15px}
QFrame#click:hover {background:#19232c;border-color:#457868}
QScrollArea, QScrollArea > QWidget > QWidget {background:transparent;border:none}
QPushButton,QToolButton,QComboBox,QSpinBox,QLineEdit,QPlainTextEdit,QTextBrowser,QDateEdit,QDoubleSpinBox {
background:#1b222d;border:1px solid #313d4d;border-radius:8px;padding:7px 11px;min-height:18px}
QComboBox {padding-right:10px}
QComboBox[rtChevron="true"]::drop-down {width:24px;border:0;background:transparent}
QLineEdit,QComboBox QLineEdit {selection-background-color:ACCENT;selection-color:#0d1117}
QComboBox[rtChevron="true"]::down-arrow {image:none;width:0;height:0}
QComboBox QLineEdit,QLineEdit QToolButton {background:transparent;padding:0;border:0}
QLineEdit QToolButton {min-height:22px}
QComboBox QAbstractItemView {padding:4px;border-radius:6px}
QComboBox QAbstractItemView::item {padding:0 6px;border-radius:5px}
QComboBox QAbstractItemView::item:selected {color:ACCENT;background:TINT}
QSpinBox[rtSteps="true"] {min-width:56px;padding:7px 5px;selection-background-color:ACCENT;selection-color:#0d1117}
QSpinBox[rtSteps="true"] QLineEdit {border:0;background:transparent;padding:0}
QSpinBox[rtSteps="true"]::up-button,QSpinBox[rtSteps="true"]::down-button {
subcontrol-origin:border;width:32px;height:30px;border:0;border-radius:6px;background:transparent}
QSpinBox[rtSteps="true"]::up-button {subcontrol-position:center right;right:3px}
QSpinBox[rtSteps="true"]::down-button {subcontrol-position:center left;left:3px}
QSpinBox[rtSteps="true"]::up-arrow,QSpinBox[rtSteps="true"]::down-arrow {image:none;width:0;height:0}
QSpinBox[rtSteps="true"]::up-button:hover,QSpinBox[rtSteps="true"]::down-button:hover {background:TINT}
QSpinBox[rtSteps="true"]::up-button:pressed,QSpinBox[rtSteps="true"]::down-button:pressed {background:#334653}
QSpinBox[rtSteps="true"]::up-button:off,QSpinBox[rtSteps="true"]::down-button:off {background:transparent}
QPushButton {font-weight:550}
QPushButton:hover,QToolButton:hover,QComboBox:hover {background:#273443;border-color:#405368}
QPushButton:disabled {color:#738196}
QPushButton#main {background:ACCENT;color:#0d1717;border-color:ACCENT;font-weight:650;padding:8px 14px}
QPushButton#main:hover {background:#e2fff7}
QPushButton#nav,QPushButton#navOn {text-align:left;padding:10px 12px;border:0;border-radius:8px;font-size:14px;color:#acb8ca;background:transparent}
QPushButton#nav:hover,QPushButton#quiet:hover {background:#222e39;color:#fff}
QPushButton#navOn {color:ACCENT;background:TINT;font-weight:600;border-left:3px solid ACCENT;padding-left:9px}
QPushButton#quiet {background:transparent;border:0;color:#a6b6c9}
QPushButton#active {background:TINT;border-color:transparent;color:ACCENT}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus,QPushButton:focus {border:1px solid ACCENT}
QAbstractItemView,QMenu {background:#171d26;selection-background-color:#253b42;selection-color:#edf6fb;border:1px solid #2b3645;border-radius:9px}
QMenu {padding:6px}
QMenu::item {padding:7px 22px 7px 12px}
QMenu::item:selected {background:#30404c;border-radius:5px}
QMenu::separator {height:1px;background:#303a45;margin:4px}
QTableWidget {background:#161b22;selection-background-color:transparent;selection-color:#edf2f8}
QTableWidget::item {border:0;border-bottom:1px solid #242b34;padding:0 7px;background:transparent}
QTableWidget::item:selected {background:rgba(100,228,193,14)}
QTableWidget QHeaderView::section {color:#a7b5c8;background:#1a222e;font-weight:600;border:0;border-bottom:1px solid #2a333f;padding:10px 8px}
QTableWidget QHeaderView {background:transparent;border:0}
QProgressBar {background:#293443;border:0;border-radius:4px;max-height:8px}
QProgressBar::chunk {background:ACCENT;border-radius:4px}
QScrollBar:vertical,QScrollBar:horizontal {background:transparent;border:0;width:9px;height:9px}
QScrollBar::handle {background:#344051;border-radius:4px;min-height:28px;min-width:28px}
QScrollBar::handle:hover {background:#52617a}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
QToolTip {color:#eff5fc;background:#202936;border:1px solid #425569;padding:5px}
QTabWidget::pane {border:0}
QTabBar::tab {padding:10px 14px;background:transparent;color:#9eafbf}
QTabBar::tab:selected {border-bottom:2px solid ACCENT;color:ACCENT}
""".replace("ACCENT",accent).replace("TINT","#1d"+accent[1:])
