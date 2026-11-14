import os

from qgis.core import (
    QgsCoordinateTransformContext, QgsDefaultValue, QgsEditorWidgetSetup, QgsField,
    QgsProject, QgsVectorFileWriter, QgsVectorLayer,
)
from qgis.PyQt.QtWidgets import QAction, QFileDialog, QMessageBox

from .schema import LINE_FIELDS, POINT_FIELDS


def _memory_layer(geom, name, fields, crs):
    layer = QgsVectorLayer(f"{geom}?crs={crs.authid()}", name, "memory")
    layer.dataProvider().addAttributes([QgsField(n, t) for n, t, _ in fields])
    layer.updateFields()
    return layer


def _configure(layer, fields):
    for n, _, values in fields:
        idx = layer.fields().indexOf(n)
        if values:
            cfg = {"map": [{v: v} for v in values]}
            layer.setEditorWidgetSetup(idx, QgsEditorWidgetSetup("ValueMap", cfg))
    idx = layer.fields().indexOf("comprimento_m")
    if idx >= 0:
        layer.setDefaultValueDefinition(idx, QgsDefaultValue("round($length, 2)", True))


class IrrigisPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.actions = []

    def initGui(self):
        for text, slot in [
            ("Irrigis: criar camadas (linhas e pontos)", self.create_layers),
            ("Irrigis: desenhar linha", lambda: self.draw("linhas")),
            ("Irrigis: desenhar ponto", lambda: self.draw("pontos")),
        ]:
            act = QAction(text, self.iface.mainWindow())
            act.triggered.connect(slot)
            self.iface.addPluginToMenu("&Irrigis", act)
            self.iface.addToolBarIcon(act)
            self.actions.append(act)

    def unload(self):
        for act in self.actions:
            self.iface.removePluginMenu("&Irrigis", act)
            self.iface.removeToolBarIcon(act)
        self.actions = []

    def create_layers(self):
        path, _ = QFileDialog.getSaveFileName(
            self.iface.mainWindow(), "Salvar rede Irrigis", "", "GeoPackage (*.gpkg)")
        if not path:
            return
        if not path.endswith(".gpkg"):
            path += ".gpkg"
        crs = QgsProject.instance().crs()
        specs = [("LineString", "irrigis_linhas", LINE_FIELDS),
                 ("Point", "irrigis_pontos", POINT_FIELDS)]
        for i, (geom, name, fields) in enumerate(specs):
            mem = _memory_layer(geom, name, fields, crs)
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName = "GPKG"
            opts.layerName = name
            opts.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteFile if i == 0
                                         else QgsVectorFileWriter.CreateOrOverwriteLayer)
            res = QgsVectorFileWriter.writeAsVectorFormatV3(
                mem, path, QgsCoordinateTransformContext(), opts)
            if res[0] != QgsVectorFileWriter.NoError:
                QMessageBox.warning(self.iface.mainWindow(), "Irrigis", f"Erro ao gravar: {res[1]}")
                return
            layer = QgsVectorLayer(f"{path}|layername={name}", name, "ogr")
            _configure(layer, fields)
            QgsProject.instance().addMapLayer(layer)

    def _find(self, kind):
        found = QgsProject.instance().mapLayersByName(f"irrigis_{kind}")
        return found[0] if found else None

    def draw(self, kind):
        layer = self._find(kind)
        if layer is None:
            QMessageBox.information(self.iface.mainWindow(), "Irrigis",
                                    "Crie as camadas primeiro (Irrigis: criar camadas).")
            return
        self.iface.setActiveLayer(layer)
        if not layer.isEditable():
            layer.startEditing()
        self.iface.actionAddFeature().trigger()
