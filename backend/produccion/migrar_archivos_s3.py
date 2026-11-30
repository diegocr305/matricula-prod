"""Prueba la conexión S3 (Supabase Storage) y sube al bucket los archivos guardados en disco local.

Conserva la misma clave (ruta relativa dentro de STORAGE_LOCAL_DIR), así las rutas guardadas en la BD
siguen siendo válidas. No borra nada del disco. DRY-RUN por defecto.
  python produccion/migrar_archivos_s3.py --probar      # solo prueba conexión (sube y borra un archivo de prueba)
  python produccion/migrar_archivos_s3.py               # lista lo que subiría
  python produccion/migrar_archivos_s3.py --apply       # sube los que aún no existen en el bucket
Requiere en backend/.env: STORAGE_PROVIDER=s3 y las variables S3_*.
"""
import mimetypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from services import storage_service  # noqa: E402


def main():
    if not storage_service.es_almacenamiento_s3():
        sys.exit("STORAGE_PROVIDER no es 's3' o faltan S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY en el .env.")
    s3 = storage_service._get_s3_client()
    bucket = config.S3_BUCKET_NAME
    if "--probar" in sys.argv:
        # el bucket solo acepta PDF/JPG/PNG: se prueba con un PDF mínimo
        s3.put_object(Bucket=bucket, Key="_prueba/conexion.pdf", Body=b"%PDF-1.4\n%%EOF\n", ContentType="application/pdf")
        s3.delete_object(Bucket=bucket, Key="_prueba/conexion.pdf")
        print(f"Conexion S3 OK con el bucket '{bucket}'.")
        return
    base = Path(config.STORAGE_LOCAL_DIR)
    archivos = [p for p in base.rglob("*") if p.is_file()] if base.exists() else []
    aplicar = "--apply" in sys.argv
    subidos = ya = 0
    for p in archivos:
        clave = p.relative_to(base).as_posix()
        try:
            s3.head_object(Bucket=bucket, Key=clave)
            ya += 1
            continue
        except Exception:
            pass
        if aplicar:
            s3.put_object(Bucket=bucket, Key=clave, Body=p.read_bytes(),
                          ContentType=mimetypes.guess_type(p.name)[0] or "application/pdf")
        subidos += 1
    print(f"Archivos locales: {len(archivos)} | ya en el bucket: {ya} | "
          f"{'subidos' if aplicar else 'por subir'}: {subidos}")
    if not aplicar:
        print("DRY-RUN. Use --apply para subir.")


if __name__ == "__main__":
    main()
