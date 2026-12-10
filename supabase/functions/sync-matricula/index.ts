// Edge Function: sync-matricula (v10)
// Callbacks de SIMPLE (tramites.slepvalparaiso.gob.cl) para la firma de matrícula con Clave Única.
//
// Eventos:
//  - listar_pendientes: recibe rut_firmante (Clave Única) y devuelve los establecimientos y alumnos
//    con matrícula pendiente de firma de ese apoderado (principal o suplente), año vigente.
//  - firma: registra la firma. Se identifica la matrícula por id_matricula (lo que el apoderado
//    eligió en el formulario). Compatibilidad: si no viene id_matricula, usa rut_alumno + anio_escolar.
//  - ingreso: legado (solo con rut_alumno). No está cableado en el formulario.
//
// Reglas:
//  - estado_firma se escribe "Firmada" / "Pendiente".
//  - El firmante (RUT Clave Única) es obligatorio y debe ser apoderado principal o suplente.
//  - Una matrícula ya firmada por otro trámite no se firma de nuevo (409).
//  - Firma repetida del mismo trámite -> upsert por simple_tramite_id.
//
// Seguridad: header x-simple-token == SIMPLE_API_TOKEN. verify_jwt=false (SIMPLE no manda JWT).
// SIMPLE pega &_token=<csrf> al cuerpo y envía "null"/"false" en campos vacíos: se normaliza.
// Los logs no incluyen datos personales: solo evento, código y nombres de campos vacíos.

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;
const SERVICE_ROLE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const SIMPLE_API_TOKEN = Deno.env.get("SIMPLE_API_TOKEN") ?? "";

const supabase = createClient(SUPABASE_URL, SERVICE_ROLE, {
  db: { schema: "matriculas" },
  auth: { persistSession: false },
});

function corsHeaders(req: Request): Record<string, string> {
  const reqHeaders = req.headers.get("access-control-request-headers");
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": reqHeaders ?? "Content-Type, Authorization, apikey, x-simple-token",
  };
}

function json(body: unknown, status: number, req: Request): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders(req) },
  });
}

// Respuesta de error con código estable, y log sin datos personales.
function fallo(
  req: Request,
  status: number,
  code: string,
  error: string,
  evento: string,
  camposVacios: string[] = [],
): Response {
  console.warn(`[sync-matricula] evento=${evento} status=${status} code=${code} campos_vacios=${camposVacios.join(",")}`);
  return json({ ok: false, code, error }, status, req);
}

// SIMPLE reemplaza vacíos por "null"/"false" y deja "@@x"/"@!x" si la variable no existe.
function esVacio(v: unknown): boolean {
  if (v === null || v === undefined) return true;
  const s = String(v).trim();
  if (s === "") return true;
  const l = s.toLowerCase();
  return l === "null" || l === "false" || l === "undefined" || s.startsWith("@@") || s.startsWith("@!");
}
function texto(v: unknown): string {
  return esVacio(v) ? "" : String(v).trim();
}
function normalizarRut(rut: unknown): string {
  return texto(rut).replace(/[.\-\s]/g, "").toUpperCase();
}

function parseBody(raw: string): Record<string, unknown> {
  if (!raw) return {};
  const intentos: string[] = [raw, raw.replace(/&_?token=[^&]*/gi, "")];
  const llave = raw.indexOf("{");
  const cierre = raw.lastIndexOf("}");
  if (llave !== -1 && cierre !== -1 && cierre > llave) intentos.push(raw.slice(llave, cierre + 1));
  for (const t of intentos) {
    try {
      const obj = JSON.parse(t.trim());
      if (obj && typeof obj === "object") return obj as Record<string, unknown>;
    } catch { /* siguiente */ }
  }
  try {
    const params = new URLSearchParams(raw);
    const obj: Record<string, unknown> = {};
    for (const [k, v] of params.entries()) {
      if (k === "_token" || k === "token") continue;
      obj[k] = v;
    }
    if (Object.keys(obj).length > 0) return obj;
  } catch { /* nada */ }
  return {};
}

