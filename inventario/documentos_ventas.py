"""Reporte de ventas en Word (.docx), armado a mano (sin dependencias), con el mismo estilo que la lista de reposición.

Hoja horizontal: encabezado con logo, datos del filtro, una fila por venta y los totales al final.
"""
import base64
import io
import re
import zipfile
from xml.sax.saxutils import escape

from .marca import MARCA, MARCA_1, MARCA_2

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

AZUL = "2563EB"          # color de la marca (solo el logo y el nombre)
TEXTO = "111827"
GRIS = "6B7280"
LINEA_FINA = "D9DEE5"    # separador entre filas
NEGRO = "000000"

ANCHO = 14400            # ancho útil: carta horizontal (11") con márgenes de 0,5"
LOGO_EMU = 520000        # tamaño del logo (~1,4 cm)

# Logo del sistema (el chip azul de la barra lateral), PNG de 96x96 px
LOGO_PNG = base64.b64decode(
    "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"
)

_INVALIDOS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_DIBUJO = ('xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
           'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
           'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def clave_natural(texto):
    """Orden humano: 'A3' antes que 'A10', sin distinguir mayúsculas ni tildes."""
    normal = str(texto).lower().translate(str.maketrans("áàäâéèëêíìïîóòöôúùüûñ", "aaaaeeeeiiiioooouuuun"))
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", normal)]


# ------------------------------- piezas de XML -------------------------------
def _t(texto):
    return escape(_INVALIDOS.sub("", str(texto)))


def _run(texto, *, negrita=False, tam=None, color=None, mayus=False, espaciado=None, tachado=False):
    props = ""
    if tachado:
        props += "<w:strike/>"
    if negrita:
        props += "<w:b/><w:bCs/>"
    if mayus:
        props += "<w:caps/>"
    if color:
        props += f'<w:color w:val="{color}"/>'
    if espaciado:
        props += f'<w:spacing w:val="{espaciado}"/>'
    if tam:
        props += f'<w:sz w:val="{tam}"/><w:szCs w:val="{tam}"/>'
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{_t(texto)}</w:t></w:r>'


def _p(runs="", *, alinear=None, antes=0, despues=0, linea_abajo=None, mantener=False):
    props = "<w:keepNext/>" if mantener else ""
    if linea_abajo:
        props += f'<w:pBdr><w:bottom w:val="single" w:sz="{linea_abajo}" w:space="1" w:color="{NEGRO}"/></w:pBdr>'
    props += f'<w:spacing w:before="{antes}" w:after="{despues}"/>'
    if alinear:
        props += f'<w:jc w:val="{alinear}"/>'
    return f"<w:p><w:pPr>{props}</w:pPr>{runs}</w:p>"


def _borde(lado, *, tam=4, color=LINEA_FINA):
    return f'<w:{lado} w:val="single" w:sz="{tam}" w:space="0" w:color="{color}"/>'


def _celda(parrafos, ancho, *, bordes="", vertical="center", margenes=None):
    props = f'<w:tcW w:w="{ancho}" w:type="dxa"/>'
    if bordes:
        props += f"<w:tcBorders>{bordes}</w:tcBorders>"
    if margenes:
        props += "<w:tcMar>" + "".join(f'<w:{l} w:w="{v}" w:type="dxa"/>' for l, v in margenes) + "</w:tcMar>"
    props += f'<w:vAlign w:val="{vertical}"/>'
    return f"<w:tc><w:tcPr>{props}</w:tcPr>{parrafos}</w:tc>"


def _fila(celdas, *, encabezado=False):
    trpr = "<w:cantSplit/>" + ("<w:tblHeader/>" if encabezado else "")
    return f"<w:tr><w:trPr>{trpr}</w:trPr>{''.join(celdas)}</w:tr>"


def _tabla(columnas, filas, *, margenes=(("top", 0), ("left", 0), ("bottom", 0), ("right", 0))):
    cm = "".join(f'<w:{l} w:w="{v}" w:type="dxa"/>' for l, v in margenes)
    props = (f'<w:tblW w:w="{sum(columnas)}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
             f"<w:tblCellMar>{cm}</w:tblCellMar>")
    grid = "".join(f'<w:gridCol w:w="{c}"/>' for c in columnas)
    return f"<w:tbl><w:tblPr>{props}</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{''.join(filas)}</w:tbl>"


def _logo():
    return (
        '<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{LOGO_EMU}" cy="{LOGO_EMU}"/><wp:docPr id="1" name="Logo" descr="{_t(MARCA)}"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{LOGO_EMU}" cy="{LOGO_EMU}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
    )



# ------------------------------- el reporte -------------------------------
def _n(valor):
    return f"{valor:,.2f}"


def _documento(ventas, resumen, filtros, generado):
    fecha, _, hora = generado.partition(" ")
    lado = 3000
    centro = ANCHO - 2 * lado
    encabezado = _tabla([lado, centro, lado], [_fila([
        _celda(_p(_logo() + _run("  " + MARCA_1.rstrip() + " ", negrita=True, tam=24, color=TEXTO) + _run(MARCA_2, negrita=True, tam=24, color=AZUL)), lado),
        _celda(_p(_run("Reporte de ventas", negrita=True, tam=26, color=TEXTO, mayus=True, espaciado=10), alinear="center"), centro),
        _celda(_p(_run("Fecha: ", negrita=True, tam=16, color=TEXTO) + _run(fecha, tam=16, color=TEXTO), alinear="right")
               + _p(_run("Hora: ", negrita=True, tam=16, color=TEXTO) + _run(hora, tam=16, color=TEXTO), alinear="right"), lado),
    ])])

    # Datos del filtro aplicado, en dos columnas, entre dos líneas negras
    def dato(etiqueta, valor):
        return _p(_run(f"{etiqueta}: ", negrita=True, tam=16, color=TEXTO, mayus=True) + _run(valor, tam=16, color=TEXTO), despues=60)
    mitad = ANCHO // 2
    izq = "".join(dato(e, v) for e, v in filtros[0::2])
    der = "".join(dato(e, v) for e, v in filtros[1::2])
    datos = _tabla([mitad, mitad], [_fila([_celda(izq, mitad, vertical="top"), _celda(der, mitad, vertical="top")])])

    anchos = [1900, 3700, 1700, 1900, 1100, 1300, 1300, 1500]
    assert sum(anchos) == ANCHO
    mar = (("top", 60), ("left", 40), ("bottom", 60), ("right", 40))
    cab = _borde("top", tam=6, color=NEGRO) + _borde("bottom", tam=6, color=NEGRO)
    titulos = [("Fecha y hora", "left"), ("Producto", "left"), ("SKU", "left"), ("Vendedor", "left"),
               ("Pago", "left"), ("Precio (Bs)", "right"), ("Rebaja (Bs)", "right"), ("Total (Bs)", "right")]
    filas = [_fila([_celda(_p(_run(t, negrita=True, tam=16, color=TEXTO, mayus=True), alinear=a), w, bordes=cab, margenes=mar)
                    for (t, a), w in zip(titulos, anchos)], encabezado=True)]
    fina = _borde("bottom")
    for v in ventas:
        gris = TEXTO if not v.devuelta else GRIS
        producto = _run(v.producto, tam=17, color=gris, tachado=v.devuelta)
        if v.devuelta:
            producto += _run(f"  Devuelta: {v.motivo_devolucion}", tam=15, color=GRIS)
        valores = [
            (_run(v.fecha.astimezone().strftime("%d/%m/%Y %H:%M"), tam=17, color=gris), "left"),
            (producto, "left"),
            (_run(v.sku or "—", tam=17, color=gris), "left"),
            (_run(v.vendedor_nombre, tam=17, color=gris), "left"),
            (_run(v.get_metodo_display(), tam=17, color=gris), "left"),
            (_run(_n(v.precio), tam=17, color=gris, tachado=v.devuelta), "right"),
            (_run(_n(v.descuento) if v.descuento else "—", tam=17, color=gris, tachado=v.devuelta), "right"),
            (_run(_n(v.total), negrita=True, tam=17, color=gris, tachado=v.devuelta), "right"),
        ]
        filas.append(_fila([_celda(_p(r, alinear=a), w, bordes=fina, margenes=mar) for (r, a), w in zip(valores, anchos)]))
    if ventas:
        tabla = _tabla(anchos, filas)
    else:
        tabla = _tabla(anchos, filas[:1]) + _p(_run("No hay ventas con estos filtros.", tam=18, color=GRIS), antes=200)

    # Totales al final, alineados a la derecha
    ancho_t = 5600
    def linea(texto, valor, *, fuerte=False, gris=False, ultima=False):
        color = GRIS if gris else TEXTO
        tam = 22 if fuerte else 18
        bordes = (_borde("top", tam=8, color=NEGRO) + _borde("bottom", tam=8, color=NEGRO)) if fuerte else _borde("bottom")
        return _fila([
            _celda(_p(_run(texto, negrita=fuerte, tam=tam, color=color), mantener=not ultima), 3800, bordes=bordes, margenes=mar),
            _celda(_p(_run(valor, negrita=True, tam=tam, color=color), alinear="right", mantener=not ultima), ancho_t - 3800, bordes=bordes, margenes=mar),
        ])
    n_dev = resumen["n_dev"]
    totales = _tabla([3800, ancho_t - 3800], [
        linea("Total en efectivo", f"Bs {_n(resumen['efectivo'])}"),
        linea("Total por QR", f"Bs {_n(resumen['qr'])}"),
        linea("Total en rebajas", f"Bs {_n(resumen['rebajas'])}"),
        linea(f"Total vendido ({resumen['n']} venta{'s' if resumen['n'] != 1 else ''})", f"Bs {_n(resumen['total'])}", fuerte=True),
        linea(f"Devoluciones ({n_dev})", f"Bs {_n(resumen['total_dev'])}", gris=True, ultima=True),
    ])
    totales = totales.replace("<w:tblPr>", '<w:tblPr><w:jc w:val="right"/>', 1)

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
        + texto(f"{MARCA} · Reporte de ventas · Generado el {generado}")
        + "<w:r><w:tab/></w:r>" + texto("Página ") + campo("PAGE") + texto(" de ") + campo("NUMPAGES")
        + "</w:p>"
    )
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {_W} {_R}>{parrafo}</w:ftr>'


