from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import Categoria, Movimiento, Producto, Reposicion, ReposicionItem
from .roles import GRUPO_TECNICO


class TecnicoEliminaProductosTests(TestCase):
    def setUp(self):
        self.tec_cat = Categoria.objects.create(nombre="Pantallas", es_tecnica=True)
        self.otra_cat = Categoria.objects.create(nombre="Accesorios", es_tecnica=False)
        self.limpio = Producto.objects.create(nombre="Sin historial", categoria=self.tec_cat, precio_compra=1, precio_venta=2)
        self.usado = Producto.objects.create(nombre="Con historial", categoria=self.tec_cat, precio_compra=1, precio_venta=2)
        self.ajeno = Producto.objects.create(nombre="No técnico", categoria=self.otra_cat, precio_compra=1, precio_venta=2)
        self.admin = User.objects.create_user("adm", password="x", is_staff=True)
        self.tec = User.objects.create_user("tec", password="x")
        self.tec.groups.add(Group.objects.get_or_create(name=GRUPO_TECNICO)[0])
        Movimiento.objects.create(producto=self.usado, tipo=Movimiento.ENTRADA, cantidad=5, usuario=self.admin, nota="x")
        self.client.force_login(self.tec)

    def url(self, p):
        return f"/tecnico/producto/{p.pk}/eliminar/"

    def existe(self, p):
        return Producto.objects.filter(pk=p.pk).exists()

    def test_sin_historial_pide_confirmar_y_elimina(self):
        r = self.client.get(self.url(self.limpio))
        self.assertContains(r, "¿Eliminar este producto?")
        self.assertContains(r, f"/tecnico/producto/{self.limpio.pk}/editar/")     # Cancelar vuelve a su edición
        self.assertTrue(self.existe(self.limpio))                                   # mirar la pantalla no borra
        r = self.client.post(self.url(self.limpio), {"accion": "eliminar"})
        self.assertRedirects(r, "/tecnico/", fetch_redirect_response=False)
        self.assertFalse(self.existe(self.limpio))

    def test_con_historial_ofrece_desactivar_y_conserva_todo(self):
        r = self.client.get(self.url(self.usado))
        self.assertContains(r, "Este producto tiene historial")
        self.assertContains(r, "el administrador puede reactivarlo")
        self.assertNotContains(r, "Sí, eliminar")
        self.client.post(self.url(self.usado), {"accion": "desactivar"})
        p = Producto.objects.get(pk=self.usado.pk)
        self.assertFalse(p.activo)
        self.assertEqual(Movimiento.objects.filter(producto=p).count(), 1)

    def test_con_historial_nunca_se_borra_aunque_se_fuerce_el_envio(self):
        for datos in ({"accion": "eliminar"}, {}):
            self.client.post(self.url(self.usado), datos)
        self.assertTrue(self.existe(self.usado))
        self.assertTrue(Producto.objects.get(pk=self.usado.pk).activo)
        self.assertEqual(Movimiento.objects.count(), 1)

    def test_un_producto_desactivado_deja_de_verse_en_el_panel_del_tecnico(self):
        self.assertContains(self.client.get("/tecnico/"), "Con historial")          # antes sí se ve
        self.client.post(self.url(self.usado), {"accion": "desactivar"})
        self.client.get("/tecnico/")                                                  # consume el aviso de confirmación
        self.assertNotContains(self.client.get("/tecnico/"), "Con historial")
        self.assertEqual(self.client.get(self.url(self.usado)).status_code, 404)

    def test_no_puede_con_otras_categorias_ni_productos_inactivos(self):
        self.assertEqual(self.client.get(self.url(self.ajeno)).status_code, 404)
        self.assertEqual(self.client.post(self.url(self.ajeno), {"accion": "eliminar"}).status_code, 404)
        self.assertTrue(self.existe(self.ajeno))
        Producto.objects.filter(pk=self.limpio.pk).update(activo=False)
        self.assertEqual(self.client.post(self.url(self.limpio), {"accion": "eliminar"}).status_code, 404)
        self.assertTrue(self.existe(self.limpio))

    def test_el_tecnico_sigue_sin_acceso_al_borrado_del_administrador(self):
        r = self.client.post(f"/productos/{self.limpio.pk}/eliminar/", {"accion": "eliminar"})
        self.assertRedirects(r, "/tecnico/", fetch_redirect_response=False)
        self.assertTrue(self.existe(self.limpio))

    def test_el_admin_que_entra_por_esta_ruta_va_a_su_pantalla(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(self.url(self.limpio)), f"/productos/{self.limpio.pk}/eliminar/", fetch_redirect_response=False)
        self.assertTrue(self.existe(self.limpio))

    def test_sin_sesion_va_al_login(self):
        self.client.logout()
        self.assertEqual(self.client.post(self.url(self.limpio), {"accion": "eliminar"}).status_code, 302)
        self.assertTrue(self.existe(self.limpio))

    def test_el_boton_eliminar_esta_en_la_edicion_del_tecnico_y_no_al_crear_ni_en_la_del_admin(self):
        r = self.client.get(f"/tecnico/producto/{self.limpio.pk}/editar/")
        self.assertContains(r, self.url(self.limpio))
        self.assertNotContains(self.client.get("/tecnico/producto/nuevo/"), "/eliminar/")
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(f"/productos/{self.limpio.pk}/editar/"), "tecnico/producto")

    def test_borrar_un_producto_que_estaba_en_una_lista_de_reposicion_la_deja_sin_ese_item(self):
        lista = Reposicion.objects.create(creado_por=self.admin)
        ReposicionItem.objects.create(reposicion=lista, producto=self.limpio, cantidad_pedida=3, pedido_por=self.tec)
        self.client.post(self.url(self.limpio), {"accion": "eliminar"})
        self.assertTrue(Reposicion.objects.filter(pk=lista.pk).exists())
        self.assertEqual(lista.items.count(), 0)
