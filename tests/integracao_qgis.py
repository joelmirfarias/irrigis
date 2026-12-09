import os, sys, shutil
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMessageBox
app = QgsApplication([], True); app.initQgis()
from osgeo import gdal, osr
import numpy as np

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_saida"); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
# MDE: cota = 100 - x/50 (cai 1 m a cada 50 m)
ds = gdal.GetDriverByName("GTiff").Create(f"{out}/mde.tif", 40, 40, 1, gdal.GDT_Float32)
ds.SetGeoTransform((-50, 10, 0, 300, 0, -10))
s = osr.SpatialReference(); s.ImportFromEPSG(31985); ds.SetProjection(s.ExportToWkt())
xs = -50 + 10*np.arange(40) + 5
ds.GetRasterBand(1).WriteArray(np.tile(100 - xs/50, (40, 1)).astype("float32")); ds = None
mde = QgsRasterLayer(f"{out}/mde.tif", "MDE"); QgsProject.instance().addMapLayer(mde)
QgsProject.instance().setCrs(QgsCoordinateReferenceSystem("EPSG:31985"))

from irrigis import camadas, plugin
gp = f"{out}/rede.gpkg"
assert camadas.criar_geopackage(gp, QgsCoordinateReferenceSystem("EPSG:31985")) is None
c, err = camadas.carregar(gp); assert err is None, err

def add(l, geom, **at):
    f = QgsFeature(l.fields()); f.setGeometry(geom)
    for k, v in at.items(): f[k] = v
    assert l.dataProvider().addFeatures([f])[0]
P = lambda x, y: QgsPointXY(x, y)
add(c["nos"], QgsGeometry.fromPointXY(P(0, 0)), id="E0000001", tipo="Captação")
add(c["nos"], QgsGeometry.fromPointXY(P(50, 0)), id="D1", tipo="Válvula de setor", cota_m=99.5, cota_origem="Digitada")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(0, 0), P(50, 0)]), id="T1", rede="Adutora", material="PVC", diametro_mm=75.0, pn="PN40")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(130, 0), P(90, 0), P(50.2, 0)]), id="T2", rede="Adutora", material="PVC", diametro_mm=75.0)
add(c["trechos"], QgsGeometry.fromPolylineXY([P(50, 0), P(50, 30)]), rede="Derivação")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(130, 0), P(130, 30)]), rede="Derivação")
add(c["setores"], QgsGeometry.fromMultiPolygonXY([[[P(40, 10), P(60, 10), P(60, 40), P(40, 40), P(40, 10)]]]), num_setor=1)
add(c["setores"], QgsGeometry.fromMultiPolygonXY([[[P(120, 10), P(140, 10), P(140, 40), P(120, 40), P(120, 10)]]]), num_setor=2)

