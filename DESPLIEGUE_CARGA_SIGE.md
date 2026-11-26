# Despliegue del módulo Carga SIGE

Sin migraciones nuevas: ya se aplicaron en la BD compartida.

## Prueba local
1. `python backend/produccion/01_respaldo.py` (respaldo CSV, solo lectura).
2. Backend: `cd backend; python -m uvicorn main:app --reload --port 8000`. Frontend: `cd frontend-matriculas; npm run dev`.
3. Entrar como diego.cabrera@slepvalparaiso.cl, menú "Carga SIGE".
4. Subir los archivos del RBD 14678 (2 .xls SIGE + 1 .xlsx planilla), Analizar, revisar la simulación, Aplicar.
5. Verificar en la app. "Aplicar todos" se habilita tras 3 colegios aplicados.
6. Reversa: botón Revertir en el historial de cargas.

## Servidor
```
cd /opt/bitnami/nginx/apps/matriculas
git pull origin main
# agregar a backend/.env: CARGA_SIGE_USUARIOS=diego.cabrera@slepvalparaiso.cl
cd backend && ./venv/bin/pip install -r requirements.txt
sudo systemctl restart matriculas-backend
sudo journalctl -u matriculas-backend -n 30
cd ../frontend-matriculas && npm ci && npm run build
```
Nginx (`/opt/bitnami/nginx/conf/server_blocks/14-matriculas-https.conf`), dentro de `location /api/`:
```
client_max_body_size 25m;
proxy_read_timeout 300s;
```
Luego `sudo /opt/bitnami/nginx/sbin/nginx -t` y `sudo /opt/bitnami/ctlscript.sh restart nginx`.

## Rollback
Revertir cada carga desde la pantalla. Código: `git revert` del commit y redeploy.
