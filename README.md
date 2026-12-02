# paula-devops-practica
**Autora:** Paula Boado Ferreira
**Asignatura:** Arquitectura del Software

## Descripción
API REST de una tienda online desarrollada con FastAPI en la Práctica 2.
Permite registrar usuarios (clientes y administradores), gestionar productos
(genéricos, electrónicos y ropa) y realizar pedidos con control de stock.
Los datos se guardan en memoria mientras la aplicación está en marcha.

En la Práctica 3.2 la API se ha contenerizado con Docker y la imagen está
publicada en Docker Hub.

En la Práctica 4 se ha añadido autenticación con tokens JWT (OAuth2, flujo
"password"): registro de usuarios con contraseña cifrada con bcrypt, login en
`/token` y endpoints protegidos que exigen el token.

## Estructura del proyecto
```
paula-devops-practica/
├── src/
│   ├── main.py                 # API FastAPI: endpoints
│   ├── models/                 # Usuario, Producto, Pedido
│   └── Services/
│       ├── Tienda_service.py   # Lógica de negocio de la tienda
│       └── Auth_service.py     # bcrypt y tokens JWT (Práctica 4)
├── tests/
│   └── test_auth.py            # Tests automáticos de la autenticación (pytest)
├── Dockerfile                  # Receta de la imagen Docker
├── .dockerignore               # Lo que no entra en la imagen
├── requirements.txt            # Dependencias con versiones fijadas
├── requirements-dev.txt        # Dependencias para los tests (pytest)
├── pytest.ini                  # Configuración de pytest
├── .gitignore
└── README.md
```

## Requisitos
- Python 3.12 o superior (para ejecutar sin Docker)
- Docker Desktop (para ejecutar con Docker)

## Cómo ejecutar sin Docker
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd src && uvicorn main:app --reload
```
Después abre http://127.0.0.1:8000/docs

## Tests automáticos
```bash
pip install -r requirements-dev.txt
pytest -v
```
Son 16 tests que comprueban el registro, los duplicados, el login en `/token`,
el hash bcrypt, los tokens falsos o caducados y los endpoints protegidos.

## Docker

### Imagen publicada
https://hub.docker.com/r/paulabetanzos2006/paula-devops-practica
Etiquetas: `1.0.0` y `latest` (para `linux/amd64` y `linux/arm64`).

### 1. Construir la imagen (2.0.0 = Práctica 4)
```bash
docker build -t paula-devops-practica:2.0.0 .
docker images paula-devops-practica
```

### 2. Ejecutar el contenedor
```bash
docker run -d --name paula-api -p 8000:8000 paula-devops-practica:2.0.0
docker logs paula-api
```
- `-d` lo deja en segundo plano.
- `--name paula-api` le da un nombre.
- `-p 8000:8000` conecta el puerto 8000 del ordenador con el del contenedor.

Usar otro puerto con la variable PORT:
```bash
docker run -d --name paula-9000 -e PORT=9000 -p 9000:9000 paula-devops-practica:2.0.0
```

Parar y borrar:
```bash
docker rm -f paula-api paula-9000
```

### 3. Descargar la imagen de Docker Hub (pull)
```bash
docker pull paulabetanzos2006/paula-devops-practica:1.0.0
docker run -d --name paula-hub -p 8000:8000 paulabetanzos2006/paula-devops-practica:1.0.0
```

### 4. Publicar una nueva versión (push)
```bash
docker login
IMG=paulabetanzos2006/paula-devops-practica
docker buildx build --platform linux/amd64,linux/arm64 -t $IMG:2.0.0 -t $IMG:latest --push .
```

### Variables de entorno
| Variable | Valor por defecto | Para qué sirve |
|----------|-------------------|----------------|
| `PORT` | `8000` | Puerto en el que escucha Uvicorn dentro del contenedor |
| `SECRET_KEY` | clave de pruebas | Clave con la que se firman los tokens JWT |

La clave por defecto solo vale para probar en local. Para usar una propia:
```bash
CLAVE=$(openssl rand -hex 32)
docker run -d --name paula-api -e SECRET_KEY=$CLAVE -p 8000:8000 paula-devops-practica:2.0.0
```

### Pruebas
1. Abre http://localhost:8000/docs y verás Swagger con Usuarios, Productos y Pedidos.
2. Crea un administrador y un cliente, pulsa Authorize y crea un producto y un
   pedido de 2 unidades: el total sale 11.0 y el stock baja de 10 a 8.
3. El contenedor no se ejecuta como root: `docker exec paula-api whoami` devuelve `appuser`.

## Endpoints
| Método | Ruta | Token | Descripción |
|--------|------|-------|-------------|
| POST | `/token` | No | Login: email (en `username`) y contraseña. Devuelve el token |
| POST | `/usuarios` | No | Registra un cliente o un administrador (email no repetido) |
| GET | `/usuarios` | No | Lista los usuarios (sin contraseñas) |
| GET | `/usuarios/me` | Sí | Datos del usuario dueño del token |
| GET | `/usuarios/{usuario_id}` | No | Obtiene un usuario |
| POST | `/productos` | Sí (admin) | Crea un producto (generico, electronico o ropa) |
| GET | `/productos` | No | Lista los productos |
| GET | `/productos/{producto_id}` | No | Obtiene un producto |
| DELETE | `/productos/{producto_id}` | Sí (admin) | Elimina un producto |
| POST | `/pedidos` | Sí | Crea un pedido a tu nombre y descuenta el stock |
| GET | `/usuarios/{cliente_id}/pedidos` | Sí | Pedidos de un cliente (él mismo o un admin) |

## Autenticación (Práctica 4)
- Las contraseñas no se guardan nunca en claro: se guarda su hash **bcrypt** (con salt).
- `POST /token` recibe un formulario OAuth2 (`username` = email, `password`) y
  devuelve `{"access_token": "...", "token_type": "bearer"}`.
- El token es un **JWT** firmado con HS256 y caduca a los **15 minutos**.
- Los endpoints protegidos leen la cabecera `Authorization: Bearer <token>`.

Códigos de respuesta:
| Código | Cuándo |
|--------|--------|
| 401 | Sin token, token falso o caducado, o login con datos incorrectos |
| 403 | Token válido pero sin permiso (no eres admin, o es otro cliente) |
| 409 | Registro con un email que ya existe |
| 422 | Datos con formato incorrecto (por ejemplo, contraseña de menos de 4 caracteres) |

### Probarlo en Swagger
1. `POST /usuarios` para crear un administrador y un cliente (con `password`).
2. Botón **Authorize** (candado): en `username` el email y en `password` la contraseña.
3. Ya puedes usar los endpoints con candado. Sin autorizar devuelven 401.

## Flujo de trabajo con Git
- `main`: rama estable y protegida. Solo recibe cambios mediante Pull Request.
- `feature/`: una rama por tarea (`feature/docs`, `feature/docker`).
- Commits pequeños con prefijo: `feat:`, `docs:`, `chore:`, `fix:`.