add(c["talhoes"], QgsGeometry.fromMultiPolygonXY([[[P(30, 5), P(150, 5), P(150, 50), P(30, 50), P(30, 5)]]]), id="TL1", cultura="Café", espac_linhas_m=3.5)
add(c["plantio"], QgsGeometry.fromPolylineXY([P(35, 20), P(145, 20)]), id="L1")
# projeto da 0.8: emissor no talhão. Ao abrir, os dados vão para o setor que está dentro dele
from qgis.PyQt.QtCore import QVariant
lt = c["talhoes"]
lt.dataProvider().addAttributes([QgsField("espac_emissores_m", QVariant.Double), QgsField("pressao_servico_mca", QVariant.Double)])
lt.updateFields()
f = next(lt.getFeatures()); lt.dataProvider().changeAttributeValues({f.id(): {lt.fields().indexOf("espac_emissores_m"): 0.5, lt.fields().indexOf("pressao_servico_mca"): 10.0}})
print("setores com emissor copiado do talhão:", plugin.emissor_para_setor(c["setores"], lt))
st = {f["num_setor"]: (f["espac_emissores_m"], f["pressao_mca"]) for f in c["setores"].getFeatures()}
assert st == {1: (0.5, 10.0), 2: (0.5, 10.0)}, st
assert plugin.emissor_para_setor(c["setores"], lt) == 0   # setor já preenchido não é tocado
# formulários: cota começa no MDE; listas com dica; nível da água só na captação; sem Diâmetro no nó
from qgis.core import QgsVectorLayerUtils
ln = c["nos"]
nn = QgsVectorLayerUtils.createFeature(ln, QgsGeometry.fromPointXY(P(1, 1)), {}, ln.createExpressionContext())
assert nn["cota_origem"] == "MDE", nn["cota_origem"]
assert ln.fields().indexOf("diametro_mm") < 0
mapa = ln.editorWidgetSetup(ln.fields().indexOf("tipo")).config()["map"]
assert list(mapa[0].keys()) == ["Selecione o tipo"], mapa[0]
assert ln.editFormConfig().reuseLastValue(ln.fields().indexOf("tipo"))
caixas = [e for e in ln.editFormConfig().invisibleRootContainer().children() if e.name() == "Captação"]
assert caixas and "Captação" in caixas[0].visibilityExpression().data().expression()
assert ln.editorWidgetSetup(ln.fields().indexOf("cota_m")).config()["Precision"] == 3
# setor: "autocompensante" só para gotejador; faixa e pressão de operação só se for autocompensante
ls_ = c["setores"]
cx = {e.name(): e for e in ls_.editFormConfig().invisibleRootContainer().children()}
assert "Gotejador" in cx["Gotejador"].visibilityExpression().data().expression()
auto = cx["Autocompensante"]
assert [f.name() for f in auto.children()] == ["pressao_min_mca", "pressao_max_mca"]
assert "'Sim'" in auto.visibilityExpression().data().expression()
# rótulo do setor (número, laranja translúcido) e derivação fora do setor em vermelho tracejado
assert ls_.labelsEnabled() and ls_.labeling().settings().fieldName == "num_setor"
assert ls_.labeling().settings().format().color().name() == "#ff8f00"
fora = [k for k in c["trechos"].renderer().categories() if k.value() == camadas.FORA_DO_SETOR][0]
assert fora.symbol().symbolLayer(0).properties()["line_style"] == "dash"
adu = [k for k in c["trechos"].renderer().categories() if k.value() == "Adutora"][0]
assert adu.symbol().symbolLayer(0).properties()["line_style"] == "solid"
# projeto antigo: derivação fora do setor em vermelho contínuo e setor sem rótulo -> atualiza
from qgis.core import QgsLineSymbol
r_velho = c["trechos"].renderer().clone()
for i_, k in enumerate(r_velho.categories()):
    if k.value() == camadas.FORA_DO_SETOR:
        r_velho.updateCategorySymbol(i_, QgsLineSymbol.createSimple({"line_color": "#d50000", "line_width": "1.0"}))
c["trechos"].setRenderer(r_velho)
ls_.setLabelsEnabled(False)
assert camadas.estilo_em_dia(c["trechos"], "trechos") and camadas.estilo_em_dia(ls_, "setores")
assert ls_.labelsEnabled()
fora = [k for k in c["trechos"].renderer().categories() if k.value() == camadas.FORA_DO_SETOR][0]
assert fora.symbol().symbolLayer(0).properties()["line_style"] == "dash"
assert not camadas.estilo_em_dia(c["trechos"], "trechos") and not camadas.estilo_em_dia(ls_, "setores")

class Bar:
    def pushMessage(self, *a, **k): print("MSG:", a[1])
class Canvas:
    def extent(self): return QgsRectangle(-10, -10, 160, 60)
class Iface:
    def mainWindow(self): return None
    def mapCanvas(self): return Canvas()
    def openLayoutDesigner(self, l): print("FOLHA:", l.name(), len(l.items()), "itens")
    def messageBar(self): return Bar()
pl = plugin.IrriGIS(Iface())
pl._pedir_opcoes = lambda: (0.5, mde)
QMessageBox.exec_ = lambda self: print("CAIXA:", self.text(), "\n", self.detailedText())
QMessageBox.warning = staticmethod(lambda *a: print("AVISO:", a[2]))
QMessageBox.information = staticmethod(lambda *a: print("INFO:", a[2]))
QMessageBox.critical = staticmethod(lambda *a: print("ERRO:", a[2]))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
pl.ligar_rede()
from qgis.PyQt.QtWidgets import QFileDialog
QFileDialog.getExistingDirectory = staticmethod(lambda *a: out)
pl.exportar_csv()
sc0 = open(f"{out}/irrigis_setores.csv", encoding="utf-8-sig").read().splitlines()
assert sc0[1].endswith(";D1;T1") and sc0[2].endswith(";T2 T1"), sc0
for n in ("trechos", "nos", "setores", "talhoes", "plantio"):
    print(open(f"{out}/irrigis_{n}.csv", encoding="utf-8-sig").read())
