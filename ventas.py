"""
Ventas: catálogo de productos, clientes, registro de ventas y pagos, resúmenes, facturas en imagen
(listas para mandar por WhatsApp) y exportación a Excel. Todo se guarda en la carpeta ventas/ de este PC
(no se sube a GitHub).
"""

import json
import os
import re
import threading
import unicodedata
from datetime import datetime, timedelta
from difflib import SequenceMatcher

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.environ.get("JARVIS_VENTAS") or os.path.join(BASE, "ventas")
_lock = threading.Lock()


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _ruta(nombre):
    os.makedirs(CARPETA, exist_ok=True)
    return os.path.join(CARPETA, nombre)


def _leer(nombre, defecto):
    try:
        with open(_ruta(nombre), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def _escribir(nombre, datos):
    tmp = _ruta(nombre) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _ruta(nombre))


def dinero(v):
    s = f"{float(v):,.0f}".replace(",", ".")
    return f"$ {s}"


def _parecido(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0
    return max(SequenceMatcher(None, a, b).ratio(), 0.92 if (a in b or b in a) else 0)


def _buscar(lista, nombre, campo="nombre", umbral=0.6):
    if not lista:
        return None
    mejor = max(lista, key=lambda x: _parecido(nombre, x[campo]))
    return mejor if _parecido(nombre, mejor[campo]) >= umbral else None


def _numero(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).lower().replace("$", "").replace("cop", "").strip()
    mil = 1000 if re.search(r"\b(mil|k)\b", t) else 1
    t = re.sub(r"[^\d,\.]", "", t)
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", t):
        t = re.sub(r"[.,]", "", t)
    t = t.replace(",", ".")
    try:
        return float(t) * mil
    except ValueError:
        return None


# =============================================================================
# negocio
# =============================================================================
@herramienta("Guarda los datos del negocio del usuario para las facturas: nombre, teléfono, NIT o documento, "
             "y cómo le pagan (cuenta, Nequi, etc.). Úsala cuando diga 'mi negocio se llama…'.",
             nombre=("string", "Nombre del negocio", False),
             telefono=("string", "Teléfono / WhatsApp del negocio", False),
             documento=("string", "NIT o cédula (opcional)", False),
             datos_pago=("string", "Cómo pagar, ej: 'Bancolombia ahorros 123-456789-00 a nombre de…'", False),
             ciudad=("string", "Ciudad del negocio", False))
def negocio_configurar(nombre="", telefono="", documento="", datos_pago="", ciudad=""):
    n = dict(CFG.get("negocio") or {})
    for k, v in {"nombre": nombre, "telefono": telefono, "documento": documento, "datos_pago": datos_pago,
                 "ciudad": ciudad}.items():
        if v:
            n[k] = v.strip()
    config.guardar({"negocio": n})
    return "Datos del negocio guardados: " + "; ".join(f"{k}: {v}" for k, v in n.items())


# =============================================================================
# productos y clientes
# =============================================================================
@herramienta("Agrega o actualiza un producto del catálogo (nombre, precio, existencias).",
             nombre=("string", "Nombre del producto", True),
             precio=("number", "Precio de venta (pesos)", True),
             existencias=("integer", "Unidades disponibles (opcional)", False),
             detalle=("string", "Descripción corta (opcional)", False))
def producto_guardar(nombre, precio, existencias=None, detalle=""):
    p = _numero(precio)
    if p is None:
        return f"Precio no válido: {precio}"
    with _lock:
        prods = _leer("productos.json", [])
        ex = _buscar(prods, nombre, umbral=0.9)
        if ex:
            ex["precio"] = p
            if existencias is not None:
                ex["existencias"] = int(existencias)
            if detalle:
                ex["descripcion"] = detalle
            accion = "actualizado"
        else:
            prods.append({"nombre": nombre.strip(), "precio": p, "existencias": None if existencias is None
                          else int(existencias), "descripcion": detalle})
            accion = "agregado"
        _escribir("productos.json", prods)
    return f"Producto {accion}: {nombre} a {dinero(p)}" + (f", {existencias} unidades" if existencias is not None else "")


@herramienta("Muestra el catálogo de productos con precios y existencias (o busca uno).",
             buscar=("string", "Texto a buscar (opcional)", False))
def productos(buscar=""):
    prods = _leer("productos.json", [])
    if buscar:
        prods = [p for p in prods if _parecido(buscar, p["nombre"]) >= 0.5]
    if not prods:
        return "No hay productos" + (f" parecidos a '{buscar}'." if buscar else ". Agrégalos: 'el perfume X vale 85 mil'.")
    return "\n".join(f"- {p['nombre']}: {dinero(p['precio'])}" + (f" ({p['existencias']} disponibles)"
                     if p.get("existencias") is not None else "") for p in prods[:60])


@herramienta("Agrega o actualiza un cliente (nombre, teléfono de WhatsApp, notas).",
             nombre=("string", "Nombre del cliente", True),
             telefono=("string", "Celular / WhatsApp", False),
             notas=("string", "Notas: dirección, gustos, etc.", False))
def cliente_guardar(nombre, telefono="", notas=""):
    with _lock:
        cls = _leer("clientes.json", [])
        ex = _buscar(cls, nombre, umbral=0.9)
        tel = re.sub(r"[^\d+]", "", telefono or "")
        if ex:
            if tel:
                ex["telefono"] = tel
            if notas:
                ex["notas"] = notas
            accion = "actualizado"
        else:
            cls.append({"nombre": nombre.strip(), "telefono": tel, "notas": notas,
                        "creado": datetime.now().isoformat(timespec="minutes")})
            accion = "agregado"
        _escribir("clientes.json", cls)
    return f"Cliente {accion}: {nombre}" + (f" ({tel})" if tel else "")


@herramienta("Muestra los clientes (o busca uno) con su teléfono y lo que deben.",
             buscar=("string", "Nombre a buscar (opcional)", False))
def clientes(buscar=""):
    cls = _leer("clientes.json", [])
    if buscar:
        cls = [c for c in cls if _parecido(buscar, c["nombre"]) >= 0.5]
    if not cls:
        return "No hay clientes" + (f" parecidos a '{buscar}'." if buscar else " registrados.")
    deudas = _saldos()
    return "\n".join(f"- {c['nombre']}" + (f" · {c['telefono']}" if c.get("telefono") else "")
                     + (f" · debe {dinero(deudas[c['nombre']])}" if deudas.get(c["nombre"]) else "")
                     + (f" · {c['notas']}" if c.get("notas") else "") for c in cls[:60])


def buscar_cliente(nombre):
    return _buscar(_leer("clientes.json", []), nombre, umbral=0.6)


# =============================================================================
# ventas
# =============================================================================
def _parsear_items(items, prods):
    """'2 Loción Ocean; 1 crema de manos' -> [(cant, producto, precio)] o error."""
    out, faltan = [], []
    for parte in re.split(r"[;\n]|,(?!\d)|\by\b", items):
        parte = parte.strip()
        if not parte:
            continue
        m = re.match(r"^(\d+)\s*(?:x|unidades?|de)?\s*(.+)$", parte, re.I)
        cant, nombre = (int(m.group(1)), m.group(2)) if m else (1, parte)
        m2 = re.search(r"(?:a|por|\$)\s*([\d.,]+\s*(?:mil|k)?)\s*$", nombre, re.I)
        precio = _numero(m2.group(1)) if m2 else None
        if m2:
            nombre = nombre[:m2.start()].strip()
        p = _buscar(prods, nombre)
        if p:
            out.append((cant, p["nombre"], precio if precio is not None else p["precio"]))
        elif precio is not None:
            out.append((cant, nombre.strip(), precio))
        else:
            faltan.append(nombre)
    return out, faltan


@herramienta("Registra una venta: cliente, productos y si ya pagó. Calcula el total con los precios del catálogo y "
             "descuenta existencias. Ej: 'le vendí a Ana 2 lociones Ocean y 1 crema, pagó 50 mil'.",
             cliente=("string", "Nombre del cliente", True),
             items=("string", "Productos con cantidad, separados por ';'. Ej: '2 Loción Ocean; 1 Crema'. Si un "
                              "producto no está en el catálogo, incluye el precio: '1 Perfume X a 90000'", True),
             pagado=("string", "'todo' si pagó completo, 'nada' si quedó debiendo, o el monto abonado", False),
             notas=("string", "Notas (forma de pago, envío…)", False))
def venta_registrar(cliente, items, pagado="todo", notas=""):
    with _lock:
        prods = _leer("productos.json", [])
        lineas, faltan = _parsear_items(items, prods)
        if faltan:
            return (f"No encontré en el catálogo: {', '.join(faltan)}. Pide el precio o regístralos con "
                    "producto_guardar.")
        if not lineas:
            return "No entendí qué productos se vendieron."
        total = sum(c * p for c, _, p in lineas)
        pg = _norm(pagado or "todo")
        abono = total if pg in ("todo", "si", "completo", "pago todo", "pagado", "true") else (
            0 if pg in ("nada", "no", "debe", "false", "0") else (_numero(pagado) or 0))
        abono = min(abono, total)
        ventas = _leer("ventas.json", [])
        cli = buscar_cliente(cliente)
        nombre_cli = cli["nombre"] if cli else cliente.strip()
        if not cli:
            cls = _leer("clientes.json", [])
            # si el celular vino en la orden ("…a Ana, celular 300…"), queda en su ficha
            tel = re.search(r"(?:\+?\d[\d\s-]{8,}\d)", f"{cliente} {notas}")
            tel = re.sub(r"\D", "", tel.group(0)) if tel else ""
            nombre_cli = re.sub(r",?\s*(?:cel(?:ular)?|tel(?:[eé]fono)?|whatsapp|n[uú]mero)?:?\s*\+?\d[\d\s-]{8,}\d.*$",
                                "", nombre_cli, flags=re.I).strip(" ,") or nombre_cli
            cls.append({"nombre": nombre_cli, "telefono": tel, "notas": "", "creado": datetime.now().isoformat(timespec="minutes")})
            _escribir("clientes.json", cls)
        vid = f"V-{len(ventas) + 1:04d}"
        venta = {"id": vid, "fecha": datetime.now().isoformat(timespec="minutes"), "cliente": nombre_cli,
                 "items": [{"cantidad": c, "producto": n, "precio": p} for c, n, p in lineas],
                 "total": total, "pagos": [{"fecha": datetime.now().isoformat(timespec="minutes"), "monto": abono}]
                 if abono else [], "notas": notas}
        ventas.append(venta)
        _escribir("ventas.json", ventas)
        avisos = []
        for c, n, _p in lineas:                       # descontar existencias
            p = next((x for x in prods if x["nombre"] == n), None)
            if p and p.get("existencias") is not None:
                p["existencias"] = max(0, p["existencias"] - c)
                if p["existencias"] <= 2:
                    avisos.append(f"quedan {p['existencias']} de {n}")
        _escribir("productos.json", prods)
    detalle = ", ".join(f"{c} {n}" for c, n, _ in lineas)
    saldo = total - abono
    return (f"Venta {vid} registrada: {nombre_cli} · {detalle} · total {dinero(total)}"
            + (f" · pagó {dinero(abono)}, debe {dinero(saldo)}" if saldo > 0 else " · pagada")
            + (f". Ojo: {'; '.join(avisos)}." if avisos else ".")
            + ((f" (Cliente nuevo guardado con el celular {tel}.)" if tel else
                " (Cliente nuevo: pide su WhatsApp si quieres enviarle la factura.)") if not cli else ""))


def _saldos():
    deudas = {}
    for v in _leer("ventas.json", []):
        s = v["total"] - sum(p["monto"] for p in v.get("pagos", []))
        if s > 0.5:
            deudas[v["cliente"]] = deudas.get(v["cliente"], 0) + s
    return deudas


@herramienta("Registra un pago o abono de un cliente que debía (se aplica a sus ventas más antiguas).",
             cliente=("string", "Nombre del cliente", True),
             monto=("string", "Cuánto pagó (ej. '50000', '50 mil') o 'todo'", True))
def venta_pagar(cliente, monto):
    with _lock:
        ventas = _leer("ventas.json", [])
        cli = buscar_cliente(cliente)
        nombre = cli["nombre"] if cli else cliente
        pendientes = [v for v in ventas if v["cliente"] == nombre and
                      v["total"] - sum(p["monto"] for p in v.get("pagos", [])) > 0.5]
        if not pendientes:
            return f"{nombre} no tiene saldos pendientes."
        deuda = sum(v["total"] - sum(p["monto"] for p in v.get("pagos", [])) for v in pendientes)
        restante = deuda if _norm(monto) in ("todo", "completo", "todo lo que debe") else (_numero(monto) or 0)
        aplicado = 0
        for v in pendientes:
            s = v["total"] - sum(p["monto"] for p in v.get("pagos", []))
            usar = min(s, restante - aplicado)
            if usar <= 0:
                break
            v.setdefault("pagos", []).append({"fecha": datetime.now().isoformat(timespec="minutes"), "monto": usar})
            aplicado += usar
        _escribir("ventas.json", ventas)
    queda = deuda - aplicado
    return f"Pago de {dinero(aplicado)} registrado para {nombre}. " + (f"Todavía debe {dinero(queda)}." if queda > 0.5
                                                                     else "Ya no debe nada.")


@herramienta("Resumen de ventas: total vendido, número de ventas, productos más vendidos y quién debe. "
             "Úsala para '¿cuánto vendí hoy/esta semana/este mes?', '¿quién me debe?'.",
             periodo=("string", "Periodo", False, ["hoy", "semana", "mes", "todo"]))
def ventas_resumen(periodo="mes"):
    ventas = _leer("ventas.json", [])
    ahora = datetime.now()
    desde = {"hoy": ahora.replace(hour=0, minute=0), "semana": ahora - timedelta(days=7),
             "mes": ahora.replace(day=1, hour=0, minute=0)}.get(periodo)
    sel = [v for v in ventas if desde is None or datetime.fromisoformat(v["fecha"]) >= desde]
    deudas = _saldos()
    lineas = [f"Ventas ({periodo}): {len(sel)} · total {dinero(sum(v['total'] for v in sel))} · cobrado "
              f"{dinero(sum(sum(p['monto'] for p in v.get('pagos', [])) for v in sel))}."]
    top = {}
    for v in sel:
        for i in v["items"]:
            top[i["producto"]] = top.get(i["producto"], 0) + i["cantidad"]
    if top:
        lineas.append("Más vendidos: " + ", ".join(f"{n} ({c})" for n, c in sorted(top.items(), key=lambda x: -x[1])[:5]) + ".")
    if deudas:
        lineas.append("Te deben: " + ", ".join(f"{n} {dinero(s)}" for n, s in sorted(deudas.items(), key=lambda x: -x[1])[:10])
                      + f" (total {dinero(sum(deudas.values()))}).")
    else:
        lineas.append("Nadie te debe.")
    return " ".join(lineas)


# =============================================================================
# factura en imagen
# =============================================================================
def _venta(ref):
    ventas = _leer("ventas.json", [])
    if not ventas:
        return None
    if not ref or _norm(ref) in ("ultima", "la ultima", "última"):
        return ventas[-1]
    v = next((x for x in ventas if _norm(x["id"]) == _norm(ref)), None)
    if v:
        return v
    cli = buscar_cliente(ref)
    if cli:
        delas = [x for x in ventas if x["cliente"] == cli["nombre"]]
        return delas[-1] if delas else None
    return None


@herramienta("Crea la factura de una venta como imagen PNG (lista para mandar por WhatsApp) y la muestra.",
             venta=("string", "ID de la venta (ej. V-0003), nombre del cliente (su última venta) o 'ultima'", False))
def factura_generar(venta="ultima"):
    from PIL import Image, ImageDraw, ImageFont
    v = _venta(venta)
    if not v:
        return "No encontré esa venta."
    neg = CFG.get("negocio") or {}
    W = 900
    filas = len(v["items"])
    H_img = 480 + 44 * filas + (60 if neg.get("datos_pago") else 0)
    img = Image.new("RGB", (W, H_img), "white")
    d = ImageDraw.Draw(img)

    def f(tam, negrita=False):
        for n in (("arialbd.ttf" if negrita else "arial.ttf"), "segoeui.ttf"):
            try:
                return ImageFont.truetype(n, tam)
            except Exception:
                continue
        return ImageFont.load_default()
    color = (31, 78, 120)
    d.rectangle([0, 0, W, 130], fill=color)
    d.text((40, 30), neg.get("nombre") or "Factura de venta", fill="white", font=f(38, True))
    sub = " · ".join(x for x in (neg.get("documento"), neg.get("telefono"), neg.get("ciudad")) if x)
    if sub:
        d.text((40, 82), sub, fill=(220, 232, 245), font=f(18))
    fecha = datetime.fromisoformat(v["fecha"])
    d.text((W - 260, 30), f"FACTURA {v['id']}", fill="white", font=f(22, True))
    d.text((W - 260, 66), fecha.strftime("%d/%m/%Y %H:%M"), fill=(220, 232, 245), font=f(18))
    y = 160
    d.text((40, y), "Cliente:", fill=(90, 90, 90), font=f(18))
    d.text((130, y), v["cliente"], fill="black", font=f(20, True))
    y += 50
    d.rectangle([40, y, W - 40, y + 40], fill=(235, 241, 248))
    for x, t in ((55, "Cant."), (150, "Producto"), (560, "Precio"), (720, "Subtotal")):
        d.text((x, y + 9), t, fill=color, font=f(18, True))
    y += 48
    for i in v["items"]:
        d.text((65, y), str(i["cantidad"]), fill="black", font=f(19))
        d.text((150, y), i["producto"][:38], fill="black", font=f(19))
        d.text((560, y), dinero(i["precio"]), fill="black", font=f(19))
        d.text((720, y), dinero(i["precio"] * i["cantidad"]), fill="black", font=f(19))
        y += 44
    d.line([40, y, W - 40, y], fill=(200, 200, 200), width=2)
    pagado = sum(p["monto"] for p in v.get("pagos", []))
    saldo = v["total"] - pagado
    y += 20
    d.text((560, y), "TOTAL", fill=color, font=f(24, True))
    d.text((720, y), dinero(v["total"]), fill=color, font=f(24, True))
    y += 40
    d.text((560, y), "Pagado", fill=(90, 90, 90), font=f(19))
    d.text((720, y), dinero(pagado), fill=(90, 90, 90), font=f(19))
    y += 32
    d.text((560, y), "Saldo", fill=(180, 40, 40) if saldo > 0 else (40, 140, 60), font=f(20, True))
    d.text((720, y), dinero(saldo) if saldo > 0 else "PAGADA", fill=(180, 40, 40) if saldo > 0 else (40, 140, 60),
           font=f(20, True))
    if neg.get("datos_pago"):
        y += 60
        d.text((40, y), "Datos de pago: " + neg["datos_pago"][:90], fill=(60, 60, 60), font=f(18))
    d.text((40, H_img - 50), "¡Gracias por su compra!", fill=color, font=f(20, True))
    carpeta = _ruta("facturas")
    os.makedirs(carpeta, exist_ok=True)
    nombre_archivo = re.sub(r"[^\w]+", "_", v["cliente"])[:30]
    ruta = os.path.join(carpeta, f"{v['id']}_{nombre_archivo}.png")
    img.save(ruta)
    H._emitir("imagen", ruta=ruta, titulo=f"Factura {v['id']} · {v['cliente']}")
    return f"Factura {v['id']} creada: {ruta}. Total {dinero(v['total'])}" + (f", saldo {dinero(saldo)}." if saldo > 0 else ", pagada.")


@herramienta("Exporta productos, clientes y ventas a un Excel (ventas/ventas.xlsx) y lo abre.")
def ventas_exportar_excel():
    import pandas as pd
    ruta = _ruta("ventas.xlsx")
    filas = []
    for v in _leer("ventas.json", []):
        pagado = sum(p["monto"] for p in v.get("pagos", []))
        for i in v["items"]:
            filas.append({"Venta": v["id"], "Fecha": v["fecha"].replace("T", " "), "Cliente": v["cliente"],
                          "Producto": i["producto"], "Cantidad": i["cantidad"], "Precio": i["precio"],
                          "Subtotal": i["precio"] * i["cantidad"], "Total venta": v["total"], "Pagado": pagado,
                          "Saldo": v["total"] - pagado})
    with pd.ExcelWriter(ruta) as w:
        pd.DataFrame(filas).to_excel(w, sheet_name="Ventas", index=False)
        pd.DataFrame(_leer("productos.json", [])).to_excel(w, sheet_name="Productos", index=False)
        pd.DataFrame(_leer("clientes.json", [])).to_excel(w, sheet_name="Clientes", index=False)
    if not H.SIMULAR:
        try:
            os.startfile(ruta)
        except Exception:
            pass
    return f"Exportado a {ruta} ({len(filas)} líneas de venta)."
