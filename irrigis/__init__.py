def classFactory(iface):
    from .irrigis import IrrigisPlugin
    return IrrigisPlugin(iface)