# reabrir o gpkg sem o projeto: formulário/estilo voltam?
l2 = QgsVectorLayer(f"{gp}|layername=trechos", "x", "ogr")
print("alias reaberto:", l2.attributeAlias(l2.fields().indexOf("comprimento_m")))
pl.ligar_rede(); print("nós após 2ª ligação:", c["nos"].featureCount())
# gerar laterais a partir das linhas de plantio (a linha L1 está a 20 m das derivações: dist. máxima 30 m)
pl._pedir_laterais = lambda: (30.0, 0.5)
n0 = c["trechos"].featureCount(); pl.gerar_laterais(); c["trechos"].reload()
print("trechos antes/depois de gerar laterais:", n0, c["trechos"].featureCount())
# 2 laterais (a linha cruza a derivação) + 1 pedaço novo da derivação dividida
assert c["trechos"].featureCount() == n0 + 3, "Gerar laterais não gravou as laterais e a divisão"
n1 = c["trechos"].featureCount()
pl.gerar_laterais(); c["trechos"].reload()
print("trechos após repetir (não deve criar laterais de novo):", c["trechos"].featureCount())
assert c["trechos"].featureCount() == n1
# linha de plantio não tem mais cultura nem espaçamentos: vêm do talhão no CSV
linha = open(f"{out}/irrigis_plantio.csv", encoding="utf-8-sig").read().splitlines()[1]
assert linha.startswith("L1;TL1;Café;3,5;"), linha
# talhão automático: linha desenhada sobre um talhão pega o id dele pelo valor padrão
lp = c["plantio"]
nf = QgsVectorLayerUtils.createFeature(lp, QgsGeometry.fromPolylineXY([P(40, 40), P(140, 40)]), {}, lp.createExpressionContext())
print("talhão automático:", nf["talhao"])
assert nf["talhao"] == "TL1", nf["talhao"]
# talhão desenhado DEPOIS da linha: Atualizar projeto preenche
add(c["plantio"], QgsGeometry.fromPolylineXY([P(300, 20), P(400, 20)]), id="L2")
add(c["talhoes"], QgsGeometry.fromMultiPolygonXY([[[P(290, 5), P(410, 5), P(410, 50), P(290, 50), P(290, 5)]]]), id="TL2")
pl.atualizar_projeto()
tal = {f["id"]: f["talhao"] for f in c["plantio"].getFeatures()}
print("talhões após atualizar:", tal)
assert tal.get("L2") == "TL2" and tal.get("L1") == "TL1", tal
# lateral desenhada à mão encostando no meio de uma derivação: a derivação fica inteira (Joelmir, 08/12/2026)
add(c["trechos"], QgsGeometry.fromPolylineXY([P(500, 0), P(600, 0)]), id="D9", rede="Derivação")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(550, 0.2), P(550, 40)]), id="L9", rede="Linha lateral")
n2 = c["trechos"].featureCount(); pl.atualizar_projeto()
print("trechos antes/depois de conectar a lateral L9:", n2, c["trechos"].featureCount())
assert c["trechos"].featureCount() == n2
assert [f.geometry().length() for f in c["trechos"].getFeatures() if f["id"] == "D9"] == [100.0]
# limpeza de nós: principal cortada por um nó gerado (sobra de lateral apagada) volta a ser um trecho só;
# nó gerado solto é apagado (o teste responde Sim); nó desenhado solto só recebe aviso
add(c["trechos"], QgsGeometry.fromPolylineXY([P(0, -100), P(50, -100)]), id="PA", rede="Principal", material="PVC", diametro_mm=75.0)
add(c["trechos"], QgsGeometry.fromPolylineXY([P(50, -100), P(120, -100)]), id="PB", rede="Principal", material="PVC", diametro_mm=75.0)
add(c["nos"], QgsGeometry.fromPointXY(P(50, -100)), id="NX", tipo="Passagem", origem="Gerado")
add(c["nos"], QgsGeometry.fromPointXY(P(700, 700)), id="NS", tipo="Ponta", origem="Gerado")
add(c["nos"], QgsGeometry.fromPointXY(P(710, 700)), id="ND", tipo="Registro", origem="Desenhado")
pl.atualizar_projeto()
ids_t = {f["id"] for f in c["trechos"].getFeatures()}
ids_n = {f["id"]: f["conexoes"] for f in c["nos"].getFeatures()}
print("limpeza:", "PA" in ids_t, "PB" in ids_t, "NX" in ids_n, "NS" in ids_n, ids_n.get("ND"))
assert "PA" in ids_t and "PB" not in ids_t and "NX" not in ids_n and "NS" not in ids_n and ids_n["ND"] == 0
pa = [f for f in c["trechos"].getFeatures() if f["id"] == "PA"][0]
assert abs(pa.geometry().length() - 120) < 1e-6
sem_numero = [f["id"] for f in c["nos"].getFeatures() if f["conexoes"] is None or str(f["conexoes"]) == "NULL"]
print("nós sem nº de trechos ligados:", sem_numero)
assert not sem_numero
# derivação inteira com laterais no meio: segunda captação ligada à D9
add(c["nos"], QgsGeometry.fromPointXY(P(500, -80)), id="C2", tipo="Captação", nivel_agua_m=90.0)
add(c["nos"], QgsGeometry.fromPointXY(P(500, -60)), id="B2", tipo="Bomba")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(500, -80), P(500, -60)]), id="S2", rede="Sucção")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(500, -60), P(500, 0)]), id="P2", rede="Principal")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(580, 0), P(580, 40)]), id="L10", rede="Linha lateral")
add(c["trechos"], QgsGeometry.fromPolylineXY([P(600, 0), P(600, 40)]), id="L11", rede="Linha lateral")
# setor independente do talhão; cavalete fica sem setor; setores trazem cavalete e caminho até a captação
pl.ligar_rede(); pl.ligar_rede(); pl.exportar_csv()
assert c["setores"].fields().indexOf("talhao") < 0
assert c["trechos"].fields().indexOf("talhao") < 0
nos_set = {f["id"]: f["setor"] for f in c["nos"].getFeatures()}
print("setor dos nós:", nos_set)
assert str(nos_set["D1"]) in ("NULL", "None")   # cavalete pertence à principal
assert 1 in nos_set.values() and 2 in nos_set.values()
sc = open(f"{out}/irrigis_setores.csv", encoding="utf-8-sig").read().splitlines()
print("\n".join(sc))
assert sc[0].endswith("Cavalete (nó);Trechos do cavalete até a captação")
tr = open(f"{out}/irrigis_trechos.csv", encoding="utf-8-sig").read().splitlines()
assert tr[0].split(";")[4] == "Trecho de montante", tr[0]
assert tr[0].split(";")[5] == "Distância na linha de montante (m)", tr[0]
print("\n".join(tr))
lin = {l.split(";")[1]: l.split(";") for l in tr[1:]}
d9 = [f for f in c["trechos"].getFeatures() if f["rede"] == "Derivação"]
assert len(d9) == 1, [(f["id"], f.geometry().asWkt()) for f in d9]   # inteira de 550 a 600
did = d9[0]["id"]
for lid, dist in (("L9", 0.0), ("L10", 30.0), ("L11", 50.0)):
    assert lin[lid][4] == did, (lid, lin[lid])
    assert abs(float(lin[lid][5].replace(",", ".")) - dist) < 0.5, (lid, lin[lid])
