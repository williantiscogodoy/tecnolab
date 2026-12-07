"""Reporte de salidas de piezas en Word (.docx). Usa las mismas piezas de armado que el reporte de ventas."""
import io
import zipfile

from .documentos_ventas import (
    ANCHO, AZUL, DOCX_MIME, GRIS, LINEA_FINA, LOGO_PNG, MARCA, MARCA_1, MARCA_2, NEGRO, TEXTO,
    _DIBUJO, _ESTILOS, _R, _RELACIONES, _RELACIONES_DOCUMENTO, _TIPOS, _W,
    _borde, _celda, _fila, _logo, _n, _p, _propiedades, _run, _tabla,
)

ANCHOS = [1800, 3300, 1500, 700, 1100, 1300, 1400, 2000, 1300]   # suman ANCHO (14400)
TITULOS = [("Fecha y hora", "left"), ("Pantalla", "left"), ("SKU", "left"), ("Cant.", "right"), ("Pago", "left"),
           ("Precio (Bs)", "right"), ("Total (Bs)", "right"), ("Cliente", "left"), ("Vendedor / registró", "left")]


def _documento(salidas, resumen, filtros, generado):
    fecha, _, hora = generado.partition(" ")
    lado = 3000
    centro = ANCHO - 2 * lado
    encabezado = _tabla([lado, centro, lado], [_fila([
        _celda(_p(_logo() + _run("  " + MARCA_1.rstrip() + " ", negrita=True, tam=24, color=TEXTO)
                  + _run(MARCA_2, negrita=True, tam=24, color=AZUL)), lado),
        _celda(_p(_run("Salidas de piezas", negrita=True, tam=26, color=TEXTO, mayus=True, espaciado=10), alinear="center"), centro),
        _celda(_p(_run("Fecha: ", negrita=True, tam=16, color=TEXTO) + _run(fecha, tam=16, color=TEXTO), alinear="right")
               + _p(_run("Hora: ", negrita=True, tam=16, color=TEXTO) + _run(hora, tam=16, color=TEXTO), alinear="right"), lado),
    ])])

    def dato(etiqueta, valor):
        return _p(_run(f"{etiqueta}: ", negrita=True, tam=16, color=TEXTO, mayus=True) + _run(valor, tam=16, color=TEXTO), despues=60)
    mitad = ANCHO // 2
    izq = "".join(dato(e, v) for e, v in filtros[0::2])
    der = "".join(dato(e, v) for e, v in filtros[1::2])
    datos = _tabla([mitad, mitad], [_fila([_celda(izq, mitad, vertical="top"), _celda(der, mitad, vertical="top")])])

    assert sum(ANCHOS) == ANCHO
    mar = (("top", 60), ("left", 40), ("bottom", 60), ("right", 40))
    cab = _borde("top", tam=6, color=NEGRO) + _borde("bottom", tam=6, color=NEGRO)
    # La columna del cliente lleva más aire a la izquierda para no pegarse al total
    mar_i = lambda i: (("top", 60), ("left", 240 if i == 7 else 40), ("bottom", 60), ("right", 40))
    filas = [_fila([_celda(_p(_run(t, negrita=True, tam=16, color=TEXTO, mayus=True), alinear=a), w, bordes=cab, margenes=mar_i(i))
                    for i, ((t, a), w) in enumerate(zip(TITULOS, ANCHOS))], encabezado=True)]
    fina = _borde("bottom")
    hay = False
    for m in salidas:
        hay = True
        v = getattr(m, "venta", None)
        nombre = v.producto_nombre if v else m.producto.nombre
        valores = [
            (_run(m.fecha.astimezone().strftime("%d/%m/%Y %H:%M"), tam=17, color=TEXTO), "left"),
            (_run(nombre, tam=17, color=TEXTO) + (_run(f"  {m.nota}", tam=15, color=GRIS) if (not v and m.nota) else ""), "left"),
            (_run(m.producto.sku or "—", tam=17, color=TEXTO), "left"),
            (_run(str(m.cantidad), tam=17, color=TEXTO), "right"),
            (_run(v.get_metodo_display() if v else "Retiro", tam=17, color=TEXTO if v else GRIS), "left"),
            (_run(_n(v.precio_unitario) if v else "—", tam=17, color=TEXTO), "right"),
            (_run(_n(v.total) if v else "—", negrita=True, tam=17, color=TEXTO), "right"),
            (_run(v.cliente.nombre if v else "—", tam=17, color=TEXTO), "left"),
            (_run((v.vendedor_nombre if v and v.vendedor_nombre else (m.usuario.get_username() if m.usuario else "—")), tam=17, color=TEXTO), "left"),
        ]
        filas.append(_fila([_celda(_p(r, alinear=a), w, bordes=fina, margenes=mar_i(i)) for i, ((r, a), w) in enumerate(zip(valores, ANCHOS))]))
    if hay:
        tabla = _tabla(ANCHOS, filas)
    else:
        tabla = _tabla(ANCHOS, filas[:1]) + _p(_run("No hay salidas con estos filtros.", tam=18, color=GRIS), antes=200)

    ancho_t = 6000
    def linea(texto, valor, *, fuerte=False, gris=False, ultima=False):
        color = GRIS if gris else TEXTO
        tam = 22 if fuerte else 18
        bordes = (_borde("top", tam=8, color=NEGRO) + _borde("bottom", tam=8, color=NEGRO)) if fuerte else _borde("bottom")
        return _fila([
            _celda(_p(_run(texto, negrita=fuerte, tam=tam, color=color), mantener=not ultima), 4000, bordes=bordes, margenes=mar),
            _celda(_p(_run(valor, negrita=True, tam=tam, color=color), alinear="right", mantener=not ultima), ancho_t - 4000, bordes=bordes, margenes=mar),
        ])
    n = resumen["n_ventas"]
    totales = _tabla([4000, ancho_t - 4000], [
        linea("Total en efectivo", f"Bs {_n(resumen['efectivo'])}"),
        linea("Total por QR", f"Bs {_n(resumen['qr'])}"),
        linea("Total fiado (por cobrar)", f"Bs {_n(resumen['fiado'])}"),
        linea(f"Total vendido ({n} venta{'s' if n != 1 else ''})", f"Bs {_n(resumen['total'])}", fuerte=True),
        linea("Piezas retiradas sin venta", str(resumen["piezas_retiro"]), gris=True),
        linea("Piezas que salieron en total", str(resumen["piezas"]), gris=True, ultima=True),
    ]).replace("<w:tblPr>", '<w:tblPr><w:jc w:val="right"/>', 1)

    cuerpo = (encabezado + _p(despues=60, linea_abajo=8) + _p(despues=60) + datos + _p(despues=60, linea_abajo=8)
              + _p(despues=120) + tabla + _p(despues=200) + totales + _p(""))
    seccion = ('<w:sectPr><w:footerReference w:type="default" r:id="rIdPie"/>'
               '<w:pgSz w:w="15840" w:h="12240" w:orient="landscape"/>'
               '<w:pgMar w:top="800" w:right="720" w:bottom="900" w:left="720" w:header="400" w:footer="400" w:gutter="0"/></w:sectPr>')
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f"<w:document {_W} {_R} {_DIBUJO}><w:body>{cuerpo}{seccion}</w:body></w:document>")


