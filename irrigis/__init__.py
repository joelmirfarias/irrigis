# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import IrriGIS
    return IrriGIS(iface)
