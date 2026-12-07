"""Ventas de mostrador.

- Encargado de ventas (cuenta del celular): inicia la jornada, vende en el punto de venta y ve su historial,
  desde donde puede devolver una venta indicando el motivo. No ve nada más del sistema.
- Los vendedores son cuentas de Personal con rol Encargado de ventas: al iniciar la jornada se marca quiénes atienden.
- Administrador: ve todas las ventas (Ventas) con sus totales, filtra y puede devolver.

El dinero de cada venta entra a la caja de productos (Movimientos > Caja). Al devolverla, esa entrada se quita.
"""
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .busqueda import buscar
from .documentos_ventas import DOCX_MIME, ventas_docx
from .models import CajaMovimiento, Cliente, Jornada, Movimiento, Producto, Venta, VentaMostrador
from .roles import ADMIN, GRUPO_VENTAS, VENTAS, rol_de, rol_requerido, solo_admin

def solo_ventas(vista):
    """Solo cuentas de encargado de ventas. Un administrador que entre aquí va a la lista general de ventas."""
    protegida = rol_requerido(VENTAS)(vista)

    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        if request.user.is_authenticated and rol_de(request.user) == ADMIN:
            return redirect("ventas_lista")
        return protegida(request, *args, **kwargs)
    return envuelta


admin_o_ventas = rol_requerido(ADMIN, VENTAS)
CERO = Decimal("0")
User = get_user_model()


def _encargados():
    """Cuentas activas con rol Encargado de ventas: los que se pueden marcar como vendedores de la jornada."""
    return User.objects.filter(is_active=True, groups__name=GRUPO_VENTAS).distinct().order_by("first_name", "username")


def _nombre(usuario):
    return usuario.first_name or usuario.get_username()


def _dinero(texto, campo):
    """'12,5' o '12.50' -> Decimal con 2 decimales. Lanza ValueError con un mensaje claro."""
    try:
        valor = Decimal(str(texto or "0").strip().replace(",", ".")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"El {campo} no es un número válido.")
    if not valor.is_finite() or valor < 0 or valor > Decimal("99999999"):
        raise ValueError(f"El {campo} no es válido.")
    return valor


def _jornada_abierta(usuario):
    return Jornada.objects.filter(usuario=usuario, fin__isnull=True).order_by("-inicio").first()


def _resumen(ventas):
    """Totales de las ventas vigentes (las devueltas no cuentan) y cantidad de devoluciones."""
    vigentes = ventas.filter(devuelta=False)
    por_metodo = {r["metodo"]: r["t"] for r in vigentes.values("metodo").annotate(t=Sum("total")).order_by()}
    devueltas = ventas.filter(devuelta=True).aggregate(n=Count("pk"), t=Sum("total"))
    rebajas = vigentes.aggregate(t=Sum("descuento"))["t"] or CERO
    efectivo = por_metodo.get(VentaMostrador.EFECTIVO, CERO)
    qr = por_metodo.get(VentaMostrador.QR, CERO)
    return {
        "total": efectivo + qr, "efectivo": efectivo, "qr": qr,
        "n": vigentes.count(), "n_dev": devueltas["n"], "total_dev": devueltas["t"] or CERO, "rebajas": rebajas,
    }


def _volver(request, por_defecto):
    destino = request.POST.get("next", "")
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        return redirect(destino)
    return redirect(por_defecto)


# ============================== Encargado de ventas ==============================
@solo_ventas
def ventas_panel(request):
    """Inicio de jornada y punto de venta en una sola pantalla."""
    jornada = _jornada_abierta(request.user)
    contexto = {"es_ventas": True, "jornada": jornada}
    if jornada:
        contexto.update({
            "vendedores": jornada.vendedores.order_by("first_name", "username"),
            "disponibles": _encargados().exclude(pk__in=jornada.vendedores.values("pk")),
            "ultimas": jornada.ventas.order_by("-fecha", "-pk")[:5],
        })
    else:
        contexto["vendedores"] = _encargados()
    return render(request, "ventas/panel.html", contexto)


