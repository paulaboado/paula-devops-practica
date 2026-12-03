"""Punto de entrada de la API REST de la tienda online.

main.py es la capa de exposición del servicio: define los esquemas Pydantic
(qué datos entran y salen) y los endpoints, que usan la lógica de TiendaService.

Práctica 4: se añade autenticación con tokens JWT (OAuth2 password flow).
  - POST /usuarios registra usuarios con contraseña (guardada con bcrypt).
  - POST /token devuelve un token si el email y la contraseña son correctos.
  - Algunos endpoints exigen el token en la cabecera Authorization: Bearer <token>.

Ejecutar desde la carpeta src con:  uvicorn main:app --reload
"""

from datetime import datetime, timedelta
from typing import List, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from models.Producto import Producto, ProductoElectronico, ProductoRopa
from models.Usuario import Cliente, Usuario
from Services.Auth_service import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from Services.Tienda_service import TiendaService

app = FastAPI(title="Tienda Online API")

# Una única tienda para toda la aplicación (los datos se guardan en memoria).
tienda = TiendaService()

# Esquema OAuth2 "password bearer": el token se pide en /token y después se
# envía en la cabecera Authorization: Bearer <token>
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse(url="/docs")


# =============================================================================
# PARTE 1: ESQUEMAS (Pydantic)
# =============================================================================

# ----- Usuario -----
class UsuarioCreate(BaseModel):
    nombre: str = Field(min_length=1)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=4, max_length=72)
    tipo: Literal["cliente", "administrador"]
    direccion_postal: Optional[str] = None

    # Ejemplo que muestra Swagger en "Try it out"
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "nombre": "Paula",
                    "email": "paula@uie.edu",
                    "password": "paula123",
                    "tipo": "cliente",
                    "direccion_postal": "Calle Mayor 1",
                }
            ]
        }
    }


class UsuarioRead(BaseModel):
    id: str
    nombre: str
    email: str
    es_admin: bool


# ----- Token -----
class Token(BaseModel):
    access_token: str
    token_type: str


# ----- Producto -----
class ProductoCreate(BaseModel):
    tipo: Literal["generico", "electronico", "ropa"]
    nombre: str = Field(min_length=1)
    precio: float = Field(gt=0)
    stock: int = Field(ge=0)
    meses_garantia: Optional[int] = Field(default=None, ge=0)  # solo electrónicos
    talla: Optional[str] = None  # solo ropa
    color: Optional[str] = None  # solo ropa

    model_config = {
        "json_schema_extra": {
            "examples": [{"tipo": "generico", "nombre": "Taza", "precio": 5.5, "stock": 10}]
        }
    }


class ProductoRead(BaseModel):
    id: str
    tipo: str
    nombre: str
    precio: float
    stock: int
    meses_garantia: Optional[int] = None
    talla: Optional[str] = None
    color: Optional[str] = None


# ----- Pedido -----
class PedidoItemCreate(BaseModel):
    producto_id: str
    cantidad: int = Field(gt=0)


class PedidoCreate(BaseModel):
    cliente_id: str
    items: List[PedidoItemCreate] = Field(min_length=1)


class PedidoItemRead(BaseModel):
    producto_id: str
    nombre: str
    precio_unitario: float
    cantidad: int
    subtotal: float


class PedidoRead(BaseModel):
    id: str
    fecha: datetime
    cliente_id: str
    total: float
    items: List[PedidoItemRead]


# ----- Funciones auxiliares: pasan de objeto de dominio a esquema de salida -----
def usuario_a_read(usuario) -> UsuarioRead:
    return UsuarioRead(
        id=usuario.id,
        nombre=usuario.nombre,
        email=usuario.email,
        es_admin=usuario.is_admin(),
    )


def producto_a_read(producto: Producto) -> ProductoRead:
    if isinstance(producto, ProductoElectronico):
        return ProductoRead(
            id=producto.id, tipo="electronico", nombre=producto.nombre,
            precio=producto.precio, stock=producto.stock,
            meses_garantia=producto.garantia_meses,
        )
    if isinstance(producto, ProductoRopa):
        return ProductoRead(
            id=producto.id, tipo="ropa", nombre=producto.nombre,
            precio=producto.precio, stock=producto.stock,
            talla=producto.talla, color=producto.color,
        )
    return ProductoRead(
        id=producto.id, tipo="generico", nombre=producto.nombre,
        precio=producto.precio, stock=producto.stock,
    )


