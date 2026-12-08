# -*- coding: utf-8 -*-
"""Curvas de nível do MDE, só dentro dos talhões (Joelmir, 08/12/2026).

Técnica genérica de SIG (GDAL ContourGenerate), sem cálculo hidráulico. As curvas são gravadas
na camada curvas_nivel do .gpkg do projeto, substituindo as anteriores.
"""
import os
import uuid

from osgeo import gdal, ogr
from qgis.core import (QgsCoordinateTransform, QgsFeature, QgsField, QgsFields, QgsGeometry, QgsLineSymbol,
                       QgsPalLayerSettings, QgsProject, QgsRendererCategory, QgsCategorizedSymbolRenderer,
                       QgsTextFormat, QgsVectorFileWriter, QgsVectorLayer, QgsVectorLayerSimpleLabeling,
                       QgsWkbTypes)
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QColor

TABELA = "curvas_nivel"
TITULO = "Curvas de nível"
MESTRA_A_CADA = 5   # uma curva mestra (mais grossa, com rótulo) a cada 5 curvas


def _uniao(talhoes):
    geoms = [f.geometry() for f in talhoes.getFeatures() if not f.geometry().isEmpty()]
    return QgsGeometry.unaryUnion(geoms) if geoms else None


def gerar(talhoes, mde, intervalo, caminho_gpkg):
    """Gera as curvas. Devolve dict com n, cota_min, cota_max, pixel e erro (texto ou None)."""
    out = {"n": 0, "cota_min": None, "cota_max": None, "pixel": None, "erro": None, "parcial": False}
    uniao = _uniao(talhoes)
    if uniao is None or uniao.isEmpty():
        out["erro"] = "Não há talhão desenhado."
        return out
    ctx = QgsProject.instance().transformContext()
    para_mde = QgsCoordinateTransform(talhoes.crs(), mde.crs(), ctx)
    para_talhao = QgsCoordinateTransform(mde.crs(), talhoes.crs(), ctx)

    fonte = gdal.Open(mde.source().split("|")[0])
    if fonte is None:
        out["erro"] = "Não consegui abrir o arquivo do MDE."
        return out
    gt = fonte.GetGeoTransform()
    pixel = abs(gt[1])
    out["pixel"] = pixel

    # recorte do MDE: retângulo dos talhões com margem de 3 pixels (as curvas passam da borda e
    # depois são cortadas exatamente no polígono)
    g = QgsGeometry(uniao)
    g.transform(para_mde)
    r = g.boundingBox()
    m = 3 * pixel
    # só a parte que o MDE cobre: fora dele o recorte viria com zeros e daria curvas falsas
    x0, x1 = gt[0], gt[0] + gt[1] * fonte.RasterXSize
    y0, y1 = gt[3] + gt[5] * fonte.RasterYSize, gt[3]
    xmin, xmax = max(min(x0, x1), r.xMinimum() - m), min(max(x0, x1), r.xMaximum() + m)
    ymin, ymax = max(min(y0, y1), r.yMinimum() - m), min(max(y0, y1), r.yMaximum() + m)
    if xmax - xmin < pixel or ymax - ymin < pixel:
        out["erro"] = "Os talhões estão fora da área do MDE."
        return out
    if (r.xMinimum() < min(x0, x1) or r.xMaximum() > max(x0, x1)
            or r.yMinimum() < min(y0, y1) or r.yMaximum() > max(y0, y1)):
        out["parcial"] = True
    tmp = f"/vsimem/irrigis_{uuid.uuid4().hex}.tif"
    rec = gdal.Translate(tmp, fonte, projWin=[xmin, ymax, xmax, ymin])
    if rec is None:
        out["erro"] = "Os talhões estão fora da área do MDE."
        return out
    banda = rec.GetRasterBand(1)
    nodata = banda.GetNoDataValue()
    try:
        mn, mx = banda.ComputeRasterMinMax(False)
    except RuntimeError:
        mn = mx = None
    out["cota_min"], out["cota_max"] = mn, mx

    drv = ogr.GetDriverByName("Memory")
    ds = drv.CreateDataSource("curvas")
    lyr = ds.CreateLayer("curvas", rec.GetSpatialRef(), ogr.wkbLineString)
    lyr.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    lyr.CreateField(ogr.FieldDefn("cota", ogr.OFTReal))
    gdal.ContourGenerate(banda, float(intervalo), 0.0, [], 1 if nodata is not None else 0,
                         nodata if nodata is not None else 0.0, lyr, 0, 1)

    campos = QgsFields()
    campos.append(QgsField("cota_m", QVariant.Double))
    campos.append(QgsField("mestra", QVariant.Int))
    feicoes = []
    for f in lyr:
        cota = f.GetField("cota")
        geo = QgsGeometry()
        geo.fromWkb(f.GetGeometryRef().ExportToWkb())
        geo.transform(para_talhao)
        geo = geo.smooth(2, 0.25)          # suaviza o "degrau" dos pixels
        geo = geo.intersection(uniao)
        if geo.isEmpty() or geo.type() != QgsWkbTypes.LineGeometry:
            continue
        nf = QgsFeature(campos)
        nf.setGeometry(geo)
        nf.setAttributes([cota, 1 if round(cota / intervalo) % MESTRA_A_CADA == 0 else 0])
        feicoes.append(nf)
    rec = None
    gdal.Unlink(tmp)

    mem = QgsVectorLayer(f"MultiLineString?crs={talhoes.crs().authid()}", TABELA, "memory")
    mem.dataProvider().addAttributes(campos.toList())
    mem.updateFields()
    for nf in feicoes:
        g2 = QgsGeometry(nf.geometry())
        g2.convertToMultiType()
        nf.setGeometry(g2)
    mem.dataProvider().addFeatures(feicoes)

    op = QgsVectorFileWriter.SaveVectorOptions()
    op.driverName = "GPKG"
    op.layerName = TABELA
    op.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if os.path.exists(caminho_gpkg)
                               else QgsVectorFileWriter.CreateOrOverwriteFile)
    res = QgsVectorFileWriter.writeAsVectorFormatV3(mem, caminho_gpkg, ctx, op)
    if res[0] != QgsVectorFileWriter.NoError:
        out["erro"] = "Não consegui gravar as curvas no .gpkg: " + str(res[1])
        return out
    out["n"] = len(feicoes)
    return out


