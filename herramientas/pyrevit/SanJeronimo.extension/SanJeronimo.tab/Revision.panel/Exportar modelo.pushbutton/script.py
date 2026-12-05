# -*- coding: utf-8 -*-
"""SAN JERONIMO - EXPORTAR MODELO ESTRUCTURAL (SOLO LECTURA)
Exporta a un JSON (escritorio): ejes, niveles, elementos estructurales con su geometria triangulada,
tipos, comentarios SJ_* y parametros principales, y TODAS las barras de acero con su eje real.
No abre transacciones: no crea, no mueve ni borra nada en el modelo.

Uso:
  - pyRevit: agregar la carpeta 'SanJeronimo.extension' en pyRevit > Settings > Custom Extension Directories,
    recargar y pulsar SanJeronimo > Revision > Exportar modelo.
  - Dynamo: pegar este codigo en un nodo Python (IronPython o CPython3) y ejecutar.
Salida: Escritorio/SJ_modelo_revit.json (comprimirlo en .zip antes de subirlo).
"""
import clr
import json
import math
import os

clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter, FilteredElementCollector, GeometryInstance,
                               Grid, Level, Options, Solid, ViewDetailLevel)
from Autodesk.Revit.DB.Structure import MultiplanarOption, Rebar

try:                                      # pyRevit
    doc = __revit__.ActiveUIDocument.Document  # noqa: F821
except NameError:                         # Dynamo
    clr.AddReference("RevitServices")
    from RevitServices.Persistence import DocumentManager
    doc = DocumentManager.Instance.CurrentDBDocument

FT = 0.3048
CATS = [("columna", BuiltInCategory.OST_StructuralColumns), ("viga", BuiltInCategory.OST_StructuralFraming),
        ("piso", BuiltInCategory.OST_Floors), ("cimentacion", BuiltInCategory.OST_StructuralFoundation),
        ("generico", BuiltInCategory.OST_GenericModel)]


def eid(e):
    i = e.Id
    return str(i.Value if hasattr(i, "Value") else i.IntegerValue)


def pstr(e, bip):
    try:
        p = e.get_Parameter(bip)
        if p is None:
            return ""
        return p.AsString() or p.AsValueString() or ""
    except Exception:
        return ""


def pdbl(e, bip):
    try:
        p = e.get_Parameter(bip)
        return p.AsDouble() if p is not None else None
    except Exception:
        return None


def tipo(e):
    try:
        t = doc.GetElement(e.GetTypeId())
        return t.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString() if t else ""
    except Exception:
        return ""


def nivel(e):
    for bip in (BuiltInParameter.FAMILY_BASE_LEVEL_PARAM, BuiltInParameter.INSTANCE_REFERENCE_LEVEL_PARAM,
                BuiltInParameter.LEVEL_PARAM, BuiltInParameter.SCHEDULE_LEVEL_PARAM):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsElementId() is not None:
                lv = doc.GetElement(p.AsElementId())
                if lv is not None:
                    return lv.Name
        except Exception:
            pass
    try:
        lv = doc.GetElement(e.LevelId)
        return lv.Name if lv else ""
    except Exception:
        return ""


def solids(geo):
    for g in geo:
        if isinstance(g, Solid) and g.Volume > 1e-9:
            yield g
        elif isinstance(g, GeometryInstance):
            for s in solids(g.GetInstanceGeometry()):
                yield s


def malla(e):
    op = Options()
    op.DetailLevel = ViewDetailLevel.Fine
    V, F = [], []
    geo = e.get_Geometry(op)
    if geo is None:
        return V, F
    for s in solids(geo):
        for face in s.Faces:
            m = face.Triangulate()
            base = len(V)
            for k in range(m.Vertices.Count):
                p = m.Vertices[k]
                V.append([round(p.X * FT, 5), round(p.Y * FT, 5), round(p.Z * FT, 5)])
            for k in range(m.NumTriangles):
                t = m.get_Triangle(k)
                F.append([base + int(t.get_Index(0)), base + int(t.get_Index(1)), base + int(t.get_Index(2))])
    return V, F


out = {"proyecto": doc.Title, "unidades": "m (coordenadas internas de Revit)", "grids": {}, "levels": {},
       "elements": {}, "bars": []}
for g in FilteredElementCollector(doc).OfClass(Grid):
    c = g.Curve
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    out["grids"][g.Name] = [[a.X * FT, a.Y * FT], [b.X * FT, b.Y * FT]]
for lv in FilteredElementCollector(doc).OfClass(Level):
    out["levels"][lv.Name] = {"elev": lv.Elevation * FT, "elev_interna": lv.ProjectElevation * FT}

for cat, bic in CATS:
    for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
        try:
            V, F = malla(e)
        except Exception:
            V, F = [], []
        if not F:
            continue
        vol = pdbl(e, BuiltInParameter.HOST_VOLUME_COMPUTED)
        out["elements"][eid(e)] = {
            "cat_revit": cat, "tipo": tipo(e), "com": pstr(e, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
            "name": e.Name, "level": nivel(e), "vol": (vol * FT ** 3) if vol else None,
            "material": pstr(e, BuiltInParameter.STRUCTURAL_MATERIAL_PARAM), "v": V, "f": F}

for rb in FilteredElementCollector(doc).OfClass(Rebar):
    com = pstr(rb, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    bt = doc.GetElement(rb.GetTypeId())
    try:
        db = bt.BarNominalDiameter * FT
    except Exception:
        try:
            db = bt.BarDiameter * FT
        except Exception:
            db = None
    try:
        forma = doc.GetElement(rb.GetShapeId()).Name
    except Exception:
        forma = ""
    n = rb.NumberOfBarPositions
    for i in range(n):
        try:
            if rb.IsBarHidden(i):
                continue
        except Exception:
            pass
        try:
            cs = rb.GetTransformedCenterlineCurves(False, False, False, MultiplanarOption.IncludeOnlyPlanarCurves, i)
        except Exception:
            cs = rb.GetCenterlineCurves(False, False, False, MultiplanarOption.IncludeOnlyPlanarCurves, i)
        pts, L = [], 0.0
        for c in cs:
            L += c.Length * FT
            for p in c.Tessellate():
                q = [round(p.X * FT, 5), round(p.Y * FT, 5), round(p.Z * FT, 5)]
                if not pts or pts[-1] != q:
                    pts.append(q)
        out["bars"].append({"id": eid(rb), "pos": i, "com": com, "host": str(rb.GetHostId().IntegerValue)
                            if hasattr(rb.GetHostId(), "IntegerValue") else str(rb.GetHostId().Value),
                            "tipo": bt.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString() if bt else "",
                            "db": db, "L": L, "forma": forma, "nset": n, "pl": pts})

ruta = os.path.join(os.path.expanduser("~"), "Desktop", "SJ_modelo_revit.json")
with open(ruta, "w") as fh:
    json.dump(out, fh)
msg = "Exportado (solo lectura): {} elementos, {} barras -> {}".format(len(out["elements"]), len(out["bars"]), ruta)
try:
    from pyrevit import forms
    forms.alert(msg)
except Exception:
    pass
OUT = msg
print(msg)