@solo_ventas
@require_POST
def jornada_iniciar(request):
    if _jornada_abierta(request.user):
        return redirect("ventas_panel")
    elegidos = list(_encargados().filter(pk__in=[v for v in request.POST.getlist("vendedores") if v.isdigit()]))
    if not elegidos:
        messages.error(request, "Elige al menos a una persona que trabaja hoy.")
        return redirect("ventas_panel")
    with transaction.atomic():
        jornada = Jornada.objects.create(usuario=request.user)
        jornada.vendedores.set(elegidos)
    messages.success(request, "Jornada iniciada. ¡Ya puedes vender!")
    return redirect("ventas_panel")


@solo_ventas
@require_POST
def jornada_agregar(request):
    """Suma a la jornada en curso a otros encargados de ventas (por ejemplo, cuando llegan más tarde)."""
    jornada = _jornada_abierta(request.user)
    if not jornada:
        messages.error(request, "Primero inicia la jornada.")
        return redirect("ventas_panel")
    nuevos = list(_encargados().filter(pk__in=[x for x in request.POST.getlist("vendedores") if x.isdigit()]))
    if not nuevos:
        messages.error(request, "Elige a quién quieres añadir.")
    else:
        jornada.vendedores.add(*nuevos)
        messages.success(request, "Añadido a la jornada: " + ", ".join(_nombre(u) for u in nuevos) + ".")
    return _volver(request, "ventas_panel")


@solo_ventas
@require_POST
def jornada_terminar(request):
    jornada = _jornada_abierta(request.user)
    if not jornada:
        return redirect("ventas_panel")
    jornada.fin = timezone.now()
    jornada.save(update_fields=["fin"])
    messages.success(request, "Jornada terminada. ¡Buen trabajo!")
    return redirect("ventas_panel")