assert int(lin[lid][0]) < int(lin[did][0])
# curvas de nível: MDE cai 1 m a cada 50 m em x; TL1 vai de x=30 a 150
from irrigis import curvas
r = curvas.gerar(c["talhoes"], mde, 0.5, gp)
print("curvas:", r)
lc = curvas.carregar(gp)
cotas = sorted(f["cota_m"] for f in lc.getFeatures())
print("cotas das curvas:", cotas, [f["mestra"] for f in lc.getFeatures()])
assert r["erro"] is None and lc.featureCount() == r["n"] > 0
for f in lc.getFeatures():   # todas dentro de algum talhão
    assert any(t.geometry().buffer(0.01, 4).contains(f.geometry()) for t in c["talhoes"].getFeatures())
assert 98.0 in cotas and 99.0 in cotas
r2 = curvas.gerar(c["talhoes"], mde, 1.0, gp)   # de novo: substitui, não duplica
curvas.carregar(gp)
assert lc.featureCount() == r2["n"] < r["n"], (lc.featureCount(), r2, r)
assert len([l for l in QgsProject.instance().mapLayers().values() if l.name() == curvas.TITULO]) == 1
from irrigis.layout import create_layout
create_layout(Iface(), "Rede de teste", "Joelmir", "A3")
app.exitQgis()
