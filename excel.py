"""
Excel: leer, crear y modificar archivos .xlsx (sobre el ARCHIVO, no sobre la ventana de Excel).

Regla: nunca se sobrescribe el archivo original del usuario sin permiso. Por defecto los cambios se
guardan en una copia "<nombre>_jarvis.xlsx" junto al original.
"""

import json
import os
import re

import herramientas as H
from herramientas import herramienta

CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis")


def _ruta_xlsx(nombre):
    if not nombre.lower().endswith((".xlsx", ".xlsm")):
        nombre += ".xlsx"
    return nombre if os.path.isabs(nombre) else os.path.join(CARPETA, nombre)


def _destino(ruta, sobrescribir):
    """Dónde guardar: el mismo archivo solo si el usuario lo autoriza; si no, la copia _jarvis."""
    if not os.path.exists(ruta):
        return ruta
    if ruta.lower().endswith("_jarvis.xlsx"):
        return ruta
    if sobrescribir and H._confirmar(f"Jarvis quiere MODIFICAR tu archivo original:\n{ruta}\n\n"
                                     "¿Lo permites? (Si dices que no, guardo los cambios en una copia _jarvis)"):
        return ruta
    base, ext = os.path.splitext(ruta)
    return f"{base}_jarvis{ext}"


def _abrir(ruta):
    import openpyxl
    if H.ruta_prohibida(ruta):
        raise PermissionError(H._MSG_PROHIBIDA)
    # si ya existe la copia _jarvis, se sigue trabajando sobre ella
    base, ext = os.path.splitext(ruta)
    copia = f"{base}_jarvis{ext}"
    origen = copia if os.path.exists(copia) and not ruta.lower().endswith("_jarvis.xlsx") else ruta
    if os.path.exists(origen):
        return openpyxl.load_workbook(origen), origen
    wb = openpyxl.Workbook()
    return wb, None


@herramienta("Resume un archivo de Excel o CSV: hojas, filas, columnas, tipo de cada columna, vacíos, primeras "
             "filas y estadísticos básicos. Úsala antes de analizar o modificar un Excel.",
             ruta=("string", "Ruta completa del .xlsx / .xls / .csv", True),
             hoja=("string", "Nombre de la hoja (opcional; por defecto todas)", False))
def excel_resumen(ruta, hoja=""):
    import pandas as pd
    if H.ruta_prohibida(ruta):
        return H._MSG_PROHIBIDA
    if not os.path.exists(ruta):
        return f"No encontré {ruta}. Usa buscar_archivos."
    if ruta.lower().endswith(".csv"):
        hojas = {"(csv)": pd.read_csv(ruta, sep=None, engine="python")}
    else:
        hojas = pd.read_excel(ruta, sheet_name=hoja or None)
        if not isinstance(hojas, dict):
            hojas = {hoja: hojas}
    partes = []
    for nombre, df in list(hojas.items())[:6]:
        info = [f"## Hoja '{nombre}': {df.shape[0]} filas x {df.shape[1]} columnas"]
        for c in df.columns[:40]:
            s = df[c]
            tipo = "número" if pd.api.types.is_numeric_dtype(s) else ("fecha" if pd.api.types.is_datetime64_any_dtype(s) else "texto")
            extra = ""
            if tipo == "número" and s.notna().any():
                extra = f" (min {s.min():.4g}, media {s.mean():.4g}, max {s.max():.4g})"
            elif tipo == "texto":
                extra = f" ({s.nunique()} valores distintos; ej: {', '.join(map(str, s.dropna().unique()[:3]))})"
            info.append(f"- {c}: {tipo}, {s.isna().sum()} vacíos{extra}")
        info.append("Primeras filas:\n" + df.head(5).to_string(max_cols=12, max_colwidth=25))
        partes.append("\n".join(info))
    return "\n\n".join(partes)[:7000]


@herramienta("Escribe una tabla en una hoja de Excel (crea el archivo si no existe), con encabezados en negrita, "
             "filtros, columnas ajustadas y la primera fila fija. Si el archivo ya existe, por defecto guarda en una "
             "copia '_jarvis' para no dañar el original.",
             ruta=("string", "Nombre o ruta del .xlsx (sin ruta se guarda en Documentos\\Jarvis)", True),
             hoja=("string", "Nombre de la hoja", True),
             filas=("string", "Tabla en JSON: lista de listas, la primera es el encabezado. "
                              "Ej: [[\"Mes\",\"Ventas\"],[\"Enero\",120],[\"Febrero\",150]]", True),
             celda_inicio=("string", "Celda donde empieza la tabla (por defecto A1)", False),
             sobrescribir=("boolean", "true solo si el usuario pidió modificar el archivo original", False))