def ventas_docx(ventas, resumen, filtros, generado, creada_iso):
    """Bytes del .docx. `ventas`: iterable de VentaMostrador (ya filtradas y ordenadas);
    `resumen`: totales (ver ventas._resumen); `filtros`: lista de (etiqueta, valor) que se muestra arriba."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _TIPOS)
        z.writestr("_rels/.rels", _RELACIONES)
        z.writestr("word/document.xml", _documento(list(ventas), resumen, filtros, generado))
        z.writestr("word/_rels/document.xml.rels", _RELACIONES_DOCUMENTO)
        z.writestr("word/styles.xml", _ESTILOS)
        z.writestr("word/footer1.xml", _pie(generado))
        z.writestr("word/media/logo.png", LOGO_PNG)
        z.writestr("docProps/core.xml", _propiedades("Reporte de ventas", creada_iso))
    return memoria.getvalue()


_ESTILOS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {_W}>
  <w:docDefaults>
    <w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:eastAsia="Arial" w:cs="Arial"/><w:color w:val="{TEXTO}"/><w:sz w:val="18"/><w:szCs w:val="18"/><w:lang w:val="es-ES" w:eastAsia="es-ES" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>
    <w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
  <w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/>
    <w:pPr><w:tabs><w:tab w:val="center" w:pos="4680"/><w:tab w:val="right" w:pos="9360"/></w:tabs></w:pPr></w:style>
  <w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/>
    <w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>"""

_TIPOS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""

_RELACIONES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

_RELACIONES_DOCUMENTO = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdEstilos" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rIdPie" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
  <Relationship Id="rIdLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/>
</Relationships>"""

def _propiedades(titulo, creada_iso):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{_t(titulo)}</dc:title><dc:creator>{_t(MARCA)}</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{creada_iso}</dcterms:created></cp:coreProperties>')

