# Exportar el modelo de Revit (pyRevit, solo lectura)

1. pyRevit > Settings > Custom Extension Directories > agregar la carpeta `herramientas/pyrevit` (la que contiene
   `SanJeronimo.extension`). Guardar y Reload.
2. En la pestaña **SanJeronimo > Revision**, pulsar **Exportar modelo** con el proyecto abierto.
3. Se crea `SJ_modelo_revit.json` en el Escritorio. Comprimirlo en .zip y subirlo.

Alternativa sin pyRevit: pegar `script.py` en un nodo Python de Dynamo y ejecutarlo.
El script no abre transacciones: no modifica el modelo.

Luego: `python herramientas/planos/import_revit_json.py SJ_modelo_revit.json` → `model_all.pkl` (mismo formato que el IFC)
y `python herramientas/sismo/analisis_e030.py model_all.pkl` → análisis E.030 con vigas 30x50 y 25x40.