def excel_escribir_tabla(ruta, hoja, filas, celda_inicio="A1", sobrescribir=False):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
    ruta = _ruta_xlsx(ruta)
    datos = json.loads(filas) if isinstance(filas, str) else filas
    if not datos or not isinstance(datos, list):
        return "La tabla está vacía o no es una lista de filas."
    wb, origen = _abrir(ruta)
    ws = wb[hoja] if hoja in wb.sheetnames else (wb.active if origen is None and wb.active.max_row == 1
                                                  and wb.active["A1"].value is None else wb.create_sheet(hoja))
    ws.title = hoja[:31]
    col_l, fila0 = coordinate_from_string(celda_inicio or "A1")
    col0 = column_index_from_string(col_l)
    for i, fila in enumerate(datos):
        for j, v in enumerate(fila if isinstance(fila, list) else [fila]):
            if isinstance(v, str) and re.fullmatch(r"-?\d+([.,]\d+)?", v.strip()):
                v = float(v.replace(",", ".")) if re.search(r"[.,]", v) else int(v)
            c = ws.cell(row=fila0 + i, column=col0 + j, value=v)
            if i == 0:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F4E78")
                c.alignment = Alignment(horizontal="center")
    ancho = max(len(f) if isinstance(f, list) else 1 for f in datos)
    for j in range(ancho):
        letra = get_column_letter(col0 + j)
        largo = max(len(str(ws.cell(row=fila0 + i, column=col0 + j).value or "")) for i in range(len(datos)))
        ws.column_dimensions[letra].width = min(50, max(10, largo + 2))
    ultima = f"{get_column_letter(col0 + ancho - 1)}{fila0 + len(datos) - 1}"
    ws.auto_filter.ref = f"{celda_inicio or 'A1'}:{ultima}"
    ws.freeze_panes = ws.cell(row=fila0 + 1, column=col0)
    destino = _destino(origen or ruta, sobrescribir) if origen else ruta
    if H.SIMULAR:
        return f"[simulado] Tabla de {len(datos) - 1} filas en '{hoja}' de {destino}"
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    wb.save(destino)
    return f"Tabla de {len(datos) - 1} filas escrita en la hoja '{hoja}' de {destino} (rango {celda_inicio or 'A1'}:{ultima})."


@herramienta("Pone una fórmula de Excel en una celda (ej: =SUMA no, usa los nombres en inglés: =SUM(B2:B10), "
             "=AVERAGE(...), =IF(...)). Guarda en la copia '_jarvis' salvo que el usuario pida modificar el original.",
             ruta=("string", "Ruta del .xlsx", True),
             hoja=("string", "Hoja", True),
             celda=("string", "Celda, ej: B12", True),
             formula=("string", "Fórmula empezando por '=', con funciones en inglés", True),
             sobrescribir=("boolean", "true solo si el usuario pidió modificar el original", False))
def excel_formula(ruta, hoja, celda, formula, sobrescribir=False):
    ruta = _ruta_xlsx(ruta)
    wb, origen = _abrir(ruta)
    if origen is None:
        return f"No existe {ruta}."
    if hoja not in wb.sheetnames:
        return f"No hay hoja '{hoja}'. Hojas: {', '.join(wb.sheetnames)}"
    f = formula.strip()
    wb[hoja][celda] = f if f.startswith("=") else "=" + f
    destino = _destino(origen, sobrescribir)
    if H.SIMULAR:
        return f"[simulado] {celda} = {f} en {destino}"
    wb.save(destino)
    return f"Fórmula {f} puesta en {hoja}!{celda} de {destino}. (Excel calcula el resultado al abrir el archivo.)"


@herramienta("Crea un gráfico dentro de un Excel a partir de un rango de datos (barras, líneas, torta o dispersión).",
             ruta=("string", "Ruta del .xlsx", True),
             hoja=("string", "Hoja con los datos", True),
             datos=("string", "Rango de los valores CON encabezado, ej: B1:B13 (o B1:D13 para varias series)", True),
             categorias=("string", "Rango de las etiquetas SIN encabezado, ej: A2:A13", False),
             tipo=("string", "Tipo de gráfico", False, ["barras", "lineas", "torta", "dispersion"]),
             titulo=("string", "Título del gráfico", False),
             celda_destino=("string", "Dónde ubicar el gráfico, ej: F2", False),
             sobrescribir=("boolean", "true solo si el usuario pidió modificar el original", False))
def excel_grafico(ruta, hoja, datos, categorias="", tipo="barras", titulo="", celda_destino="", sobrescribir=False):
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference, ScatterChart, Series
    from openpyxl.utils.cell import range_boundaries
    ruta = _ruta_xlsx(ruta)
    wb, origen = _abrir(ruta)
    if origen is None:
        return f"No existe {ruta}."
    if hoja not in wb.sheetnames:
        return f"No hay hoja '{hoja}'. Hojas: {', '.join(wb.sheetnames)}"
    ws = wb[hoja]
    c1, f1, c2, f2 = range_boundaries(datos)
    ref = Reference(ws, min_col=c1, min_row=f1, max_col=c2, max_row=f2)
    if tipo == "dispersion":
        g = ScatterChart()
        if not categorias:
            return "Para dispersión indica el rango X en 'categorias'."
        xc1, xf1, xc2, xf2 = range_boundaries(categorias)
        xs = Reference(ws, min_col=xc1, min_row=xf1, max_row=xf2)
        for col in range(c1, c2 + 1):
            s = Series(Reference(ws, min_col=col, min_row=f1, max_row=f2), xs, title_from_data=True)
            s.marker.symbol = "circle"
            s.graphicalProperties.line.noFill = True
            g.series.append(s)
    else:
        g = {"barras": BarChart, "lineas": LineChart, "torta": PieChart}.get(tipo, BarChart)()
        g.add_data(ref, titles_from_data=True)
        if categorias:
            xc1, xf1, xc2, xf2 = range_boundaries(categorias)
            g.set_categories(Reference(ws, min_col=xc1, min_row=xf1, max_col=xc2, max_row=xf2))
    g.title = titulo or None
    g.width, g.height = 18, 9
    ws.add_chart(g, celda_destino or f"{chr(ord('A') + min(25, c2 + 1))}2")
    destino = _destino(origen, sobrescribir)
    if H.SIMULAR:
        return f"[simulado] gráfico {tipo} en {destino}"
    wb.save(destino)
    return f"Gráfico de {tipo} creado en la hoja '{hoja}' de {destino}."
