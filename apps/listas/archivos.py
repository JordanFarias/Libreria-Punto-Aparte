def detectar_mime(datos):
    """Devuelve el tipo MIME según la firma del contenido, no el nombre del archivo."""
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    if b"%PDF-" in datos[:1024]:
        return "application/pdf"
    return None
