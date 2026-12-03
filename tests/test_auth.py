"""Tests automáticos de la Práctica 4 (autenticación con tokens).

Ejecutar desde la carpeta del proyecto con:  pytest -v
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from main import app, tienda
from Services.Auth_service import create_access_token

client = TestClient(app)

ADMIN = {
    "nombre": "Admin",
    "email": "admin@tienda.com",
    "password": "admin123",
    "tipo": "administrador",
}
CLIENTE = {
    "nombre": "Paula",
    "email": "paula@uie.edu",
    "password": "paula123",
    "tipo": "cliente",
    "direccion_postal": "Calle Mayor 1",
}
OTRO = {
    "nombre": "Luis",
    "email": "luis@uie.edu",
    "password": "luis1234",
    "tipo": "cliente",
    "direccion_postal": "Calle Sol 2",
}
PRODUCTO = {"tipo": "generico", "nombre": "Taza", "precio": 5.5, "stock": 10}


@pytest.fixture(autouse=True)
def tienda_vacia():
    """Antes de cada test se vacía la tienda (los datos están en memoria)."""
    tienda.usuarios.clear()
    tienda.productos.clear()
    tienda.pedidos.clear()


def registrar(usuario):
    return client.post("/usuarios", json=usuario)


def token_de(usuario):
    datos = {"username": usuario["email"], "password": usuario["password"]}
    return client.post("/token", data=datos).json()["access_token"]


def cabecera(token):
    return {"Authorization": f"Bearer {token}"}


# ----- Registro y consulta de usuarios -----
def test_registro_correcto():
    respuesta = registrar(CLIENTE)
    assert respuesta.status_code == 201
    assert respuesta.json()["email"] == "paula@uie.edu"
    assert "password" not in respuesta.json()


def test_registro_duplicado_da_409():
    registrar(CLIENTE)
    repetido = dict(CLIENTE, email="PAULA@uie.edu")  # mismo email con mayúsculas
    assert registrar(repetido).status_code == 409


def test_password_demasiado_corta_da_422():
    corta = dict(CLIENTE, password="12")
    assert registrar(corta).status_code == 422


def test_listar_usuarios_sin_contrasenas():
    registrar(ADMIN)
    registrar(CLIENTE)
    respuesta = client.get("/usuarios")
    assert respuesta.status_code == 200
    assert len(respuesta.json()) == 2
    assert "password" not in str(respuesta.json())


def test_contrasena_guardada_con_bcrypt():
    registrar(CLIENTE)
    guardada = tienda.obtener_usuario_por_email("paula@uie.edu").password_hash
    assert guardada != "paula123"
    assert guardada.startswith("$2b$")


# ----- Endpoint /token -----
def test_token_correcto():
    registrar(CLIENTE)
    datos = {"username": "paula@uie.edu", "password": "paula123"}
    respuesta = client.post("/token", data=datos)
    assert respuesta.status_code == 200
    assert respuesta.json()["token_type"] == "bearer"
    assert respuesta.json()["access_token"]


def test_token_con_contrasena_mala_da_401():
    registrar(CLIENTE)
    datos = {"username": "paula@uie.edu", "password": "mala"}
    assert client.post("/token", data=datos).status_code == 401


def test_token_de_usuario_inexistente_da_401():
    datos = {"username": "nadie@uie.edu", "password": "loquesea"}
    assert client.post("/token", data=datos).status_code == 401


def test_usuarios_me_devuelve_el_dueno_del_token():
    registrar(CLIENTE)
    respuesta = client.get("/usuarios/me", headers=cabecera(token_de(CLIENTE)))
    assert respuesta.status_code == 200
    assert respuesta.json()["email"] == "paula@uie.edu"


# ----- Endpoints protegidos -----
def test_crear_producto_sin_token_da_401():
    assert client.post("/productos", json=PRODUCTO).status_code == 401


def test_crear_producto_con_token_falso_da_401():
    respuesta = client.post("/productos", json=PRODUCTO, headers=cabecera("inventado"))
    assert respuesta.status_code == 401


def test_token_caducado_da_401():
    registrar(ADMIN)
    caducado = create_access_token({"sub": ADMIN["email"]}, timedelta(minutes=-1))
    respuesta = client.post("/productos", json=PRODUCTO, headers=cabecera(caducado))
    assert respuesta.status_code == 401


def test_crear_producto_como_cliente_da_403():
    registrar(CLIENTE)
    respuesta = client.post("/productos", json=PRODUCTO, headers=cabecera(token_de(CLIENTE)))
    assert respuesta.status_code == 403


def test_crear_y_borrar_producto_como_admin():
    registrar(ADMIN)
    token = token_de(ADMIN)
    creado = client.post("/productos", json=PRODUCTO, headers=cabecera(token))
    assert creado.status_code == 201
    ruta = "/productos/" + creado.json()["id"]
    assert client.delete(ruta).status_code == 401
    assert client.delete(ruta, headers=cabecera(token)).status_code == 200


def test_pedido_protegido_y_solo_a_tu_nombre():
    registrar(ADMIN)
    cliente_id = registrar(CLIENTE).json()["id"]
    registrar(OTRO)
    producto = client.post("/productos", json=PRODUCTO, headers=cabecera(token_de(ADMIN)))
    pedido = {
        "cliente_id": cliente_id,
        "items": [{"producto_id": producto.json()["id"], "cantidad": 2}],
    }
    assert client.post("/pedidos", json=pedido).status_code == 401
    otro = client.post("/pedidos", json=pedido, headers=cabecera(token_de(OTRO)))
    assert otro.status_code == 403
    bueno = client.post("/pedidos", json=pedido, headers=cabecera(token_de(CLIENTE)))
    assert bueno.status_code == 201
    assert bueno.json()["total"] == 11.0


def test_ver_pedidos_solo_propios_o_admin():
    registrar(ADMIN)
    cliente_id = registrar(CLIENTE).json()["id"]
    registrar(OTRO)
    ruta = f"/usuarios/{cliente_id}/pedidos"
    assert client.get(ruta).status_code == 401
    assert client.get(ruta, headers=cabecera(token_de(OTRO))).status_code == 403
    assert client.get(ruta, headers=cabecera(token_de(CLIENTE))).status_code == 200
    assert client.get(ruta, headers=cabecera(token_de(ADMIN))).status_code == 200
