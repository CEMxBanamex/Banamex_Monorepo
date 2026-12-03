"""Piezas compartidas del contrato del chat: la entrada de una consulta y el formato SSE.

El endpoint provisional POST /api/chat/consulta (respuesta fija, sin autenticación) se quitó: el chat real es
POST /api/chat/stream, que exige identidad.
"""

from pydantic import BaseModel, ConfigDict, Field

from contratos.eventos_sse import PasoEvent, RespuestaEvent

class ConsultaChat(BaseModel):
    """Datos que enviaría la pantalla del chat."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    mensaje: str = Field(min_length=1, max_length=2000)
    caso_id: str | None = Field(default=None, min_length=1, max_length=100)


def formar_evento(
    nombre: str,
    contenido: PasoEvent | RespuestaEvent,
) -> str:
    """Convierte los datos al formato de un evento SSE."""

    return f"event: {nombre}\ndata: {contenido.model_dump_json()}\n\n"