async function leerApoderado(id: number | null) {
  if (!id) return null;
  const { data } = await supabase
    .from("apoderado")
    .select("rut_pasaporte, correo_electronico, nombres, apellido_paterno, apellido_materno")
    .eq("id_apoderado", id)
    .limit(1)
    .maybeSingle();
  if (!data) return null;
  const nombre = [data.nombres, data.apellido_paterno, data.apellido_materno]
    .filter((p) => p && String(p).trim() !== "")
    .map((p) => String(p).trim().replace(/\b\w/g, (c) => c.toUpperCase()))
    .join(" ");
  return { rut: normalizarRut(data.rut_pasaporte), correo: data.correo_electronico ?? "", nombre };
}

interface FilaMatricula {
  id_matricula: number;
  anio_escolar: number;
  rut_alumno: string;
  id_apoderado_principal: number | null;
  id_apoderado_suplente: number | null;
  estado: string | null;
  estado_firma: string | null;
  estado_renovacion: string | null;
  metodo_firma: string | null;
}

// Ubica la matrícula por id_matricula (flujo nuevo).
async function buscarPorId(id: number): Promise<FilaMatricula | null> {
  const { data: m } = await supabase
    .from("matricula")
    .select("id_matricula, anio_escolar, id_estudiante, estado, estado_firma, estado_renovacion, metodo_firma")
    .eq("id_matricula", id)
    .limit(1)
    .maybeSingle();
  if (!m) return null;
  const { data: e } = await supabase
    .from("estudiante")
    .select("run_ipe, id_apoderado_principal, id_apoderado_suplente")
    .eq("id_estudiante", m.id_estudiante)
    .limit(1)
    .maybeSingle();
  if (!e) return null;
  return {
    id_matricula: m.id_matricula,
    anio_escolar: m.anio_escolar,
    rut_alumno: normalizarRut(e.run_ipe),
    id_apoderado_principal: e.id_apoderado_principal,
    id_apoderado_suplente: e.id_apoderado_suplente,
    estado: m.estado,
    estado_firma: m.estado_firma,
    estado_renovacion: m.estado_renovacion,
    metodo_firma: m.metodo_firma,
  };
}

// Ubica la matrícula por RUT del alumno + año (flujo legado).
async function buscarPorRut(rutAlumno: string, anio: number | null): Promise<FilaMatricula | null> {
  const { data, error } = await supabase.rpc("buscar_matricula_por_rut", { p_rut: rutAlumno, p_anio: anio });
  if (error) throw new Error(error.message);
  const f = Array.isArray(data) ? data[0] : data;
  if (!f) return null;
  const { data: m } = await supabase
    .from("matricula")
    .select("estado_firma, estado_renovacion, metodo_firma")
    .eq("id_matricula", f.id_matricula)
    .limit(1)
    .maybeSingle();
  return {
    id_matricula: f.id_matricula,
    anio_escolar: f.anio_escolar,
    rut_alumno: rutAlumno,
    id_apoderado_principal: f.id_apoderado_principal,
    id_apoderado_suplente: f.id_apoderado_suplente,
    estado: f.estado,
    estado_firma: m?.estado_firma ?? null,
    estado_renovacion: m?.estado_renovacion ?? null,
    metodo_firma: m?.metodo_firma ?? null,
  };
}

// ---------------------------------------------------------------- listar_pendientes
async function listarPendientes(payload: Record<string, unknown>, req: Request): Promise<Response> {
  const rut = normalizarRut(payload["rut_firmante"]);
  if (!rut) return fallo(req, 400, "rut_ausente", "No se pudo identificar al apoderado.", "listar_pendientes", ["rut_firmante"]);

  const { data, error } = await supabase.rpc("pendientes_por_apoderado", { p_rut: rut });
  if (error) {
    console.warn("[sync-matricula] evento=listar_pendientes code=error_db");
    return json({ ok: false, code: "error_db", error: "No se pudo consultar las matrículas." }, 500, req);
  }

  const grupos = new Map<number, { id_establecimiento: number; nombre: string; alumnos: unknown[] }>();
  let anio: number | null = null;
  for (const f of (data ?? []) as Array<Record<string, unknown>>) {
    const idEst = Number(f.id_establecimiento);
    anio = Number(f.anio_escolar);
    if (!grupos.has(idEst)) grupos.set(idEst, { id_establecimiento: idEst, nombre: String(f.establecimiento), alumnos: [] });
    grupos.get(idEst)!.alumnos.push({
      id_matricula: Number(f.id_matricula),
      alumno: String(f.alumno),
      curso: String(f.curso ?? ""),
      run: String(f.run ?? ""),
    });
  }
  const establecimientos = [...grupos.values()];
  console.log(`[sync-matricula] evento=listar_pendientes establecimientos=${establecimientos.length}`);
  return json({ ok: true, evento: "listar_pendientes", anio_escolar: anio, establecimientos }, 200, req);
}

