"""Usuarios > Salidas (administrador): todo lo que sale del inventario.

Cada salida muestra la hora, la pieza, cuántas, cómo se pagó (efectivo, QR o fiado) y a qué precio.
Si la pieza se vendió a un cliente, se muestra su nombre y al tocarlo se abre su ficha.
Las salidas sin venta (por ejemplo, piezas que un técnico retira para una reparación) salen como "Retiro".
Tiene filtros en vivo y descarga en Word de lo que se está viendo.
"""
from decimal import Decimal

from django.core.paginator import Paginator
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.dateparse import parse_date

from .busqueda import buscar
from .documentos_salidas import DOCX_MIME, salidas_docx
from .models import Movimiento, Venta
from .roles import solo_admin

CERO = Decimal("0")
CAMPOS_BUSQUEDA = ("producto__nombre", "producto__sku", "venta__producto_nombre", "venta__cliente__nombre", "nota")


def _filtrar(request):
    """Aplica los filtros de la pantalla. Devuelve (salidas filtradas, datos de los filtros)."""
    q = request.GET.get("q", "").strip()
    pago = request.GET.get("pago", "")
    desde = parse_date(request.GET.get("desde", "") or "")
    hasta = parse_date(request.GET.get("hasta", "") or "")

    salidas = Movimiento.objects.filter(tipo=Movimiento.SALIDA).select_related(
        "producto", "usuario", "venta", "venta__cliente")
    if desde:
        salidas = salidas.filter(fecha__date__gte=desde)
    if hasta:
        salidas = salidas.filter(fecha__date__lte=hasta)
    if pago in (Venta.EFECTIVO, Venta.QR, Venta.FIADO):
        salidas = salidas.filter(venta__metodo=pago)
    elif pago == "retiro":
        salidas = salidas.filter(venta__isnull=True)
    else:
        pago = ""
    salidas = buscar(salidas, q, CAMPOS_BUSQUEDA)
    datos = {
        "q": q, "pago_sel": pago,
        "desde": desde.isoformat() if desde else "", "hasta": hasta.isoformat() if hasta else "",
        "desde_f": desde, "hasta_f": hasta,
        "hay_filtros": bool(q or pago or desde or hasta),
    }
    return salidas, datos


def _resumen(salidas):
    """Totales de lo filtrado: dinero por forma de pago, piezas que salieron y retiros sin venta."""
    base = Movimiento.objects.filter(pk__in=salidas.order_by().values("pk"))
    por_pago = {r["venta__metodo"]: r["t"] or CERO
                for r in base.filter(venta__isnull=False).values("venta__metodo").annotate(t=Sum("venta__total")).order_by()}
    efectivo, qr, fiado = (por_pago.get(m, CERO) for m in (Venta.EFECTIVO, Venta.QR, Venta.FIADO))
    return {
        "efectivo": efectivo, "qr": qr, "fiado": fiado, "total": efectivo + qr + fiado,
        "n_ventas": base.filter(venta__isnull=False).count(),
        "piezas": base.aggregate(t=Sum("cantidad"))["t"] or 0,
        "piezas_retiro": base.filter(venta__isnull=True).aggregate(t=Sum("cantidad"))["t"] or 0,
    }


@solo_admin
def salidas_lista(request):
    salidas, datos = _filtrar(request)
    pagina = Paginator(salidas.order_by("-fecha", "-pk"), 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    for k in ("page", "partial"):
        params.pop(k, None)
    contexto = {"tab": "salidas", "page_obj": pagina, "resumen": _resumen(salidas), "qs": params.urlencode(), **datos}
    if request.GET.get("partial"):   # filtros en vivo: solo los trozos que cambian
        return JsonResponse({
            nombre: render_to_string(f"usuarios/_salidas_{nombre}.html", contexto, request)
            for nombre in ("resumen", "acciones", "resultados")
        })
    return render(request, "usuarios/salidas_lista.html", contexto)


@solo_admin
def salidas_word(request):
    """Descarga en Word de lo que se está viendo (mismos filtros), con los totales al final."""
    salidas, d = _filtrar(request)
    salidas = salidas.order_by("fecha", "pk")
    if d["desde_f"] and d["hasta_f"]:
        periodo = f"{d['desde_f']:%d/%m/%Y} al {d['hasta_f']:%d/%m/%Y}" if d["desde_f"] != d["hasta_f"] else f"{d['desde_f']:%d/%m/%Y}"
    elif d["desde_f"]:
        periodo = f"desde el {d['desde_f']:%d/%m/%Y}"
    elif d["hasta_f"]:
        periodo = f"hasta el {d['hasta_f']:%d/%m/%Y}"
    else:
        periodo = "todas las fechas"
    pagos = {"EFECTIVO": "Solo efectivo", "QR": "Solo QR", "FIADO": "Solo fiado", "retiro": "Solo retiros (sin venta)"}
    filtros = [("Periodo", periodo), ("Pago", pagos.get(d["pago_sel"], "Todos"))]
    if d["q"]:
        filtros.append(("Búsqueda", d["q"]))
    ahora = timezone.localtime()
    contenido = salidas_docx(salidas, _resumen(salidas), filtros, ahora.strftime("%d/%m/%Y %H:%M"),
                             timezone.now().strftime("%Y-%m-%dT%H:%M:%SZ"))
    respuesta = HttpResponse(contenido, content_type=DOCX_MIME)
    respuesta["Content-Disposition"] = f'attachment; filename="salidas_{ahora:%Y-%m-%d_%H%M}.docx"'
    return respuesta
