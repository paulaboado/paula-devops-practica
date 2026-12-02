"""Módulo de seguridad: contraseñas con bcrypt y tokens JWT (Práctica 4)."""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

# Clave secreta para firmar los tokens. Se lee de la variable de entorno
# SECRET_KEY; el valor por defecto solo sirve para pruebas en local.
SECRET_KEY = os.getenv("SECRET_KEY", "clave-solo-para-pruebas-cambiala")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15


def get_password_hash(password: str) -> str:
    """Devuelve el hash bcrypt (con salt aleatorio) de una contraseña.

    Args:
        password (str): Contraseña en texto plano.

    Returns:
        str: Hash que se guarda en lugar de la contraseña.
    """
    # bcrypt solo usa los primeros 72 bytes de la contraseña
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Comprueba si una contraseña coincide con su hash.

    Args:
        plain_password (str): Contraseña que envía el usuario.
        hashed_password (str): Hash guardado al registrarse.

    Returns:
        bool: True si la contraseña es correcta.
    """
    return bcrypt.checkpw(
        plain_password.encode("utf-8")[:72], hashed_password.encode("utf-8")
    )


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Crea un token JWT firmado con fecha de caducidad.

    Args:
        data (dict): Datos que van dentro del token (por ejemplo {"sub": email}).
        expires_delta (Optional[timedelta]): Duración del token. Por defecto, 15 min.

    Returns:
        str: Token JWT.
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[str]:
    """Comprueba la firma y la caducidad del token y devuelve el email (sub).

    Args:
        token (str): Token JWT recibido en la cabecera Authorization.

    Returns:
        Optional[str]: Email del usuario o None si el token no es válido.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:  # firma incorrecta, token caducado o mal formado
        return None
    return payload.get("sub")
