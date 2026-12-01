from django.test import SimpleTestCase, TestCase

from .busqueda import buscar, buscar_en_filas, distancia, fonetica, normalizar
from .models import Categoria, Producto

CATALOGO = [
    "Pantalla Tecno Pova5", "Tecno POVA-5 Neo", "Cargador Tecno Pova 5", "Tecno Pova 6 Pro", "Tecno Pova Neo 3",
    "Pantalla Samsung A10", "Pantalla Samsung A01", "Batería Samsung A10", "Pantalla iPhone 11 Pro",
    "Batería iPhone 11", "Cable USB-C 1m", "Cargador Xiaomi Redmi 9", "Flex de carga Moto G7", "Funda universal",
    "Puente de carga Huawei Y9", "Pantalla Nova 5", "Vidrio templado Redmi Note 10",
]


def buscar_nombres(consulta, catalogo=CATALOGO, umbral=5):
    filas = {i: [n] for i, n in enumerate(catalogo)}
    buenas, aprox = buscar_en_filas(consulta, filas, umbral=umbral)
    return {catalogo[i] for i in buenas}, {catalogo[i] for i in aprox}


class NormalizarTests(SimpleTestCase):
    def test_tildes_mayusculas_signos_y_numeros_pegados(self):
        self.assertEqual(normalizar("Batería POVA-5/Neo"), "bateria pova 5 neo")
        self.assertEqual(normalizar("iPhone11"), "iphone 11")
        self.assertEqual(normalizar("  A10s  "), "a 10 s")
        self.assertEqual(normalizar("Ñandú"), "nandu")
        self.assertEqual(normalizar(None), "")
        self.assertEqual(normalizar("---"), "")

    def test_fonetica_iguala_las_confusiones_comunes(self):
        for a, b in (("bateria", "vateria"), ("bateria", "baterya"), ("tecno", "tekno"), ("pova", "poba"),
                     ("hola", "ola"), ("pantalla", "pantaya"), ("gerra", "jerra"), ("zapato", "sapato")):
            self.assertEqual(fonetica(a), fonetica(b), (a, b))

    def test_distancia_acotada(self):
        self.assertEqual(distancia("samsung", "sansung", 1), 1)
        self.assertEqual(distancia("pantalla", "pantala", 1), 1)
        self.assertEqual(distancia("pova", "pvoa", 1), 1)       # letras cambiadas de lugar cuentan como un error
        self.assertIsNone(distancia("pova", "nova5", 1))
        self.assertIsNone(distancia("cargador", "cable", 2))


class TuEjemploTests(SimpleTestCase):
    """El caso que motivó esto: 'tecno pova 5' no encontraba 'pova5' ni 'pova-5'."""

    ESPERADOS = {"Pantalla Tecno Pova5", "Tecno POVA-5 Neo", "Cargador Tecno Pova 5"}

    def test_todas_las_formas_de_escribirlo_encuentran_lo_mismo(self):
        for consulta in ("tecno pova 5", "tecno pova5", "tecno pova-5", "TECNO POVA 5", "tecnopova5",
                         "tecno  pova   5", "pova5", "pova-5", "pova 5", "5 pova tecno"):
            buenas, _ = buscar_nombres(consulta)
            self.assertTrue(self.ESPERADOS <= buenas, (consulta, buenas))

    def test_no_trae_otros_modelos(self):
        for consulta in ("tecno pova 5", "pova5", "pova-5"):
            buenas, aprox = buscar_nombres(consulta)
            self.assertNotIn("Tecno Pova 6 Pro", buenas | aprox, consulta)
            self.assertNotIn("Pantalla Nova 5", buenas | aprox, consulta)     # una letra distinta es otro modelo


class OrtografiaTests(SimpleTestCase):
    def test_encuentra_con_errores_tipicos(self):
        casos = {
            "pantala samsung": "Pantalla Samsung A10",
            "pantaya samsung": "Pantalla Samsung A10",
            "sansung a10": "Pantalla Samsung A10",
            "vateria samsung": "Batería Samsung A10",
            "bateria": "Batería iPhone 11",
            "tekno pova": "Tecno Pova Neo 3",
            "ifone 11": "Batería iPhone 11",
            "cargadro xiaomi": "Cargador Xiaomi Redmi 9",     # letras cambiadas de lugar
            "xiomi": "Cargador Xiaomi Redmi 9",
            "huawey": "Puente de carga Huawei Y9",
        }
        for consulta, esperado in casos.items():
            buenas, aprox = buscar_nombres(consulta)
            self.assertIn(esperado, buenas | aprox, consulta)

    def test_lo_aproximado_se_marca_aparte_de_lo_exacto(self):
        buenas, aprox = buscar_nombres("pantala samsung")
        self.assertEqual(buenas, set())
        self.assertIn("Pantalla Samsung A10", aprox)
        buenas, aprox = buscar_nombres("pantalla samsung")
        self.assertIn("Pantalla Samsung A10", buenas)

    def test_si_ya_hay_suficientes_exactas_no_agrega_aproximadas(self):
        catalogo = [f"Pantalla modelo {i}" for i in range(6)] + ["Pantala rara"]
        buenas, aprox = buscar_nombres("pantalla", catalogo)
        self.assertEqual((len(buenas), aprox), (6, set()))


