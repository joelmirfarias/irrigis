"""Exportação em CSV plano para cálculo em planilha. Nenhum cálculo hidráulico aqui:
apenas leitura de atributos, geometria (comprimento, coordenadas) e vínculo trecho-nó."""
import csv
import os

from .schema import LAYERS
from qgis.core import NULL, QgsDistanceArea, QgsProject, QgsSpatialIndex, QgsUnitTypes

TOL_M = 1.0  # distância máxima (m) para ligar a ponta de um trecho a um ponto


def _fmt(v):
    if v is None or v == NULL:
        return ""
    if isinstance(v, float):
        return repr(round(v, 4)).replace(".", ",")
    return str(v)


def _layer(name):
    found = QgsProject.instance().mapLayersByName(name)
    return found[0] if found else None


def _distance_area(layer):
    proj = QgsProject.instance()
    da = QgsDistanceArea()
    da.setSourceCrs(layer.crs(), proj.transformContext())
    da.setEllipsoid(proj.ellipsoid() or "WGS84")
    return da


def _length_m(da, geom):
    return da.convertLengthMeasurement(da.measureLength(geom), QgsUnitTypes.DistanceMeters)


def _ends(geom):
    parts = geom.asMultiPolyline() if geom.isMultipart() else [geom.asPolyline()]
    return parts[0][0], parts[-1][-1]


def _write(path, header, rows):
    # UTF-8 com BOM e ';' como separador, decimal com vírgula: abre direto no Excel pt-BR.
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(header)
        w.writerows(rows)


def export_all(folder):
    """Gera rede_trechos.csv, rede_nos.csv e plantio_linhas.csv. Retorna lista de arquivos."""
    lines, points, plantio = _layer(LAYERS["trechos"][1]), _layer(LAYERS["nos"][1]), _layer(LAYERS["plantio"][1])
    if lines is None or points is None:
        raise RuntimeError("Camadas Trechos e Nós não encontradas.")
    out = []

    idx = QgsSpatialIndex(points.getFeatures())
    by_id = {f.id(): f for f in points.getFeatures()}
    da_pts = _distance_area(points)

    def node(pt):
        for fid in idx.nearestNeighbor(pt, 1):
            f = by_id[fid]
            if _length_m(da_pts, _two_pt_line(pt, f.geometry().asPoint())) <= TOL_M:
                return f
        return None

    header = ["id_trecho", "tipo", "ref_tubo", "no_inicial", "no_final", "x_ini", "y_ini", "x_fim", "y_fim",
              "comprimento_m", "diametro_mm", "material", "vazao_lh",
              "cota_ini_m", "cota_fim_m", "observacao"]
    da = _distance_area(lines)
    rows = []
    for f in lines.getFeatures():
        g = f.geometry()
        a, b = _ends(g)
        na, nb = node(a), node(b)
        rows.append([
            _fmt(f["id_trecho"]), _fmt(f["tipo"]), _fmt(f["ref_tubo"]),
            _fmt(na["id_ponto"]) if na else "", _fmt(nb["id_ponto"]) if nb else "",
            _fmt(round(a.x(), 3)), _fmt(round(a.y(), 3)), _fmt(round(b.x(), 3)), _fmt(round(b.y(), 3)),
            _fmt(round(_length_m(da, g), 2)), _fmt(f["diametro_mm"]), _fmt(f["material"]),
            _fmt(f["vazao_lh"]),
            _fmt(na["cota_m"]) if na else "", _fmt(nb["cota_m"]) if nb else "",
            _fmt(f["observacao"]),
        ])
    p = os.path.join(folder, "rede_trechos.csv")
    _write(p, header, rows)
    out.append(p)

    header = ["id_ponto", "tipo_dispositivo", "x", "y", "diametro_mm", "vazao_lh", "cota_m", "observacao"]
    rows = []
    for f in points.getFeatures():
        pt = f.geometry().asPoint()
        rows.append([_fmt(f["id_ponto"]), _fmt(f["tipo_dispositivo"]), _fmt(round(pt.x(), 3)), _fmt(round(pt.y(), 3)),
                     _fmt(f["diametro_mm"]), _fmt(f["vazao_lh"]), _fmt(f["cota_m"]), _fmt(f["observacao"])])
    p = os.path.join(folder, "rede_nos.csv")
    _write(p, header, rows)
    out.append(p)

    if plantio is not None:
        da = _distance_area(plantio)
        header = ["id_linha", "ref_talhao", "cultura", "espac_plantas_m", "espac_linhas_m", "comprimento_m", "observacao"]
        rows = [[_fmt(f["id_linha"]), _fmt(f["ref_talhao"]), _fmt(f["cultura"]), _fmt(f["espac_plantas_m"]),
                 _fmt(f["espac_linhas_m"]), _fmt(round(_length_m(da, f.geometry()), 2)),
                 _fmt(f["observacao"])] for f in plantio.getFeatures()]
        p = os.path.join(folder, "plantio_linhas.csv")
        _write(p, header, rows)
        out.append(p)
    return out


def _two_pt_line(a, b):
    from qgis.core import QgsGeometry
    return QgsGeometry.fromPolylineXY([a, b])
