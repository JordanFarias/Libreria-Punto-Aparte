from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from apps.inventario.models import Categoria, Producto
from .models import ListaEscolar, ItemLista, TicketRapido, ItemTicketRapido
from .rapidas import guardar_ticket, combinar

class TicketsRapidosTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(username='caja-rapida', password='x', rol='vendedor')
        self.otro = get_user_model().objects.create_user(username='otro-rapida', password='x', rol='vendedor')
        categoria = Categoria.objects.create(nombre='Escolar')
        self.p = Producto.objects.create(sku='TK-LAPIZ', nombre='Lapiz', categoria=categoria, precio_venta=1000, stock_actual=5)
        self.q = Producto.objects.create(sku='TK-GOMA', nombre='Goma', categoria=categoria, precio_venta=500, stock_actual=0)
        self.lista = ListaEscolar.objects.create(vendedor=self.usuario)
        ItemLista.objects.create(lista=self.lista, texto='Lapiz', producto=self.p, cantidad=4)
        ItemLista.objects.create(lista=self.lista, texto='Goma', producto=self.q, cantidad=2)
        self.ticket = guardar_ticket(self.lista, self.usuario, 'Lista tercero')
        with patch('apps.auditoria.signals.registrar_evento'):
            self.client.force_login(self.usuario)

    def cargar(self, datos):
        return self.client.post(reverse('listas:tickets_cargar'), datos, content_type='application/json')

    def test_suma_ajusta_y_no_descuenta_stock(self):
        respuesta = self.cargar({'ticket_id': self.ticket.pk, 'items': [{'producto_id': self.p.pk, 'cantidad': 3}]})
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertEqual(datos['items'], [{'producto_id': self.p.pk, 'cantidad': 5}])
        self.assertEqual(datos['agregados'], 2)
        self.assertEqual(len(datos['avisos']), 2)
        self.p.refresh_from_db()
        self.assertEqual(self.p.stock_actual, 5)

    def test_busca_codigo_nombre_y_precio_vigente(self):
        self.p.precio_venta = 1200
        self.p.save()
        for q in [self.ticket.codigo, 'tercero']:
            datos = self.client.get(reverse('listas:tickets_buscar'), {'q': q}).json()['resultados']
            self.assertEqual(len(datos), 1)
            self.assertEqual(datos[0]['total'], '5800')
            self.assertEqual(datos[0]['productos'], 2)

    def test_ticket_inactivo_no_se_carga(self):
        self.ticket.activo = False
        self.ticket.save()
        self.assertEqual(self.client.get(reverse('listas:tickets_buscar')).json()['resultados'], [])
        self.assertEqual(self.cargar({'ticket_id': self.ticket.pk}).status_code, 404)

    def test_sin_stock_no_bloquea_carrito(self):
        self.p.stock_actual = 0
        self.p.save()
        respuesta = self.cargar({'ticket_id': self.ticket.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['items'], [])
        self.assertEqual(respuesta.json()['agregados'], 0)

    def test_ticket_reutilizable_y_snapshot(self):
        self.lista.items.all().delete()
        for _ in range(2):
            self.assertEqual(self.cargar({'ticket_id': self.ticket.pk}).json()['agregados'], 4)
        self.assertEqual(self.ticket.items.count(), 2)
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.activo)

    def test_compartido_para_cargar_edicion_restringida(self):
        with patch('apps.auditoria.signals.registrar_evento'):
            self.client.force_login(self.otro)
        self.assertEqual(self.cargar({'ticket_id': self.ticket.pk}).status_code, 200)
        self.assertEqual(self.client.get(reverse('listas:ticket_editar', args=[self.ticket.pk])).status_code, 404)
        self.assertEqual(self.cargar({'lista_id': self.lista.pk}).status_code, 404)

    def test_lista_historial_e_inactivo(self):
        self.p.activo = False
        self.p.save()
        respuesta = self.cargar({'lista_id': self.lista.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['agregados'], 0)
        self.assertContains(self.client.get(reverse('listas:historial')), '?lista_id='+str(self.lista.pk))

    def test_solicitudes_invalidas(self):
        for datos in [[], {'ticket_id': True}, {'ticket_id': -1}, {'ticket_id': self.ticket.pk, 'lista_id': self.lista.pk}, {'ticket_id': self.ticket.pk, 'items': [{'producto_id': self.p.pk, 'cantidad': -3}]}]:
            self.assertIn(self.cargar(datos).status_code, [400, 409])

    def test_guardar_desde_detalle_y_editar(self):
        datos = {'accion': 'rapido', 'nombre_ticket': 'Kit oficina'}
        for item in self.lista.items.all():
            datos['producto_'+str(item.pk)] = item.producto_id
            datos['cantidad_'+str(item.pk)] = item.cantidad
        respuesta = self.client.post(reverse('listas:detalle', args=[self.lista.pk]), datos)
        nuevo = TicketRapido.objects.get(nombre='Kit oficina')
        self.assertRedirects(respuesta, reverse('listas:ticket_editar', args=[nuevo.pk]))
        editar = {'nombre': 'Kit corregido'}
        for item in nuevo.items.all():
            editar['producto_'+str(item.pk)] = item.producto_id
            editar['cantidad_'+str(item.pk)] = 1
        self.client.post(reverse('listas:ticket_editar', args=[nuevo.pk]), editar)
        nuevo.refresh_from_db()
        self.assertEqual(nuevo.nombre, 'Kit corregido')
        self.assertFalse(nuevo.activo)

    def test_suma_duplicados_y_no_guarda_sin_coincidencia(self):
        ItemLista.objects.create(lista=self.lista, texto='Otro lapiz', producto=self.p, cantidad=2)
        ticket = guardar_ticket(self.lista, self.usuario, 'Duplicados')
        self.assertEqual(ticket.items.get(producto=self.p).cantidad, 6)
        ItemLista.objects.create(lista=self.lista, texto='Sin coincidencia', cantidad=1)
        with self.assertRaises(ValueError):
            guardar_ticket(self.lista, self.usuario, 'Incompleto')

    def test_render_pos_y_administracion(self):
        self.assertContains(self.client.get(reverse('ventas:pos')), 'Cargar Lista / Ticket')
        self.assertContains(self.client.get(reverse('listas:tickets')), self.ticket.codigo)

    def test_calculo_pos_aplica_descuento_categoria_a_paquete(self):
        from apps.ventas.models import Descuento
        Descuento.objects.create(nombre='Oferta escolar', porcentaje=20, tipo_aplicacion='CATEGORIA', categoria=self.p.categoria)
        items = self.cargar({'ticket_id': self.ticket.pk}).json()['items']
        respuesta = self.client.post(reverse('ventas:api_calcular_carrito'), {'items': items}, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['total'], '3200')
        self.assertEqual(respuesta.json()['descuento'], '800')

    def test_excluye_sin_producto_en_historial_con_aviso(self):
        ItemLista.objects.create(lista=self.lista, texto='Sin asignar', cantidad=1)
        respuesta = self.cargar({'lista_id': self.lista.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(any('sin producto asignado' in a for a in respuesta.json()['avisos']))
