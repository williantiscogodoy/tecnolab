"""Cada pantalla con buscador debe tolerar espacios, guiones, tildes y errores de ortografía."""
import json

from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import CajaMovimiento, Categoria, Cliente, Movimiento, Producto, Reparacion, Reposicion
from .roles import GRUPO_TECNICO


class Base(TestCase):
    def setUp(self):
        self.tec_cat = Categoria.objects.create(nombre="Pantallas", es_tecnica=True, usa_compatibilidad=True)
        self.otra_cat = Categoria.objects.create(nombre="Accesorios")
        self.pova = Producto.objects.create(nombre="Tecno Pova5", sku="TP-5", categoria=self.tec_cat, precio_compra=1, precio_venta=2)
        self.pova6 = Producto.objects.create(nombre="Tecno Pova 6", categoria=self.tec_cat, precio_compra=1, precio_venta=2)
        self.sam = Producto.objects.create(nombre="Pantalla Samsung A10", sku="SAM-A10", categoria=self.tec_cat, precio_compra=1, precio_venta=2)
        self.cable = Producto.objects.create(nombre="Cable USB-C", categoria=self.otra_cat, precio_compra=1, precio_venta=2)
        self.admin = User.objects.create_user("adm", password="x", is_staff=True)
        self.tec = User.objects.create_user("tec", password="x")
        self.tec.groups.add(Group.objects.get_or_create(name=GRUPO_TECNICO)[0])

    def nombres_en_lista(self, respuesta):
        return [p.nombre for p in respuesta.context["page_obj"]]


class ProductosAdminTests(Base):
    def test_encuentra_pova_5_de_cualquier_forma(self):
        self.client.force_login(self.admin)
        for q in ("tecno pova 5", "pova5", "pova-5", "POVA 5", "tecnopova5"):
            self.assertEqual(self.nombres_en_lista(self.client.get("/productos/", {"q": q})), ["Tecno Pova5"], q)

    def test_tolera_ortografia_y_deja_lo_aproximado_al_final(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.nombres_en_lista(self.client.get("/productos/", {"q": "pantala samsun"})), ["Pantalla Samsung A10"])
        self.assertEqual(self.nombres_en_lista(self.client.get("/productos/", {"q": "tekno pova"}))[:2], ["Tecno Pova 6", "Tecno Pova5"])

    def test_busqueda_con_filtros_y_sin_busqueda(self):
        self.client.force_login(self.admin)
        r = self.client.get("/productos/", {"q": "pova", "categoria": self.otra_cat.pk})
        self.assertEqual(self.nombres_en_lista(r), [])
        self.assertEqual(len(self.nombres_en_lista(self.client.get("/productos/"))), 4)


class PanelTecnicoTests(Base):
    def test_la_busqueda_en_vivo_tolera_errores(self):
        self.client.force_login(self.tec)
        for q in ("pova5", "pova-5", "tecno pova 5", "pantala samsung"):
            r = self.client.get("/tecnico/", {"q": q, "partial": "1"})
            self.assertEqual(r.status_code, 200)
            html = json.loads(r.content)["resultados"]
            self.assertTrue("Pova5" in html or "Samsung" in html, q)
        html = json.loads(self.client.get("/tecnico/", {"q": "pova-5", "partial": "1"}).content)["resultados"]
        self.assertIn("Pova5", html)
        self.assertNotIn("Pova 6", html)


class ReposicionTests(Base):
    def test_el_buscador_de_la_lista_tolera_errores(self):
        lista = Reposicion.objects.create(creado_por=self.admin)
        self.client.force_login(self.admin)
        for q in ("pova5", "pova 5", "pantala samsung"):
            r = self.client.get(f"/reposicion/{lista.pk}/", {"q": q})
            self.assertTrue(r.context["resultados"], q)
        r = self.client.get(f"/reposicion/{lista.pk}/", {"q": "pova5"})
        self.assertEqual([p.nombre for p in r.context["resultados"]], ["Tecno Pova5"])


