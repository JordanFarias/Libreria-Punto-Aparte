import pytest
from django.db import IntegrityError, transaction

from apps.inventario.models import Producto
from apps.ventas import integraciones, services
from apps.ventas.excepciones import MotivoObligatorio, SinPermiso, VentaYaAnulada
from apps.ventas.models import DetalleVenta, Pago, Venta

pytestmark = pytest.mark.django_db


@pytest.fixture
def venta(reglas_iva, vendedor, crear_producto):
    p = crear_producto(precio=10000, stock=5)
    return services.crear_venta(
        vendedor, [{"producto_id": p.pk, "cantidad": 3}], [{"medio": "efectivo", "monto": 30000}]
    )


def stock_de(venta):
    return Producto.objects.get(pk=venta.detalles.get().producto_id).stock_actual


def test_admin_anula_y_repone_stock(venta, admin_user, monkeypatch, django_capture_on_commit_callbacks):
    eventos = []
    monkeypatch.setattr(integraciones, "registrar_auditoria", lambda *a: eventos.append(a))
    assert stock_de(venta) == 2
    with django_capture_on_commit_callbacks(execute=True):
        anulada = services.anular_venta(venta, admin_user, "  Error de digitación  ")
    venta.refresh_from_db()
    assert venta.estado == "anulada" and anulada.pk == venta.pk
    assert venta.motivo_anulacion == "Error de digitación"
    assert venta.anulada_por == admin_user and venta.fecha_anulacion is not None
    assert stock_de(venta) == 5
    # auditoría: se registra después del commit
    (evento, usuario, datos), = eventos
    assert evento == "venta_anulada" and usuario == admin_user
    assert datos["venta_id"] == venta.pk and datos["motivo"] == "Error de digitación"


def test_no_se_borra_nada(venta, admin_user):
    services.anular_venta(venta, admin_user, "motivo")
    assert (Venta.objects.count(), DetalleVenta.objects.count(), Pago.objects.count()) == (1, 1, 1)


def test_vendedor_no_puede_anular(venta, vendedor):
    with pytest.raises(SinPermiso):
        services.anular_venta(venta, vendedor, "quiero anularla")
    venta.refresh_from_db()
    assert venta.estado == "completada" and stock_de(venta) == 2


@pytest.mark.parametrize("motivo", ["", "   ", None])
def test_motivo_obligatorio(venta, admin_user, motivo):
    with pytest.raises(MotivoObligatorio):
        services.anular_venta(venta, admin_user, motivo)
    venta.refresh_from_db()
    assert venta.estado == "completada" and stock_de(venta) == 2


def test_segunda_anulacion_se_rechaza_y_no_repone_dos_veces(venta, admin_user):
    services.anular_venta(venta, admin_user, "primera")
    with pytest.raises(VentaYaAnulada):
        services.anular_venta(venta, admin_user, "segunda")
    venta.refresh_from_db()
    assert venta.motivo_anulacion == "primera" and stock_de(venta) == 5


def test_si_falla_la_reposicion_no_queda_estado_inconsistente(venta, admin_user, monkeypatch,
                                                              django_capture_on_commit_callbacks):
    eventos = []
    monkeypatch.setattr(integraciones, "registrar_auditoria", lambda *a: eventos.append(a))

    def falla(_):
        raise RuntimeError("fallo simulado")
    monkeypatch.setattr(services, "_reponer_stock", falla)
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(RuntimeError):
            services.anular_venta(venta, admin_user, "motivo")
    venta.refresh_from_db()
    assert venta.estado == "completada" and venta.motivo_anulacion == ""
    assert venta.fecha_anulacion is None and venta.anulada_por is None
    assert stock_de(venta) == 2 and eventos == []


def test_si_falla_el_cambio_de_estado_no_queda_reposicion_parcial(venta, admin_user, monkeypatch):
    original = Venta.save

    def falla(self, *a, **k):
        raise RuntimeError("fallo al guardar")
    monkeypatch.setattr(Venta, "save", falla)
    with pytest.raises(RuntimeError):
        services.anular_venta(venta, admin_user, "motivo")
    monkeypatch.setattr(Venta, "save", original)
    assert stock_de(venta) == 2 and Venta.objects.get(pk=venta.pk).estado == "completada"


def test_un_fallo_de_la_auditoria_no_deshace_la_anulacion(venta, admin_user, monkeypatch,
                                                          django_capture_on_commit_callbacks):
    from apps.auditoria import servicio

    def falla(*args, **kwargs):
        raise RuntimeError("auditoría caída")

    monkeypatch.setattr(servicio, "registrar_evento", falla)
    with django_capture_on_commit_callbacks(execute=True):
        services.anular_venta(venta, admin_user, "motivo")
    venta.refresh_from_db()
    assert venta.estado == "anulada" and stock_de(venta) == 5


def test_la_anulacion_queda_en_el_registro_de_auditoria(
    venta, admin_user, django_capture_on_commit_callbacks
):
    from apps.auditoria.models import EventoAuditoria

    with django_capture_on_commit_callbacks(execute=True):
        services.anular_venta(venta, admin_user, "Error de digitación")

    evento = EventoAuditoria.objects.get(tipo="venta_anulada")
    assert evento.usuario == admin_user
    assert evento.usuario_nombre == admin_user.username
    assert evento.detalle["venta_id"] == venta.pk
    assert evento.detalle["motivo"] == "Error de digitación"


def test_la_base_exige_datos_de_anulacion(venta, admin_user):
    with pytest.raises(IntegrityError), transaction.atomic():
        Venta.objects.filter(pk=venta.pk).update(estado="anulada")
