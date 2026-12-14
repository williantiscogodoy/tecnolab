from django.contrib.auth import views as auth_views
from django.urls import path

from . import clientes, personal, reparaciones, reposicion, salidas, tecnico, ventas, views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("inicio/", views.inicio, name="inicio"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    # Productos
    path("productos/", views.producto_lista, name="producto_lista"),
    path("productos/nuevo/", views.producto_crear, name="producto_crear"),
    path("productos/<int:pk>/editar/", views.producto_editar, name="producto_editar"),
    path("productos/<int:pk>/eliminar/", views.producto_eliminar, name="producto_eliminar"),

    # Categorías
    path("categorias/", views.categoria_lista, name="categoria_lista"),
    path("categorias/guardar/", views.categoria_guardar, name="categoria_crear"),
    path("categorias/<int:pk>/guardar/", views.categoria_guardar, name="categoria_editar"),
    path("categorias/<int:pk>/eliminar/", views.categoria_eliminar, name="categoria_eliminar"),

    # Panel técnico
    path("tecnico/", tecnico.tecnico_panel, name="tecnico_panel"),
    path("tecnico/retirar/<int:pk>/", tecnico.tecnico_retirar, name="tecnico_retirar"),
    path("tecnico/producto/<int:pk>/", tecnico.tecnico_producto, name="tecnico_producto"),
    path("reposicion/", reposicion.reposicion_lista, name="reposicion_lista"),
    path("reposicion/nueva/", reposicion.reposicion_crear, name="reposicion_crear"),
    path("reposicion/<int:pk>/", reposicion.reposicion_detalle, name="reposicion_detalle"),
    path("reposicion/<int:pk>/agregar/", reposicion.reposicion_agregar, name="reposicion_agregar"),
    path("reposicion/<int:pk>/item/<int:item_id>/editar/", reposicion.reposicion_item_editar, name="reposicion_item_editar"),
    path("reposicion/<int:pk>/item/<int:item_id>/quitar/", reposicion.reposicion_item_quitar, name="reposicion_item_quitar"),
    path("reposicion/<int:pk>/cancelar/", reposicion.reposicion_cancelar, name="reposicion_cancelar"),
    path("reposicion/<int:pk>/recibir/", reposicion.reposicion_recibir, name="reposicion_recibir"),
    path("reposicion/<int:pk>/word/", reposicion.reposicion_word, name="reposicion_word"),
    path("productos/<int:pk>/actualizar-fecha/", tecnico.producto_actualizar_fecha, name="producto_actualizar_fecha"),
    path("tecnico/producto/nuevo/", tecnico.tecnico_producto_crear, name="tecnico_producto_crear"),
    path("tecnico/producto/<int:pk>/editar/", tecnico.tecnico_producto_editar, name="tecnico_producto_editar"),
    path("tecnico/producto/<int:pk>/eliminar/", tecnico.tecnico_producto_eliminar, name="tecnico_producto_eliminar"),
    path("tecnico/producto/<int:pk>/compatibles/buscar/", tecnico.tecnico_compat_buscar, name="tecnico_compat_buscar"),
    path("tecnico/producto/<int:pk>/compatibles/agregar/", tecnico.tecnico_compat_agregar, name="tecnico_compat_agregar"),
    path("tecnico/producto/<int:pk>/compatibles/<int:otro>/quitar/", tecnico.tecnico_compat_quitar, name="tecnico_compat_quitar"),

    # Reparaciones
    path("reparaciones/", reparaciones.reparacion_lista, name="reparacion_lista"),
    path("reparaciones/nueva/", reparaciones.reparacion_crear, name="reparacion_crear"),
    path("reparaciones/<int:pk>/", reparaciones.reparacion_detalle, name="reparacion_detalle"),
    path("reparaciones/<int:pk>/actualizar/", reparaciones.reparacion_actualizar, name="reparacion_actualizar"),
    path("reparaciones/<int:pk>/pieza/", reparaciones.reparacion_pieza, name="reparacion_pieza"),
    path("reparaciones/<int:pk>/resumen/", reparaciones.reparacion_resumen, name="reparacion_resumen"),
    path("reparaciones/<int:pk>/cobrar/", reparaciones.reparacion_cobrar, name="reparacion_cobrar"),

    # Clientes (quienes compran piezas) y personal
    path("clientes/buscar/", clientes.clientes_buscar, name="clientes_buscar"),
    path("clientes/rapido/", clientes.clientes_rapido, name="clientes_rapido"),
    path("usuarios/", clientes.clientes_lista, name="clientes_lista"),
    path("usuarios/clientes/guardar/", clientes.cliente_guardar, name="cliente_crear"),
    path("usuarios/clientes/<int:pk>/", clientes.cliente_detalle, name="cliente_detalle"),
    path("usuarios/salidas/", salidas.salidas_lista, name="clientes_salidas"),
    path("usuarios/salidas/word/", salidas.salidas_word, name="clientes_salidas_word"),
    path("usuarios/clientes/<int:pk>/guardar/", clientes.cliente_guardar, name="cliente_editar"),
    path("usuarios/clientes/<int:pk>/pagar/", clientes.cliente_pagar, name="cliente_pagar"),
    path("usuarios/personal/", personal.personal_lista, name="personal_lista"),
    path("usuarios/personal/crear/", personal.personal_crear, name="personal_crear"),
    path("usuarios/personal/<int:pk>/estado/", personal.personal_estado, name="personal_estado"),
    path("usuarios/personal/<int:pk>/clave/", personal.personal_clave, name="personal_clave"),

    # Movimientos
    path("movimientos/", views.movimiento_lista, name="movimiento_lista"),
    path("movimientos/nuevo/", views.movimiento_crear, name="movimiento_crear"),

    # Ventas de mostrador: panel del encargado de ventas y listado general del administrador
    path("ventas/", ventas.ventas_panel, name="ventas_panel"),
    path("ventas/jornada/iniciar/", ventas.jornada_iniciar, name="jornada_iniciar"),
    path("ventas/jornada/terminar/", ventas.jornada_terminar, name="jornada_terminar"),
    path("ventas/jornada/agregar/", ventas.jornada_agregar, name="jornada_agregar"),
    path("ventas/retirar/<int:pk>/", ventas.ventas_retirar, name="ventas_retirar"),
    path("ventas/vender/", ventas.venta_crear, name="venta_crear"),
    path("ventas/codigo/", ventas.producto_por_codigo, name="venta_codigo"),
    path("ventas/precios/", ventas.ventas_precios, name="ventas_precios"),
    path("ventas/historial/", ventas.ventas_historial, name="ventas_historial"),
    path("ventas/<int:pk>/devolver/", ventas.venta_devolver, name="venta_devolver"),
    path("ventas/todas/", ventas.ventas_lista, name="ventas_lista"),
    path("ventas/gastos/", ventas.gastos_panel, name="gastos_panel"),
    path("ventas/gastos/nuevo/", ventas.gasto_crear, name="gasto_crear"),
    path("ventas/gastos/todos/", ventas.gastos_lista, name="gastos_lista"),
    path("ventas/gastos/<int:pk>/anular/", ventas.gasto_anular, name="gasto_anular"),
    path("ventas/todas/word/", ventas.ventas_word, name="ventas_word"),
]