class LoQueNoDebeEncontrarTests(SimpleTestCase):
    def test_los_numeros_no_se_aproximan(self):
        buenas, aprox = buscar_nombres("samsung a10")
        self.assertNotIn("Pantalla Samsung A01", buenas | aprox)
        buenas, aprox = buscar_nombres("pova 6")
        self.assertNotIn("Cargador Tecno Pova 5", buenas | aprox)

    def test_palabras_cortas_deben_escribirse_bien(self):
        for consulta in ("usb", "flex", "moto"):
            self.assertTrue(buscar_nombres(consulta)[0], consulta)
        buenas, aprox = buscar_nombres("usc")          # una letra mal en una palabra de 3: no se adivina
        self.assertEqual(buenas | aprox, set())

    def test_palabras_distintas_no_se_confunden(self):
        for consulta in ("cargador", "cable"):
            buenas, aprox = buscar_nombres(consulta)
            self.assertFalse({"Funda universal", "Pantalla Samsung A10"} & (buenas | aprox), consulta)
        self.assertEqual(buscar_nombres("zzzzzz"), (set(), set()))


class FormasDeBuscarTests(SimpleTestCase):
    def test_palabras_a_medio_escribir(self):
        buenas, _ = buscar_nombres("pant sam")
        self.assertIn("Pantalla Samsung A10", buenas)
        buenas, _ = buscar_nombres("iph 1")
        self.assertIn("Pantalla iPhone 11 Pro", buenas)

    def test_orden_de_las_palabras_no_importa(self):
        self.assertEqual(buscar_nombres("samsung pantalla")[0], buscar_nombres("pantalla samsung")[0])

    def test_palabras_de_relleno_se_ignoran(self):
        buenas, _ = buscar_nombres("pantalla de samsung")
        self.assertIn("Pantalla Samsung A10", buenas)
        buenas, _ = buscar_nombres("flex para carga")
        self.assertIn("Flex de carga Moto G7", buenas)

    def test_busqueda_vacia_o_solo_signos_trae_todo(self):
        filas = {1: ["uno"], 2: ["dos"]}
        self.assertEqual(buscar_en_filas("", filas), ({1, 2}, set()))
        self.assertEqual(buscar_en_filas(" - ", filas), ({1, 2}, set()))

    def test_telefonos_con_espacios_y_guiones(self):
        filas = {1: ["Juan Pérez", "71234567"], 2: ["Ana Soto", "68889999"]}
        for consulta in ("71234567", "7123 4567", "712-34567", "7123", "juan 7123"):
            self.assertEqual(buscar_en_filas(consulta, filas)[0], {1}, consulta)
        self.assertEqual(buscar_en_filas("perez", filas)[0], {1})

    def test_busca_en_varios_campos_a_la_vez(self):
        filas = {1: ["Pantalla A10", "SAM-A10", "Pantallas"], 2: ["Cable", "CAB-1", "Accesorios"]}
        self.assertEqual(buscar_en_filas("sam a10", filas)[0], {1})
        self.assertEqual(buscar_en_filas("accesorios cable", filas)[0], {2})
        # no se mezclan letras de campos distintos: "a10sam" no existe pegado en ningún campo
        self.assertEqual(buscar_en_filas("a10cab", filas)[0], set())


class ConBaseDeDatosTests(TestCase):
    def setUp(self):
        self.cat = Categoria.objects.create(nombre="Pantallas")
        for nombre, sku in (("Pantalla Tecno Pova5", "TP5"), ("Pantalla Samsung A10", "SAM-A10"), ("Batería Samsung A10", None),
                            ("Cable USB-C", "CAB-C1")):
            Producto.objects.create(nombre=nombre, sku=sku, categoria=self.cat, precio_compra=1, precio_venta=2)

    def nombres(self, consulta, campos=("nombre", "sku", "categoria__nombre")):
        qs = buscar(Producto.objects.all(), consulta, campos).order_by("_aprox", "nombre")
        return [p.nombre for p in qs]

    def test_encuentra_pova_5_escrito_de_cualquier_forma(self):
        for consulta in ("pova 5", "pova5", "pova-5", "tecno pova 5"):
            self.assertEqual(self.nombres(consulta), ["Pantalla Tecno Pova5"], consulta)

    def test_ignora_tildes_tambien_en_la_base(self):
        self.assertEqual(self.nombres("bateria"), ["Batería Samsung A10"])
        self.assertEqual(self.nombres("batería"), ["Batería Samsung A10"])

    def test_busca_por_sku_con_otro_formato_y_por_categoria(self):
        self.assertEqual(self.nombres("sam a10", campos=("sku",)), ["Pantalla Samsung A10"])      # SKU "SAM-A10"
        self.assertEqual(self.nombres("cab c1"), ["Cable USB-C"])
        self.assertEqual(len(self.nombres("pantallas")), 4)       # coincide con la categoría de todos

    def test_las_aproximadas_van_despues_de_las_exactas(self):
        Producto.objects.create(nombre="Pantala Rara", categoria=self.cat, precio_compra=1, precio_venta=2)
        resultado = self.nombres("pantala", campos=("nombre",))
        self.assertEqual(resultado[0], "Pantala Rara")      # esa es exacta; las demás, aproximadas
        self.assertEqual(resultado[1:], ["Pantalla Samsung A10", "Pantalla Tecno Pova5"])

    def test_sin_busqueda_devuelve_todo_y_se_puede_ordenar(self):
        self.assertEqual(len(self.nombres("")), 4)
        self.assertEqual(len(self.nombres("   ")), 4)

    def test_ids_extra_cuentan_como_coincidencia(self):
        p = Producto.objects.get(nombre="Cable USB-C")
        qs = buscar(Producto.objects.all(), "zzzz", ["nombre"], ids_extra=[p.pk])
        self.assertEqual([x.pk for x in qs], [p.pk])

    def test_funciona_con_un_queryset_ya_filtrado_y_con_prefetch(self):
        base = Producto.objects.filter(nombre__startswith="Pantalla").select_related("categoria").prefetch_related("imagenes")
        qs = buscar(base, "samsung", ["nombre"])
        self.assertEqual([p.nombre for p in qs], ["Pantalla Samsung A10"])