def pedido_a_read(pedido) -> PedidoRead:
    items = []
    for producto, cantidad in pedido.productos_cantidad.items():
        items.append(PedidoItemRead(
            producto_id=producto.id,
            nombre=producto.nombre,
            precio_unitario=producto.precio,
            cantidad=cantidad,
            subtotal=producto.precio * cantidad,
        ))
    return PedidoRead(
        id=pedido.id,
        fecha=pedido.fecha,
        cliente_id=pedido.cliente.id,
        total=pedido.total,
        items=items,
    )


# =============================================================================
# PARTE 2: AUTENTICACIÓN (Práctica 4)
# =============================================================================

def authenticate_user(email: str, password: str) -> Optional[Usuario]:
    """Devuelve el usuario si el email existe y la contraseña es correcta."""
    usuario = tienda.obtener_usuario_por_email(email)
    if usuario is None or usuario.password_hash is None:
        return None
    if not verify_password(password, usuario.password_hash):
        return None
    return usuario


def get_current_user(token: str = Depends(oauth2_scheme)) -> Usuario:
    """Dependencia: lee el token, lo valida y devuelve el usuario que lo envía.

    Si falta el token, FastAPI ya responde 401 por sí solo (oauth2_scheme).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token no válido o caducado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    email = decode_access_token(token)
    if email is None:
        raise credentials_exception
    usuario = tienda.obtener_usuario_por_email(email)
    if usuario is None:
        raise credentials_exception
    return usuario


def get_current_admin(usuario: Usuario = Depends(get_current_user)) -> Usuario:
    """Dependencia: además de tener token, el usuario debe ser administrador."""
    if not usuario.is_admin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un administrador puede hacer esta operación",
        )
    return usuario


@app.post("/token", response_model=Token, tags=["Autenticación"])
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    """Login: en "username" se escribe el EMAIL del usuario."""
    usuario = authenticate_user(form_data.username, form_data.password)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(
        data={"sub": usuario.email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {"access_token": access_token, "token_type": "bearer"}


# =============================================================================
# PARTE 3: ENDPOINTS
# =============================================================================

# ----- Usuarios -----
@app.post("/usuarios", response_model=UsuarioRead, status_code=201, tags=["Usuarios"])
def crear_usuario(usuario: UsuarioCreate):
    """Registro de usuarios (público). No permite dos usuarios con el mismo email."""
    email = usuario.email.strip().lower()
    if tienda.obtener_usuario_por_email(email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese email",
        )
    if usuario.tipo == "cliente" and not usuario.direccion_postal:
        raise HTTPException(status_code=400, detail="Un cliente necesita dirección postal")

    nuevo = tienda.registrar_usuario(
        usuario.nombre,
        email,
        usuario.tipo,
        usuario.direccion_postal,
        get_password_hash(usuario.password),  # nunca se guarda la contraseña en claro
    )
    return usuario_a_read(nuevo)


@app.get("/usuarios/me", response_model=UsuarioRead, tags=["Usuarios"])
def leer_usuario_actual(usuario_actual: Usuario = Depends(get_current_user)):
    """Devuelve el usuario dueño del token (requiere token)."""
    return usuario_a_read(usuario_actual)


@app.get("/usuarios/{usuario_id}", response_model=UsuarioRead, tags=["Usuarios"])
def obtener_usuario(usuario_id: str):
    usuario = tienda.obtener_usuario(usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return usuario_a_read(usuario)


@app.get("/usuarios", response_model=List[UsuarioRead], tags=["Usuarios"])
def listar_usuarios():
    """Lista los usuarios existentes (sin contraseñas)."""
    return [usuario_a_read(u) for u in tienda.listar_usuarios()]


# ----- Productos -----
@app.post("/productos", response_model=ProductoRead, status_code=201,
          response_model_exclude_none=True, tags=["Productos"])
def crear_producto(producto: ProductoCreate, admin: Usuario = Depends(get_current_admin)):
    """Crea un producto. PROTEGIDO: requiere token de un administrador."""
    if producto.tipo == "electronico":
        if producto.meses_garantia is None:
            raise HTTPException(status_code=400, detail="Un electrónico necesita meses_garantia")
        nuevo = ProductoElectronico(
            producto.nombre, producto.precio, producto.stock, producto.meses_garantia
        )
    elif producto.tipo == "ropa":
        if not producto.talla or not producto.color:
            raise HTTPException(status_code=400, detail="La ropa necesita talla y color")
        nuevo = ProductoRopa(
            producto.nombre, producto.precio, producto.stock, producto.talla, producto.color
        )
    else:
        nuevo = Producto(producto.nombre, producto.precio, producto.stock)

    tienda.anadir_producto(nuevo)
    return producto_a_read(nuevo)


@app.get("/productos", response_model=List[ProductoRead], response_model_exclude_none=True,
         tags=["Productos"])
def listar_productos():
    return [producto_a_read(p) for p in tienda.listar_productos()]


@app.get("/productos/{producto_id}", response_model=ProductoRead,
         response_model_exclude_none=True, tags=["Productos"])
def obtener_producto(producto_id: str):
    producto = tienda.obtener_producto(producto_id)
    if producto is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return producto_a_read(producto)


@app.delete("/productos/{producto_id}", tags=["Productos"])
def eliminar_producto(producto_id: str, admin: Usuario = Depends(get_current_admin)):
    """Elimina un producto. PROTEGIDO: requiere token de un administrador."""
    if not tienda.eliminar_producto(producto_id):
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return {"mensaje": "Producto eliminado correctamente"}


# ----- Pedidos -----
@app.post("/pedidos", response_model=PedidoRead, status_code=201, tags=["Pedidos"])
def crear_pedido(pedido: PedidoCreate, usuario_actual: Usuario = Depends(get_current_user)):
    """Crea un pedido. PROTEGIDO: requiere token y solo a nombre propio."""
    # 1. El cliente debe existir y ser un Cliente (no un administrador)
    cliente = tienda.obtener_usuario(pedido.cliente_id)
    if cliente is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if not isinstance(cliente, Cliente):
        raise HTTPException(status_code=400, detail="Solo los clientes pueden hacer pedidos")
    # 1b. Con el token sabemos quién es: no puede pedir en nombre de otro
    if cliente.id != usuario_actual.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes hacer pedidos a tu nombre",
        )

    # 2. Juntamos las líneas en un diccionario {producto_id: cantidad},
    #    que es lo que espera TiendaService.realizar_pedido
    productos_solicitados = {}
    for item in pedido.items:
        productos_solicitados[item.producto_id] = (
            productos_solicitados.get(item.producto_id, 0) + item.cantidad
        )

    # 3. Cada producto debe existir y tener stock suficiente
    for producto_id, cantidad in productos_solicitados.items():
        producto = tienda.obtener_producto(producto_id)
        if producto is None:
            raise HTTPException(status_code=404, detail=f"Producto {producto_id} no encontrado")
        if not producto.hay_stock(cantidad):
            raise HTTPException(
                status_code=400, detail=f"Stock insuficiente para '{producto.nombre}'"
            )

    # 4. Todo correcto: TiendaService crea el pedido y descuenta el stock
    nuevo = tienda.realizar_pedido(pedido.cliente_id, productos_solicitados)
    return pedido_a_read(nuevo)


@app.get("/usuarios/{cliente_id}/pedidos", response_model=List[PedidoRead],
         tags=["Pedidos"])
def pedidos_de_cliente(cliente_id: str, usuario_actual: Usuario = Depends(get_current_user)):
    """Pedidos de un cliente. PROTEGIDO: el propio cliente o un administrador."""
    if tienda.obtener_usuario(cliente_id) is None:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if usuario_actual.id != cliente_id and not usuario_actual.is_admin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes ver los pedidos de otro usuario",
        )
    return [pedido_a_read(p) for p in tienda.listar_pedidos_usuario(cliente_id)]


# Permite arrancar la API también con el botón "Run" o con: python3 main.py
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