def _pie(generado):
    campo = lambda cod: (f'<w:fldSimple w:instr=" {cod} "><w:r><w:rPr><w:color w:val="{GRIS}"/><w:sz w:val="16"/></w:rPr>'
                         f'<w:t>1</w:t></w:r></w:fldSimple>')
    texto = lambda s: _run(s, tam=16, color=GRIS)
    parrafo = (
        '<w:p><w:pPr><w:pStyle w:val="Footer"/>'
        f'<w:pBdr><w:top w:val="single" w:sz="4" w:space="6" w:color="{LINEA_FINA}"/></w:pBdr>'
        f'<w:tabs><w:tab w:val="clear" w:pos="4680"/><w:tab w:val="clear" w:pos="9360"/><w:tab w:val="right" w:pos="{ANCHO}"/></w:tabs>'
        "</w:pPr>"
        + texto(f"{MARCA} · Salidas de piezas · Generado el {generado}")
        + "<w:r><w:tab/></w:r>" + texto("Página ") + campo("PAGE") + texto(" de ") + campo("NUMPAGES")
        + "</w:p>"
    )
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {_W} {_R}>{parrafo}</w:ftr>'


def salidas_docx(salidas, resumen, filtros, generado, creada_iso):
    """Bytes del .docx. `salidas`: movimientos de salida (con producto, venta y cliente ya cargados)."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _TIPOS)
        z.writestr("_rels/.rels", _RELACIONES)
        z.writestr("word/document.xml", _documento(salidas, resumen, filtros, generado))
        z.writestr("word/_rels/document.xml.rels", _RELACIONES_DOCUMENTO)
        z.writestr("word/styles.xml", _ESTILOS)
        z.writestr("word/footer1.xml", _pie(generado))
        z.writestr("word/media/logo.png", LOGO_PNG)
        z.writestr("docProps/core.xml", _propiedades("Salidas de piezas", creada_iso))
    return memoria.getvalue()