def estilo(camada):
    fina = QgsLineSymbol.createSimple({"line_color": "#a1887f", "line_width": "0.2"})
    grossa = QgsLineSymbol.createSimple({"line_color": "#6d4c41", "line_width": "0.5"})
    camada.setRenderer(QgsCategorizedSymbolRenderer("mestra", [
        QgsRendererCategory(1, grossa, "Curva mestra"), QgsRendererCategory(0, fina, "Curva intermediária")]))
    rot = QgsPalLayerSettings()
    rot.fieldName = "CASE WHEN \"mestra\" = 1 THEN format_number(\"cota_m\", 0) || ' m' END"
    rot.isExpression = True
    rot.placement = QgsPalLayerSettings.Line
    fmt = QgsTextFormat()
    fmt.setSize(7)
    fmt.setColor(QColor("#4e342e"))
    rot.setFormat(fmt)
    camada.setLabeling(QgsVectorLayerSimpleLabeling(rot))
    camada.setLabelsEnabled(True)
    i = camada.fields().indexOf("cota_m")
    if i >= 0:
        camada.setFieldAlias(i, "Cota (m)")
    i = camada.fields().indexOf("mestra")
    if i >= 0:
        camada.setFieldAlias(i, "Curva mestra")


def carregar(caminho_gpkg):
    """Põe a camada no grupo IrriGIS (troca a antiga, se já estava aberta)."""
    proj = QgsProject.instance()
    for c in list(proj.mapLayers().values()):
        if isinstance(c, QgsVectorLayer) and c.source().replace("\\", "/").endswith(f"layername={TABELA}") \
                and c.source().split("|")[0] == caminho_gpkg:
            c.dataProvider().reloadData()
            c.reload()
            estilo(c)
            c.triggerRepaint()
            return c
    camada = QgsVectorLayer(f"{caminho_gpkg}|layername={TABELA}", TITULO, "ogr")
    if not camada.isValid():
        return None
    estilo(camada)
    raiz = proj.layerTreeRoot()
    grupo = raiz.findGroup("IrriGIS") or raiz.insertGroup(0, "IrriGIS")
    proj.addMapLayer(camada, False)
    grupo.addLayer(camada)   # por último no grupo: fica embaixo da rede
    return camada
