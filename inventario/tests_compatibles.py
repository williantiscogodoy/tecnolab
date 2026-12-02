"""El detalle del producto trae el stock propio y el de cada compatible activo: con eso se calcula la
disponibilidad total (A03 5 + A04 8 + Note 10 1 = 14). Aquí se fijan las reglas que decide el servidor."""
import json

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, Producto
from .roles import GRUPO_TECNICO


class DisponibilidadCompatiblesTests(TestCase):
    def setUp(self):
        cat = Categoria.objects.create(nombre="Pantallas", es_tecnica=True, usa_compatibilidad=True)
        def p(nombre, stock): return Producto.objects.create(nombre=nombre, categoria=cat, precio_compra=1, precio_venta=2, stock=stock)
        self.a03, self.a04, self.note10 = p("A03", 5), p("A04", 8), p("Note 10", 1)
        self.a03.compatibles.add(self.a04, self.note10)
        self.admin = User.objects.create_user("adm", password="x", is_staff=True)
        self.tec = User.objects.create_user("tec", password="x")
        self.tec.groups.add(Group.objects.get_or_create(name=GRUPO_TECNICO)[0])

    def detalle(self, producto, usuario=None):
        self.client.force_login(usuario or self.admin)
        return json.loads(self.client.get(reverse("tecnico_producto", args=[producto.pk])).content)

    def total(self, d):
        return d["stock"] + sum(c["stock"] for c in d["compatibles"])

    def test_el_ejemplo_5_mas_8_mas_1_son_14(self):
        d = self.detalle(self.a03)
        self.assertEqual({c["nombre"]: c["stock"] for c in d["compatibles"]}, {"A04": 8, "Note 10": 1})
        self.assertEqual((d["stock"], self.total(d)), (5, 14))

    def test_lo_ve_igual_el_tecnico(self):
        self.assertEqual(self.total(self.detalle(self.a03, self.tec)), 14)

    def test_la_compatibilidad_es_directa_no_en_cadena(self):
        # A04 y Note 10 solo están vinculados con A03: cada uno suma a A03 y no entre sí
        self.assertEqual(self.total(self.detalle(self.a04)), 13)
        self.assertEqual(self.total(self.detalle(self.note10)), 6)
        self.a04.compatibles.add(self.note10)                  # al vincularlos entre sí, también suman
        self.assertEqual(self.total(self.detalle(self.a04)), 14)

    def test_un_compatible_inactivo_no_suma(self):
        Producto.objects.filter(pk=self.a04.pk).update(activo=False)
        d = self.detalle(self.a03)
        self.assertEqual([c["nombre"] for c in d["compatibles"]], ["Note 10"])
        self.assertEqual(self.total(d), 6)

    def test_sin_compatibles_el_total_es_el_propio(self):
        solo = Producto.objects.create(nombre="Solo", categoria=self.a03.categoria, precio_compra=1, precio_venta=2, stock=3)
        d = self.detalle(solo)
        self.assertEqual((d["compatibles"], self.total(d)), ([], 3))

    def test_el_stock_agotado_propio_no_oculta_lo_que_hay_en_compatibles(self):
        Producto.objects.filter(pk=self.a03.pk).update(stock=0)
        d = self.detalle(self.a03)
        self.assertEqual((d["stock"], self.total(d)), (0, 9))

    def test_la_pantalla_trae_el_bloque_de_total(self):
        self.client.force_login(self.admin)
        r = self.client.get("/productos/")
        for ident in ('id="pTotal"', 'id="pTotalN"', 'id="pTotalLista"'):
            self.assertContains(r, ident)
