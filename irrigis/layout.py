"""Folha de plotagem em padrão ABNT (NBR 10068/10582): moldura 0,7 mm, margem esquerda 25 mm,
demais 10 mm, legenda/carimbo no canto inferior direito. Conferir com a norma e o orientador."""
from qgis.core import (
    QgsFillSymbol, QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap,
    QgsLayoutItemScaleBar, QgsLayoutItemShape, QgsLayoutPoint, QgsLayoutSize,
    QgsPrintLayout, QgsProject, QgsUnitTypes,
)
from qgis.PyQt.QtGui import QFont

MM = QgsUnitTypes.LayoutMillimeters
PAPERS = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420)}  # paisagem
CARIMBO_W, CARIMBO_H = 175, 40


def _place(item, x, y, w, h):
    item.attemptMove(QgsLayoutPoint(x, y, MM))
    item.attemptResize(QgsLayoutSize(w, h, MM))


def create_layout(iface, title, author, paper="A4"):
    project = QgsProject.instance()
    name = f"Irrigis - {title}"
    mgr = project.layoutManager()
    old = mgr.layoutByName(name)
    if old:
        mgr.removeLayout(old)
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    w, h = PAPERS[paper]
    layout.pageCollection().page(0).setPageSize(QgsLayoutSize(w, h, MM))

    fx, fy, fw, fh = 25, 10, w - 35, h - 20
    frame = QgsLayoutItemShape(layout)
    frame.setShapeType(QgsLayoutItemShape.Rectangle)
    frame.setSymbol(QgsFillSymbol.createSimple(
        {"color": "0,0,0,0", "outline_color": "0,0,0,255", "outline_width": "0.7"}))
    _place(frame, fx, fy, fw, fh)
    layout.addLayoutItem(frame)

    band = CARIMBO_H
    mapitem = QgsLayoutItemMap(layout)
    mapitem.setId("mapa")
    mapitem.setExtent(iface.mapCanvas().extent())
    mapitem.setFrameEnabled(True)
    _place(mapitem, fx, fy, fw, fh - band)
    layout.addLayoutItem(mapitem)

    legend = QgsLayoutItemLegend(layout)
    legend.setLinkedMap(mapitem)
    legend.setTitle("Legenda")
    _place(legend, fx + 2, fy + fh - band + 2, 60, band - 4)
    layout.addLayoutItem(legend)

    sb = QgsLayoutItemScaleBar(layout)
    sb.setLinkedMap(mapitem)
    sb.setStyle("Single Box")
    sb.setUnits(QgsUnitTypes.DistanceMeters)
    sb.setUnitLabel("m")
    sb.setNumberOfSegments(3)
    sb.applyDefaultSize()
    sb.attemptMove(QgsLayoutPoint(fx + 70, fy + fh - band + 10, MM))
    layout.addLayoutItem(sb)

    carimbo = QgsLayoutItemLabel(layout)
    carimbo.setText(
        f"TÍTULO: {title}\nAUTOR: {author}\n"
        "ESCALA: 1:[% round(map_get(item_variables('mapa'),'map_scale')) %]\n"
        f"DATA: [% format_date(now(),'dd/MM/yyyy') %]   FOLHA: {paper}")
    carimbo.setFont(QFont("Arial", 10))
    carimbo.setFrameEnabled(True)
    carimbo.setMarginX(2)
    carimbo.setMarginY(2)
    _place(carimbo, fx + fw - CARIMBO_W, fy + fh - band, CARIMBO_W, band)
    layout.addLayoutItem(carimbo)

    mgr.addLayout(layout)
    iface.openLayoutDesigner(layout)
    return layout