@solo_ventas
def ventas_precios(request):
    """Pantallas y sus precios de venta, con el mismo buscador del sistema (solo lectura: sin costos ni ganancias)."""
    q = request.GET.get("q", "").strip()
    productos = Producto.objects.filter(activo=True).select_related("categoria").prefetch_related("imagenes")
    productos = buscar(productos, q, ("nombre", "sku", "categoria__nombre", "descripcion"))
    pagina = Paginator(productos.order_by("_aprox", "nombre"), 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    for k in ("page", "partial"):
        params.pop(k, None)
    jornada = _jornada_abierta(request.user)
    contexto = {"es_ventas": True, "page_obj": pagina, "q": q, "qs": params.urlencode(), "hay_filtros": bool(q),
                "jornada": jornada, "vendedores": jornada.vendedores.order_by("first_name", "username") if jornada else []}
    if request.GET.get("partial"):   # búsqueda en vivo
        return JsonResponse({"resultados": render_to_string("ventas/_precios_resultados.html", contexto, request)})
    return render(request, "ventas/precios.html", contexto)


@solo_ventas
def producto_por_codigo(request):
    """Lector de código de barras: busca el producto por su SKU y devuelve nombre y precio de venta."""
    codigo = request.GET.get("codigo", "").strip()
    producto = Producto.objects.filter(sku__iexact=codigo, activo=True).first() if codigo else None
    if not producto:
        return JsonResponse({"encontrado": False}, status=404)
    return JsonResponse({"encontrado": True, "nombre": producto.nombre, "sku": producto.sku, "precio": f"{producto.precio_venta:.2f}"})


@solo_ventas
@require_POST
def ventas_retirar(request, pk):
    """El encargado retira una pieza para un cliente registrado: sale del inventario y queda como venta
    (efectivo, QR o fiado), a nombre del encargado que la hizo. Mismas reglas de caja que el retiro del técnico."""
    destino = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = reverse("ventas_precios")

    jornada = _jornada_abierta(request.user)
    if not jornada:
        messages.error(request, "Primero inicia la jornada.")
        return redirect("ventas_panel")

    try:
        cantidad = int(request.POST.get("cantidad", ""))
    except ValueError:
        cantidad = 0
    metodo = request.POST.get("metodo", "")
    nota = " ".join(request.POST.get("nota", "").split())[:150]
    cliente_id = request.POST.get("cliente", "")
    cliente = Cliente.objects.filter(pk=int(cliente_id), activo=True).first() if cliente_id.isdigit() else None

    vendedores = jornada.vendedores.all()
    vendedor = vendedores.filter(pk=request.POST.get("vendedor") or 0).first() if vendedores.exists() else None

    if cantidad < 1:
        messages.error(request, "Indica una cantidad de al menos 1.")
    elif metodo not in (Venta.EFECTIVO, Venta.QR, Venta.FIADO):
        messages.error(request, "Elige la forma de pago: efectivo, QR o fiado.")
    elif cliente is None:
        messages.error(request, "Elige el cliente que se lleva la pieza.")
    elif vendedores.exists() and vendedor is None:
        messages.error(request, "Elige qué encargado de ventas hizo el retiro.")
    else:
        try:
            precio_texto = request.POST.get("precio", "").strip()
            precio = _dinero(precio_texto, "precio") if precio_texto else None
        except ValueError as e:
            messages.error(request, str(e))
            return redirect(destino)
        with transaction.atomic():
            # Bloquea el producto para que dos retiros a la vez no dejen el stock en negativo
            producto = get_object_or_404(Producto.objects.select_for_update().select_related("categoria"), pk=pk, activo=True)
            precio = producto.precio_venta if precio is None else precio
            if cantidad > producto.stock:
                messages.error(request, f"Solo hay {producto.stock} unidad(es) de “{producto.nombre}”.")
                return redirect(destino)
            quien = _nombre(vendedor or request.user)
            etiqueta = dict(Venta.METODOS)[metodo]
            caja = CajaMovimiento.TECNICO if producto.categoria.es_tecnica else CajaMovimiento.PRODUCTOS
            nombre_caja = dict(CajaMovimiento.CAJAS)[caja].lower()
            movimiento = Movimiento.objects.create(
                producto=producto, tipo=Movimiento.SALIDA, cantidad=cantidad, usuario=request.user,
                nota=f"Venta a {cliente.nombre} ({etiqueta}) · Vendedor: {quien}" + (f": {nota}" if nota else ""),
            )
            total = (precio * cantidad).quantize(Decimal("0.01"))
            venta = Venta.objects.create(
                cliente=cliente, producto=producto, producto_nombre=producto.nombre, cantidad=cantidad,
                precio_unitario=precio, costo_unitario=producto.precio_compra, total=total, metodo=metodo,
                caja=caja, movimiento=movimiento, usuario=request.user, nota=nota,
                vendedor=vendedor, vendedor_nombre=quien,
            )
            if metodo != Venta.FIADO:   # fiado no entra a caja hasta que el cliente pague
                CajaMovimiento.objects.create(
                    caja=caja, metodo=metodo, monto=total, origen=CajaMovimiento.VENTA,
                    concepto=f"Venta: {cantidad} × {producto.nombre} a {cliente.nombre}"[:200],
                    usuario=request.user, venta=venta, cliente=cliente,
                )
                aviso = f"Se registraron Bs {total:.2f} ({etiqueta.lower()})."
            else:
                aviso = f"Quedó fiado: {cliente.nombre} debe ahora Bs {cliente.deuda:.2f}."
            messages.success(request, f"Retiraste {cantidad} × “{producto.nombre}” para {cliente.nombre}, vendido por {quien}. {aviso} Quedan {producto.stock}.")
    return redirect(destino)


@solo_ventas
@require_POST
def venta_crear(request):
    jornada = _jornada_abierta(request.user)
    if not jornada:
        messages.error(request, "Primero inicia la jornada.")
        return redirect("ventas_panel")

    producto = request.POST.get("producto", "").strip()[:200]
    cliente = request.POST.get("cliente", "").strip()[:120]
    metodo = request.POST.get("metodo", "")
    try:
        precio = _dinero(request.POST.get("precio"), "precio")
        descuento = _dinero(request.POST.get("descuento") or "0", "descuento")
        if not producto:
            raise ValueError("Escribe el producto o servicio.")
        if precio <= 0:
            raise ValueError("El precio debe ser mayor a cero.")
        if descuento >= precio:
            raise ValueError("El descuento no puede ser igual o mayor al precio.")
        if metodo not in (VentaMostrador.EFECTIVO, VentaMostrador.QR):
            raise ValueError("Elige efectivo o QR.")
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("ventas_panel")

    # Quién vendió: debe ser alguien marcado en la jornada (si por algo no hay nadie, se usa la cuenta del celular).
    vendedores = jornada.vendedores.all()
    vendedor = None
    if vendedores.exists():
        vendedor = vendedores.filter(pk=request.POST.get("vendedor") or 0).first()
        if not vendedor:
            messages.error(request, "Elige quién hizo la venta.")
            return redirect("ventas_panel")
    vendedor_nombre = _nombre(vendedor or request.user)

    # SKU solo si es de un producto real (lo manda la pantalla al escanear; aquí se confirma que existe)
    sku = request.POST.get("sku", "").strip()[:50]
    sku = (Producto.objects.filter(sku__iexact=sku).values_list("sku", flat=True).first() or "") if sku else ""

    total = precio - descuento
    with transaction.atomic():
        ahora = timezone.now()
        caja = CajaMovimiento.objects.create(
            caja=CajaMovimiento.PRODUCTOS, metodo=metodo, monto=total, origen=CajaMovimiento.MOSTRADOR,
            concepto=f"Venta: {producto}"[:200], usuario=request.user, fecha=ahora,
        )
        VentaMostrador.objects.create(
            jornada=jornada, usuario=request.user, vendedor=vendedor, vendedor_nombre=vendedor_nombre,
            cliente=cliente, producto=producto, sku=sku, precio=precio, descuento=descuento, total=total,
            metodo=metodo, fecha=ahora, caja_mov=caja,
        )
    messages.success(request, f"Venta registrada: Bs {total:.2f} ({'QR' if metodo == VentaMostrador.QR else 'efectivo'}).")
    return redirect("ventas_panel")


def _filtrar(request, base, es_admin):
    """Aplica los filtros de la pantalla. Devuelve (ventas filtradas, datos de los filtros)."""
    q = request.GET.get("q", "").strip()
    metodo = request.GET.get("metodo", "")
    estado = request.GET.get("estado", "")
    vendedor = request.GET.get("vendedor", "")
    desde = parse_date(request.GET.get("desde", "") or "")
    hasta = parse_date(request.GET.get("hasta", "") or "")

    ventas = base.select_related("usuario", "devuelta_por")
    if desde:
        ventas = ventas.filter(fecha__date__gte=desde)
    if hasta:
        ventas = ventas.filter(fecha__date__lte=hasta)
    if metodo in (VentaMostrador.EFECTIVO, VentaMostrador.QR):
        ventas = ventas.filter(metodo=metodo)
    else:
        metodo = ""
    if estado == "vigentes":
        ventas = ventas.filter(devuelta=False)
    elif estado == "devueltas":
        ventas = ventas.filter(devuelta=True)
    else:
        estado = ""
    vendedor_obj = None
    if es_admin and vendedor.isdigit():
        vendedor_obj = User.objects.filter(pk=int(vendedor)).first()
        ventas = ventas.filter(vendedor_id=int(vendedor))
    else:
        vendedor = ""
    ventas = buscar(ventas, q, ("producto", "sku", "cliente", "vendedor_nombre"))
    datos = {
        "q": q, "metodo_sel": metodo, "estado_sel": estado, "vendedor_sel": vendedor, "vendedor_obj": vendedor_obj,
        "desde": desde.isoformat() if desde else "", "hasta": hasta.isoformat() if hasta else "",
        "desde_f": desde, "hasta_f": hasta,
        "hay_filtros": bool(q or metodo or estado or vendedor or desde or hasta),
    }
    return ventas, datos


def _listado(request, base, es_admin):
    """Filtra, resume y pagina las ventas. Lo usan el historial del encargado y la lista del administrador."""
    ventas, datos = _filtrar(request, base, es_admin)
    pagina = Paginator(ventas.order_by("-fecha", "-pk"), 15).get_page(request.GET.get("page"))
    params = request.GET.copy()
    for k in ("page", "partial"):
        params.pop(k, None)
    datos.update({"page_obj": pagina, "resumen": _resumen(ventas), "qs": params.urlencode(), "es_admin": es_admin})
    return datos


def _responder(request, contexto, es_admin):
    """Página completa, o solo los trozos que cambian cuando se filtra en vivo."""
    if request.GET.get("partial"):
        trozos = {
            "acciones": render_to_string("ventas/_acciones.html", contexto, request),
            "resultados": render_to_string("ventas/_resultados.html", contexto, request),
        }
        if es_admin:
            trozos["resumen"] = render_to_string("ventas/_resumen.html", contexto, request)
        return JsonResponse(trozos)
    return render(request, "ventas/lista.html", contexto)


@solo_ventas
def ventas_historial(request):
    contexto = _listado(request, VentaMostrador.objects.filter(usuario=request.user), es_admin=False)
    contexto.update({"es_ventas": True})
    return _responder(request, contexto, es_admin=False)


# ============================== Administrador ==============================
@solo_admin
def ventas_lista(request):
    contexto = _listado(request, VentaMostrador.objects.all(), es_admin=True)
    contexto.update({
        "vendedores": User.objects.filter(Q(groups__name=GRUPO_VENTAS) | Q(ventas_como_vendedor__isnull=False)).distinct().order_by("first_name", "username"),
    })
    return _responder(request, contexto, es_admin=True)


@solo_admin
def ventas_word(request):
    """Descarga en Word de lo que se está viendo (mismos filtros), con totales al final."""
    ventas, d = _filtrar(request, VentaMostrador.objects.all(), es_admin=True)
    ventas = ventas.order_by("fecha", "pk")
    if d["desde_f"] and d["hasta_f"]:
        periodo = f"{d['desde_f']:%d/%m/%Y} al {d['hasta_f']:%d/%m/%Y}" if d["desde_f"] != d["hasta_f"] else f"{d['desde_f']:%d/%m/%Y}"
    elif d["desde_f"]:
        periodo = f"desde el {d['desde_f']:%d/%m/%Y}"
    elif d["hasta_f"]:
        periodo = f"hasta el {d['hasta_f']:%d/%m/%Y}"
    else:
        periodo = "todas las fechas"
    vend = d["vendedor_obj"]
    filtros = [
        ("Periodo", periodo),
        ("Vendedor", _nombre(vend) if vend else "Todos"),
        ("Pago", {"EFECTIVO": "Solo efectivo", "QR": "Solo QR"}.get(d["metodo_sel"], "Efectivo y QR")),
        ("Estado", {"vigentes": "Sin devolver", "devueltas": "Devueltas"}.get(d["estado_sel"], "Todas")),
    ]
    if d["q"]:
        filtros.append(("Búsqueda", d["q"]))
    ahora = timezone.localtime()
    contenido = ventas_docx(ventas, _resumen(ventas), filtros, ahora.strftime("%d/%m/%Y %H:%M"), timezone.now().strftime("%Y-%m-%dT%H:%M:%SZ"))
    nombre = f"ventas_{ahora:%Y-%m-%d_%H%M}.docx"
    respuesta = HttpResponse(contenido, content_type=DOCX_MIME)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


# ============================== Devolución (encargado y administrador) ==============================
@admin_o_ventas
@require_POST
def venta_devolver(request, pk):
    es_admin = rol_de(request.user) == ADMIN
    motivo = request.POST.get("motivo", "").strip()[:250]
    por_defecto = "ventas_lista" if es_admin else "ventas_historial"
    if not motivo:
        messages.error(request, "Escribe el motivo de la devolución.")
        return _volver(request, por_defecto)

    with transaction.atomic():
        ventas = VentaMostrador.objects.select_for_update()
        if not es_admin:
            ventas = ventas.filter(usuario=request.user)   # el encargado solo devuelve lo de su cuenta
        venta = get_object_or_404(ventas, pk=pk)
        if venta.devuelta:
            messages.info(request, "Esa venta ya estaba devuelta.")
            return _volver(request, por_defecto)
        venta.devuelta = True
        venta.devuelta_en = timezone.now()
        venta.devuelta_por = request.user
        venta.motivo_devolucion = motivo
        caja, venta.caja_mov = venta.caja_mov, None
        venta.save(update_fields=["devuelta", "devuelta_en", "devuelta_por", "motivo_devolucion", "caja_mov"])
        if caja:
            caja.delete()   # el dinero devuelto deja de contar en la caja de productos
    messages.success(request, f"Venta devuelta: {venta.producto} (Bs {venta.total:.2f}).")
    return _volver(request, por_defecto)