// ---------------------------------------------------------------- firma / ingreso
async function procesar(evento: string, payload: Record<string, unknown>, req: Request): Promise<Response> {
  const idMatriculaPayload = Number(texto(payload["id_matricula"]));
  const rutAlumnoPayload = normalizarRut(payload["rut_alumno"]);
  const anioTexto = texto(payload["anio_escolar"]);
  const anio = anioTexto ? Number(anioTexto) : null;

  let fila: FilaMatricula | null;
  const usaId = Number.isInteger(idMatriculaPayload) && idMatriculaPayload > 0;
  if (usaId) {
    fila = await buscarPorId(idMatriculaPayload);
  } else if (rutAlumnoPayload) {
    fila = await buscarPorRut(rutAlumnoPayload, anio);
  } else {
    return fallo(req, 400, "alumno_no_indicado", "Debe elegir un alumno.", evento, ["id_matricula", "rut_alumno"]);
  }
  if (!fila) return fallo(req, 404, "matricula_no_encontrada", "No se encontró la matrícula.", evento);

  const principal = await leerApoderado(fila.id_apoderado_principal);
  const suplente = await leerApoderado(fila.id_apoderado_suplente);
  const tramiteId = texto(payload["simple_tramite_id"]) || null;

  if (evento === "ingreso") {
    const { error } = await supabase.from("firma_matricula").upsert({
      id_matricula: fila.id_matricula,
      simple_tramite_id: tramiteId,
      rut_alumno: fila.rut_alumno,
      rut_apoderado: principal?.rut ?? suplente?.rut ?? "",
      anio_escolar: fila.anio_escolar,
      estado: "pendiente",
      correo_apoderado: principal?.correo ?? suplente?.correo ?? "",
    }, { onConflict: "simple_tramite_id", ignoreDuplicates: true });
    if (error) return fallo(req, 500, "error_db", "No se pudo registrar el ingreso.", evento);
    await supabase.from("matricula").update({ estado_firma: "Pendiente" }).eq("id_matricula", fila.id_matricula);
    return json({ ok: true, evento, id_matricula: fila.id_matricula, estado: "Pendiente" }, 200, req);
  }

  // ---- firma
  const rutFirmante = normalizarRut(payload["rut_firmante"]);
  if (!rutFirmante) {
    return fallo(req, 422, "firmante_ausente", "No se pudo identificar al firmante con Clave Única.", evento, ["rut_firmante"]);
  }
  if (!principal && !suplente) {
    return fallo(req, 422, "sin_apoderado", "El alumno no tiene apoderado registrado. Debe completarlo el establecimiento.", evento);
  }
  const rutsValidos = [principal?.rut, suplente?.rut].filter((r) => r && r !== "");
  if (!rutsValidos.includes(rutFirmante)) {
    return fallo(req, 409, "firmante_no_corresponde", "Su RUT no corresponde al apoderado (titular ni suplente) de este alumno.", evento);
  }
  if (usaId && fila.estado !== "Activa" && fila.estado !== "Pendiente Firma") {
    return fallo(req, 409, "matricula_no_activa", "La matrícula no está activa.", evento);
  }
  if (String(fila.estado_firma ?? "").toLowerCase() === "firmada") {
    const { data: previa } = await supabase
      .from("firma_matricula")
      .select("id_firma")
      .eq("id_matricula", fila.id_matricula)
      .eq("simple_tramite_id", tramiteId ?? "")
      .limit(1)
      .maybeSingle();
    if (!previa) return fallo(req, 409, "ya_firmada", "Esta matrícula ya fue firmada.", evento);
  } else if (usaId) {
    // El establecimiento debe haberla enviado a firma (renovación "Pendiente firma" o matrícula Digital pendiente).
    const enviada = String(fila.estado_renovacion ?? "").toLowerCase() === "pendiente firma" ||
      (fila.metodo_firma === "Digital" && String(fila.estado_firma ?? "").toLowerCase() === "pendiente");
    if (!enviada) {
      return fallo(req, 409, "no_enviada_a_firma", "El establecimiento aún no ha enviado esta matrícula a firma.", evento);
    }
  }

  const firmante = (suplente && rutFirmante === suplente.rut) ? suplente : (principal ?? suplente);
  const nombresFirmante = texto(payload["nombres"]);
  const apellidosFirmante = texto(payload["apellidos"]);
  const emailFirmante = texto(payload["email"]);
  const nombreCompuesto = [nombresFirmante, apellidosFirmante].filter((p) => p !== "").join(" ").trim();
  const nombreFinal = nombreCompuesto || firmante?.nombre || null;
  const correoComprobante = emailFirmante || firmante?.correo || null;

  const respuestas = {
    religion: texto(payload["religion"]) || null,
    acepta_acta: texto(payload["acepta_acta"]) || null,
    autoriza_entrevista: texto(payload["autoriza_entrevista"]) || null,
    autoriza_imagenes: texto(payload["autoriza_imagenes"]) || null,
  };

  const { error } = await supabase.from("firma_matricula").upsert({
    id_matricula: fila.id_matricula,
    simple_tramite_id: tramiteId,
    rut_alumno: fila.rut_alumno,
    rut_apoderado: firmante?.rut ?? "",
    rut_firmante: rutFirmante,
    nombre_firmante: nombreFinal,
    nombres_firmante: nombresFirmante || null,
    apellidos_firmante: apellidosFirmante || null,
    email_firmante: emailFirmante || null,
    anio_escolar: fila.anio_escolar,
    estado: "firmado",
    metodo: "clave_unica_simple",
    respuestas,
    correo_apoderado: correoComprobante,
    url_pdf_firmado: texto(payload["url_pdf_firmado"]) || null,
    fecha_firma: new Date().toISOString(),
  }, { onConflict: "simple_tramite_id" });
  if (error) return fallo(req, 500, "error_db", "No se pudo registrar la firma.", evento);

  const siNo = (v: unknown) => texto(v).toUpperCase() === "SI";
  const { error: errUpd } = await supabase
    .from("matricula")
    .update({
      estado_firma: "Firmada",
      // Columna del flujo de renovación (la que ve el funcionario en el badge de la grilla).
      estado_renovacion: "Firmada",
      metodo_firma: "clave_unica_simple",
      opcion_religion: respuestas.religion,
      acepta_compromiso: siNo(respuestas.acepta_acta),
      autoriza_entrevista: siNo(respuestas.autoriza_entrevista),
      autoriza_imagen: siNo(respuestas.autoriza_imagenes),
    })
    .eq("id_matricula", fila.id_matricula);
  if (errUpd) return fallo(req, 500, "error_db", "La firma se guardó pero no se pudo actualizar la matrícula.", evento);

  console.log(`[sync-matricula] evento=firma ok id_matricula=${fila.id_matricula}`);
  return json({
    ok: true,
    evento,
    id_matricula: fila.id_matricula,
    estado: "Firmada",
    nombre_firmante: nombreFinal,
    correo_comprobante: correoComprobante,
  }, 200, req);
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(req) });
  if (req.method !== "POST") return json({ ok: false, code: "metodo", error: "Método no permitido" }, 405, req);

  const token = req.headers.get("x-simple-token") ?? "";
  if (!SIMPLE_API_TOKEN || token !== SIMPLE_API_TOKEN) {
    console.warn("[sync-matricula] code=no_autorizado");
    return json({ ok: false, code: "no_autorizado", error: "No autorizado" }, 401, req);
  }

  const raw = await req.text();
  const payload = parseBody(raw);
  if (Object.keys(payload).length === 0) {
    return fallo(req, 400, "json_invalido", "JSON inválido", "desconocido");
  }

  const evento = texto(payload["evento"]);
  try {
    if (evento === "listar_pendientes") return await listarPendientes(payload, req);
    if (evento === "firma" || evento === "ingreso") return await procesar(evento, payload, req);
  } catch (e) {
    console.warn(`[sync-matricula] evento=${evento} code=excepcion msg=${(e as Error).message}`);
    return json({ ok: false, code: "excepcion", error: "Error interno" }, 500, req);
  }
  return fallo(req, 400, "evento_desconocido", "Evento no reconocido", evento || "vacio");
});
