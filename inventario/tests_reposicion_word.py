import io
import zipfile
import xml.etree.ElementTree as ET

from django.contrib.auth.models import Group, User
from django.test import SimpleTestCase, TestCase

from .documentos import clave_natural
from .models import Categoria, Producto, Reposicion, ReposicionItem
from .roles import GRUPO_TECNICO

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def abrir(respuesta):
    """Devuelve (zip, textos del documento). Falla si algún archivo XML interno no está bien formado."""
    z = zipfile.ZipFile(io.BytesIO(respuesta.content))
    for nombre in z.namelist():
        if nombre.endswith((".xml", ".rels")):     # el logo es una imagen, no XML
            ET.fromstring(z.read(nombre))          # debe ser XML bien formado
    raiz = ET.fromstring(z.read("word/document.xml"))
    return z, [t.text or "" for t in raiz.iter(W + "t")]


class ClaveNaturalTests(SimpleTestCase):
    def test_orden_humano(self):
        nombres = ["Pantalla A10", "Pantalla A3", "pantalla a04", "Pantalla Á2", "Batería 1"]
        self.assertEqual(sorted(nombres, key=clave_natural),
                         ["Batería 1", "Pantalla Á2", "Pantalla A3", "pantalla a04", "Pantalla A10"])


class WordDeReposicionTests(TestCase):
    def setUp(self):
        cat = Categoria.objects.create(nombre="Pantallas SECRETA", es_tecnica=True)
        self.cat = cat
        self.a10 = Producto.objects.create(nombre="Pantalla A10", sku="SKU-SECRETO-10", categoria=cat,
                                           precio_compra="37.77", precio_venta="91.55", stock=123, stock_minimo=4)
        self.a3 = Producto.objects.create(nombre="Pantalla A3", categoria=cat, precio_compra=1, precio_venta=2)
        self.admin = User.objects.create_user("adm", password="x", is_staff=True)
        self.tec = User.objects.create_user("carlos", password="x")
        self.tec.groups.add(Group.objects.get_or_create(name=GRUPO_TECNICO)[0])
        self.lista = Reposicion.objects.create(creado_por=self.tec)
        ReposicionItem.objects.create(reposicion=self.lista, producto=self.a10, cantidad_pedida=7, pedido_por=self.tec)
        ReposicionItem.objects.create(reposicion=self.lista, producto=self.a3, cantidad_pedida=12, pedido_por=self.admin)
        self.url = f"/reposicion/{self.lista.pk}/word/"
        self.client.force_login(self.admin)

    def test_descarga_un_docx_valido_con_nombre_de_archivo(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.assertEqual(r["Content-Disposition"], f'attachment; filename="Lista-de-reposicion-{self.lista.pk}.docx"')
        z, _ = abrir(r)
        for parte in ("[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml", "word/footer1.xml",
                      "word/_rels/document.xml.rels", "docProps/core.xml"):
            self.assertIn(parte, z.namelist())

    def test_muestra_nombre_y_cantidad_en_orden_natural_con_el_total(self):
        _, textos = abrir(self.client.get(self.url))
        i3, i10 = textos.index("Pantalla A3"), textos.index("Pantalla A10")
        self.assertLess(i3, i10)                                   # A3 antes que A10
        self.assertEqual(textos[i3 + 1], "12")
        self.assertEqual(textos[i10 + 1], "7")
        self.assertIn("Total de unidades", textos)
        self.assertEqual(textos[textos.index("Total de unidades") + 1], "19")
        self.assertIn(f"Lista de reposición #{self.lista.pk}", textos)
        self.assertIn("Abierta", textos)

    def test_la_seccion_de_pantallas_solo_tiene_nombre_y_cantidad(self):
        z, textos = abrir(self.client.get(self.url))
        todo = " ".join(textos) + z.read("word/footer1.xml").decode()
        for no_debe in ("37", "91,55", "91.55", "SKU-SECRETO", "123", "SECRETA", "Precio", "Stock", "Costo"):
            self.assertNotIn(no_debe, todo, no_debe)
        self.assertIn("Pantalla", textos)       # encabezados de las dos únicas columnas
        self.assertIn("Cantidad", textos)

    def test_caracteres_especiales_no_rompen_el_documento(self):
        raro = Producto.objects.create(nombre='Pantalla "Neo" & <Pro> ñandú «a» 5G\x00\x0b', categoria=self.cat,
                                       precio_compra=1, precio_venta=2)
        ReposicionItem.objects.create(reposicion=self.lista, producto=raro, cantidad_pedida=2, pedido_por=self.admin)
        _, textos = abrir(self.client.get(self.url))          # abrir() ya exige XML válido
        self.assertIn('Pantalla "Neo" & <Pro> ñandú «a» 5G', textos)

    def test_listas_largas_incluyen_todo(self):
        for i in range(150):
            p = Producto.objects.create(nombre=f"Relleno {i:03d}", categoria=self.cat, precio_compra=1, precio_venta=2)
            ReposicionItem.objects.create(reposicion=self.lista, producto=p, cantidad_pedida=1, pedido_por=self.admin)
        _, textos = abrir(self.client.get(self.url))
        self.assertEqual(sum(t.startswith("Relleno ") for t in textos), 150)
        self.assertEqual(textos[textos.index("Total de unidades") + 1], str(19 + 150))

    def test_el_tecnico_tambien_puede_descargarla(self):
        self.client.force_login(self.tec)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        _, textos = abrir(r)
        self.assertIn("carlos", " ".join(textos))               # "por carlos"

    def test_listas_cerradas_tambien_se_descargan_con_su_estado(self):
        Reposicion.objects.filter(pk=self.lista.pk).update(estado="RECIBIDA")
        _, textos = abrir(self.client.get(self.url))
        self.assertIn("Recibida", textos)

    def test_lista_vacia_avisa_en_vez_de_descargar(self):
        vacia = Reposicion.objects.create(creado_por=self.admin)
        r = self.client.get(f"/reposicion/{vacia.pk}/word/", follow=True)
        self.assertEqual(r.redirect_chain[-1][0], f"/reposicion/{vacia.pk}/")
        self.assertContains(r, "La lista está vacía")

    def test_acceso(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(User.objects.create_user("sinrol", password="x"))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/reposicion/99999/word/").status_code, 404)

    def test_el_boton_esta_junto_a_recibir_productos_y_solo_si_hay_productos(self):
        r = self.client.get(f"/reposicion/{self.lista.pk}/")
        self.assertContains(r, "Crear Word")
        self.assertContains(r, self.url)
        html = r.content.decode()
        self.assertLess(html.index("Recibir productos"), html.index("Crear Word"))      # a su lado
        self.assertLess(html.index("Crear Word"), html.index("Cancelar lista"))
        self.client.force_login(self.tec)                                                # el técnico también lo ve
        self.assertContains(self.client.get(f"/reposicion/{self.lista.pk}/"), "Crear Word")
        vacia = Reposicion.objects.create(creado_por=self.admin)
        self.assertNotContains(self.client.get(f"/reposicion/{vacia.pk}/"), "Crear Word")
