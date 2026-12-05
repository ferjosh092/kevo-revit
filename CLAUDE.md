# Proyecto: Casa San Jerónimo (Cusco) — SOLO este proyecto

- Este repositorio es exclusivamente de **Casa San Jerónimo** (vivienda 4 niveles, rediseño 4x3). No mezclar con
  otros proyectos (p. ej. Casa Andina, que tiene su propio repositorio y su propia carpeta).
- Modelo Revit: archivo **Proyect sj** (IFC: `Proyect sj.ifc`). Marcadores de los elementos: comentarios `SJ_*`.
- **Antes de modificar algo en Revit** (MCP, Dynamo o pyRevit): verificar que el documento activo sea `Proyect sj`
  (`doc.Title`). Si no lo es, detenerse y avisar. Leer primero; escribir solo con aprobación del usuario.
- Diseño estructural aprobado por el ingeniero: no cambiar geometría ni acero sin su aprobación.
- Estado (dic-2026): solo la cimentación está vaciada. Desde las vigas del techo del Nivel 1 las vigas de entrepiso
  pasan de 30x50 a 25x40 (pendiente de verificación y acero nuevo del ingeniero); el volado de 1.50 m se mantiene.
- Carpetas: `planos/` (E-01 a E-10), `metrados/`, `herramientas/` (dynamo, pyrevit, planos, metrado, sismo).
