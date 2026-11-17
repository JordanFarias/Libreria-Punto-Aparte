from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from apps.inventario.models import Categoria, Producto
from apps.ventas.excepciones import CarritoInvalido, StockInsuficiente
from .servicios import crear, items_pos, cobrar_lista
from .cotizacion import cotizar
from .models import ListaEscolar

class ListasTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='caja', password='test', rol='vendedor')
        self.otro = get_user_model().objects.create_user(username='otro', password='test', rol='vendedor')
        categoria = Categoria.objects.create(nombre='Escolar')
        self.producto = Producto.objects.create(sku='LAPIZ', nombre='Lapiz grafito', categoria=categoria, stock_actual=10, precio_venta=1000)
        self.lista = crear(self.user, ['2 Lapiz grafito'], 'Alumno', '3 básico')
        with patch('apps.auditoria.signals.registrar_evento'):
            self.client.force_login(self.user)

    def test_catalogo_real_y_cotizacion_sin_descontar(self):
        item = self.lista.items.get()
        self.assertEqual(item.producto, self.producto)
        boleta = cotizar(self.lista)
        self.assertEqual(boleta.total, 2000)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 10)
        self.producto.precio_venta = 2000
        self.producto.save()
        self.assertEqual(boleta.lineas[0]['precio'], '1000')

    def test_venta_stock_y_no_doble_cobro(self):
        items = items_pos(self.lista)
        venta = cobrar_lista(self.user, self.lista.pk, items, [{'medio': 'efectivo', 'monto': 2000}])
        self.producto.refresh_from_db()
        self.lista.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 8)
        self.assertEqual(self.lista.venta_id, venta.pk)
        self.assertEqual(self.lista.estado, 'COBRADA')
        with self.assertRaises(CarritoInvalido):
            cobrar_lista(self.user, self.lista.pk, items, [{'medio': 'efectivo', 'monto': 2000}])
        self.assertEqual(self.producto.stock_actual, 8)

    def test_stock_insuficiente_revierte_lista(self):
        with self.assertRaises(StockInsuficiente):
            cobrar_lista(self.user, self.lista.pk, [{'producto_id': self.producto.pk, 'cantidad': 11}], [{'medio': 'efectivo', 'monto': 11000}])
        self.lista.refresh_from_db()
        self.assertIsNone(self.lista.venta_id)
        self.assertEqual(self.lista.estado, 'PENDIENTE')

    def test_acceso_ajeno(self):
        with patch('apps.auditoria.signals.registrar_evento'):
            self.client.force_login(self.otro)
        self.assertEqual(self.client.get(reverse('listas:detalle', args=[self.lista.pk])).status_code, 404)
        with self.assertRaises(CarritoInvalido):
            cobrar_lista(self.otro, self.lista.pk, items_pos(self.lista), [{'medio': 'efectivo', 'monto': 2000}])

    def test_vistas_y_carga_pos(self):
        for url in ['listas:procesar', 'listas:historial']:
            self.assertEqual(self.client.get(reverse(url)).status_code, 200)
        self.assertEqual(self.client.get(reverse('listas:detalle', args=[self.lista.pk])).status_code, 200)
        item = self.lista.items.get()
        datos = {'producto_'+str(item.pk): self.producto.pk, 'cantidad_'+str(item.pk): 2, 'accion': 'pos'}
        response = self.client.post(reverse('listas:detalle', args=[self.lista.pk]), datos)
        self.assertRedirects(response, '/ventas/pos/?lista_ia=1', fetch_redirect_response=False)
        payload = self.client.post(reverse('listas:importar_pos')).json()
        self.assertEqual(payload['items'], [{'producto_id': self.producto.pk, 'cantidad': 2}])
        self.assertEqual(payload['lista_id'], self.lista.pk)

    def test_cotizacion_impresa_y_cantidad_invalida(self):
        item = self.lista.items.get()
        datos = {'producto_'+str(item.pk): self.producto.pk, 'cantidad_'+str(item.pk): 0, 'accion': 'guardar'}
        self.client.post(reverse('listas:detalle', args=[self.lista.pk]), datos)
        item.refresh_from_db()
        self.assertEqual(item.cantidad, 2)
        datos['cantidad_'+str(item.pk)] = 2
        datos['accion'] = 'imprimir'
        response = self.client.post(reverse('listas:detalle', args=[self.lista.pk]), datos, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cotización #')

    def test_stock_agregado_no_sobrevende(self):
        crear_item = self.lista.items.get()
        crear_item.pk = None
        crear_item.cantidad = 9
        crear_item.save()
        self.assertEqual(items_pos(self.lista), [])

    def test_api_pos_registra_lista_y_rechaza_reintento(self):
        datos = {'lista_ia_id': self.lista.pk, 'items': items_pos(self.lista), 'pagos': [{'medio': 'efectivo', 'monto': 2000}]}
        with patch('apps.ventas.integraciones.registrar_auditoria'):
            response = self.client.post('/ventas/api/cobrar/', datos, content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        self.lista.refresh_from_db()
        self.assertEqual(self.lista.venta_id, response.json()['venta_id'])
        self.assertEqual(self.client.post('/ventas/api/cobrar/', datos, content_type='application/json').status_code, 400)

    def test_identificador_invalido_no_produce_error_servidor(self):
        response = self.client.post('/ventas/api/cobrar/', {'lista_ia_id': 'invalido'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