class ClientesTests(Base):
    def setUp(self):
        super().setUp()
        self.juan = Cliente.objects.create(nombre="Juan Pérez", telefono="71234567")
        Cliente.objects.create(nombre="Ana Soto", telefono="68889999")

    def test_lista_de_clientes(self):
        self.client.force_login(self.admin)
        for q in ("perez", "Peréz", "peres", "7123 4567", "712-34567", "juan 7123", "juam"):
            r = self.client.get("/usuarios/", {"q": q})
            self.assertEqual([c.nombre for c in r.context["page_obj"]], ["Juan Pérez"], q)

    def test_selector_de_cliente_al_retirar_una_pieza(self):
        self.client.force_login(self.tec)
        for q in ("perez", "71234567", "7123 4567", "juam peres"):
            r = self.client.get("/clientes/buscar/", {"q": q})
            self.assertEqual([c["nombre"] for c in json.loads(r.content)["resultados"]], ["Juan Pérez"], q)


class ReparacionesTests(Base):
    def setUp(self):
        super().setUp()
        self.r1 = Reparacion.objects.create(cliente="Marcelo Quispe", telefono_cliente="70011223", equipo="Tecno Pova5",
                                            trabajo="Cambio de pantalla", tecnico=self.tec)
        Reparacion.objects.create(cliente="Rosa Vargas", equipo="Samsung A10", trabajo="Batería", tecnico=self.tec)

    def clientes(self, q):
        self.client.force_login(self.tec)
        return [r.cliente for r in self.client.get("/reparaciones/", {"q": q}).context["page_obj"]]

    def test_busca_con_errores_y_formatos(self):
        for q in ("marselo", "quispe", "pova 5", "pova-5", "7001 1223", "cambio pantala"):
            self.assertEqual(self.clientes(q), ["Marcelo Quispe"], q)

    def test_sigue_buscando_por_codigo(self):
        for q in (f"R-{self.r1.pk:04d}", str(self.r1.pk), f"r{self.r1.pk}"):
            self.assertIn("Marcelo Quispe", self.clientes(q), q)

    def test_la_busqueda_en_vivo_responde(self):
        self.client.force_login(self.tec)
        r = self.client.get("/reparaciones/", {"q": "marselo", "partial": "1"})
        self.assertIn("Marcelo", json.loads(r.content)["tabla"])


class MovimientosTests(Base):
    def test_inventario_busca_por_producto_con_errores(self):
        Movimiento.objects.create(producto=self.pova, tipo=Movimiento.ENTRADA, cantidad=3, usuario=self.admin, nota="x")
        Movimiento.objects.create(producto=self.cable, tipo=Movimiento.ENTRADA, cantidad=9, usuario=self.admin, nota="x")
        self.client.force_login(self.admin)
        for q in ("pova 5", "pova5", "tekno pova", "tp-5"):
            r = self.client.get("/movimientos/", {"q": q})
            self.assertEqual([m.producto.nombre for m in r.context["page_obj"]][:1], ["Tecno Pova5"], q)
        r = self.client.get("/movimientos/", {"q": "pova 5"})
        self.assertEqual(len(r.context["page_obj"]), 1)

    def test_caja_busca_por_cliente_o_concepto_con_errores(self):
        cli = Cliente.objects.create(nombre="Marcelo Quispe")
        CajaMovimiento.objects.create(caja=CajaMovimiento.TECNICO, monto=50, concepto="Cobro reparación Pova5", origen=CajaMovimiento.REPARACION,
                                      usuario=self.admin, cliente=cli)
        CajaMovimiento.objects.create(caja=CajaMovimiento.PRODUCTOS, monto=10, concepto="Venta cable", origen=CajaMovimiento.VENTA, usuario=self.admin)
        self.client.force_login(self.admin)
        for q in ("marselo", "pova 5", "pova-5", "reparacion"):
            r = self.client.get("/movimientos/", {"vista": "caja", "q": q})
            self.assertEqual([m.concepto for m in r.context["page_obj"]], ["Cobro reparación Pova5"], q)


class CompatiblesTests(Base):
    def test_busca_productos_compatibles_con_errores(self):
        self.client.force_login(self.tec)
        r = self.client.get(f"/tecnico/producto/{self.sam.pk}/compatibles/buscar/", {"q": "pova-5"})
        self.assertEqual([x["nombre"] for x in json.loads(r.content)["resultados"]], ["Tecno Pova5"])
