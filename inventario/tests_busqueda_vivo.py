"""Búsqueda en vivo (?partial=1): devuelve solo los trozos de pantalla que cambian."""
import json

from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import CajaMovimiento, Categoria, Cliente, Movimiento, Producto, Reposicion
from .roles import GRUPO_TECNICO


class VivoBase(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre="Pantallas", es_tecnica=True)
        self.pova = Producto.objects.create(nombre="Tecno Pova5", sku="TP-5", categoria=self.cat, precio_compra=1, precio_venta=2)
        Producto.objects.create(nombre="Pantalla Samsung A10", categoria=self.cat, precio_compra=1, precio_venta=2)
        self.admin = User.objects.create_user("adm", password="x", is_staff=True)
        self.tec = User.objects.create_user("tec", password="x")
        self.tec.groups.add(Group.objects.get_or_create(name=GRUPO_TECNICO)[0])
        self.client.force_login(self.admin)

    def partial(self, url, **params):
        r = self.client.get(url, {**params, "partial": "1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/json")
        return json.loads(r.content)


class ProductosVivoTests(VivoBase):
    def test_devuelve_acciones_y_resultados(self):
        d = self.partial("/productos/", q="pova-5")
        self.assertEqual(set(d), {"acciones", "resultados"})
        self.assertIn("Tecno Pova5", d["resultados"])
        self.assertNotIn("Samsung", d["resultados"])
        self.assertIn("Limpiar", d["acciones"])                       # hay filtro: se ofrece limpiar
        self.assertNotIn("Limpiar", self.partial("/productos/")["acciones"])

    def test_filtros_de_categoria_y_estado_tambien_funcionan_en_vivo(self):
        otra = Categoria.objects.create(nombre="Otra")
        d = self.partial("/productos/", categoria=otra.pk)
        self.assertNotIn("Pova5", d["resultados"])
        self.assertNotIn("Samsung", d["resultados"])

    def test_la_pagina_completa_trae_los_contenedores_y_el_enlace_de_paginar_es_en_vivo(self):
        for i in range(15):
            Producto.objects.create(nombre=f"Relleno {i}", categoria=self.cat, precio_compra=1, precio_venta=2)
        r = self.client.get("/productos/")
        self.assertContains(r, 'id="resultados"')
        self.assertContains(r, 'id="acciones"')
        self.assertContains(r, 'name="q"')
        self.assertContains(r, "data-vivo href=\"?page=2\"")


class ClientesVivoTests(VivoBase):
    def test_devuelve_pastillas_y_resultados(self):
        Cliente.objects.create(nombre="Juan Pérez", telefono="71234567")
        Cliente.objects.create(nombre="Ana Soto", telefono="68889999")
        d = self.partial("/usuarios/", q="7123 4567")
        self.assertEqual(set(d), {"pastillas", "resultados"})
        self.assertIn("Juan Pérez", d["resultados"])
        self.assertNotIn("Ana Soto", d["resultados"])
        self.assertIn("data-vivo", d["pastillas"])

    def test_la_pagina_completa_trae_los_contenedores(self):
        r = self.client.get("/usuarios/")
        for ident in ('id="resultados"', 'id="pastillas"', 'id="q"', 'name="ver"'):
            self.assertContains(r, ident)


class MovimientosVivoTests(VivoBase):
    def test_inventario_devuelve_resumen_pestanas_acciones_y_resultados(self):
        Movimiento.objects.create(producto=self.pova, tipo=Movimiento.ENTRADA, cantidad=4, usuario=self.admin, nota="x")
        d = self.partial("/movimientos/", q="pova 5")
        self.assertEqual(set(d), {"resumen", "pestanas", "acciones", "resultados"})
        self.assertIn("Tecno Pova5", d["resultados"])
        self.assertIn("Limpiar", d["acciones"])
        self.assertIn("Inventario", d["pestanas"])

    def test_caja_devuelve_los_mismos_trozos(self):
        cli = Cliente.objects.create(nombre="Marcelo Quispe")
        CajaMovimiento.objects.create(caja=CajaMovimiento.TECNICO, monto=50, concepto="Cobro", origen=CajaMovimiento.REPARACION,
                                      usuario=self.admin, cliente=cli)
        d = self.partial("/movimientos/", vista="caja", q="marselo")
        self.assertEqual(set(d), {"resumen", "pestanas", "acciones", "resultados"})
        self.assertIn("Cobro", d["resultados"])                         # la fila del cliente encontrado con un error
        self.assertIn(f"/usuarios/clientes/{cli.pk}/", d["resultados"])
        otro = self.partial("/movimientos/", vista="caja", q="zzzzzz")
        self.assertNotIn("Cobro", otro["resultados"])

    def test_las_pestanas_llevan_las_fechas_elegidas(self):
        d = self.partial("/movimientos/", desde="2026-01-01", hasta="2026-01-31")
        self.assertIn("desde=2026-01-01", d["pestanas"])

    def test_la_pagina_completa_trae_los_contenedores(self):
        r = self.client.get("/movimientos/")
        for ident in ('id="resumen"', 'id="pestanas"', 'id="acciones"', 'id="resultados"', 'id="q"'):
            self.assertContains(r, ident)


class ReposicionVivoTests(VivoBase):
    def test_devuelve_chips_y_candidatos_con_los_formularios_de_agregar(self):
        lista = Reposicion.objects.create(creado_por=self.admin)
        d = self.partial(f"/reposicion/{lista.pk}/", q="pova5")
        self.assertEqual(set(d), {"chips", "candidatos"})
        self.assertIn("Tecno Pova5", d["candidatos"])
        self.assertIn("csrfmiddlewaretoken", d["candidatos"])         # se puede agregar sin recargar la página
        self.assertIn(f"/reposicion/{lista.pk}/agregar/", d["candidatos"])
        self.assertIn("data-vivo", d["chips"])

    def test_una_lista_cerrada_no_ofrece_buscador_en_vivo(self):
        lista = Reposicion.objects.create(creado_por=self.admin, estado=Reposicion.CANCELADA)
        r = self.client.get(f"/reposicion/{lista.pk}/", {"partial": "1"})
        self.assertEqual(r["Content-Type"], "text/html; charset=utf-8")      # página normal, sin JSON

    def test_el_tecnico_solo_ve_productos_tecnicos_tambien_en_vivo(self):
        otra = Categoria.objects.create(nombre="Accesorios", es_tecnica=False)
        Producto.objects.create(nombre="Cable Pova", categoria=otra, precio_compra=1, precio_venta=2)
        lista = Reposicion.objects.create(creado_por=self.tec)
        self.client.force_login(self.tec)
        d = self.partial(f"/reposicion/{lista.pk}/", q="pova")
        self.assertIn("Tecno Pova5", d["candidatos"])
        self.assertNotIn("Cable Pova", d["candidatos"])
