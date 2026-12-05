# Traspaso al chat con Revit MCP (PC local)

Pegar en el chat de Claude Code que corre en la PC con el Revit MCP:

---
Proyecto Casa San Jerónimo (Revit abierto). Trae primero el trabajo previo:
`git clone` / `git pull` del repo `ferjosh092/kevo-revit`, rama `claude/gallant-planck-i50vi1`.
Ahí están los planos E-01 a E-10 (`planos/`), los nodos de Dynamo (`herramientas/dynamo/`), el metrado
(`metrados/Lista_Materiales_Casco_SanJeronimo.xlsx`), la verificación `planos/VERIFICACION_VIGAS_25x40.md` y el
análisis sísmico `herramientas/sismo/analisis_e030.py`.

Cambio en obra: solo está vaciada la cimentación. Desde las vigas del techo del Nivel 1 (Nivel 2) hacia arriba,
las vigas de entrepiso pasan de 30x50 a 25x40. El volado de 1.50 m se mantiene.

Pasos:
1. Con el Revit MCP, SOLO LECTURA primero: lee vigas, columnas, losas y acero (o corre
   `herramientas/pyrevit/.../Exportar modelo.pushbutton/script.py`) y genera `model_all.pkl` con
   `herramientas/planos/import_revit_json.py`.
2. Corre `python herramientas/sismo/analisis_e030.py model_all.pkl` (Z=0.25, S2, U=1.0, R=8; supuestos en PARAM)
   y reporta derivas (límite 0.007) y acero requerido por viga en 25x40.
3. No cambies el modelo hasta que el ingeniero apruebe el acero nuevo. Con la aprobación: cambia el tipo de
   las vigas a 25x40, ajusta el acero de vigas (nodo 12) y regenera planos E-04 a E-08, E-10 y el Excel.
---
