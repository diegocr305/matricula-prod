(function($){
  // ------------------------------------------------------------------
  // Firma de Matrícula v4 - asistente de 4 pasos (campo tipo "javascript").
  // Pasos: 1 Identificación, 2 Estudiante, 3 Documentos, 4 Firma.
  // - Lista los estudiantes pendientes del apoderado (evento listar_pendientes).
  // - La firma se registra ANTES de enviar el trámite: si el servidor la rechaza,
  //   el apoderado ve el motivo y el trámite NO se cierra como firmado.
  // - Los campos reales de SIMPLE (select y radios) se completan desde esta interfaz y se ocultan.
  // Plantilla: generar_matricula_v4.mjs completa la anon key y el token (no versionar el resultado).
  // ------------------------------------------------------------------
  var URL_FN = 'https://gyhihuovussdauehmeuk.supabase.co/functions/v1/sync-matricula';
  var ANON = '__ANON__';
  var TOKEN = '__TOKEN__';
  var LOGO = 'https://tramites.slepvalparaiso.gob.cl/logos/I54yM4MknhEYp6bRqpoD.png';
  var AZUL = '#0f4c81';

  function interp(v){
    if(v === null || v === undefined){ return ''; }
    var s = String(v);
    if(s.indexOf('@' + '!') === 0 || s.indexOf('@' + '@') === 0 || s === 'null' || s === 'false'){ return ''; }
    return s;
  }
  function campo(name){
    return $('[name="' + name + '"], [name="data[' + name + ']"]');
  }
  function val(name){
    var $c = campo(name).first();
    if(!$c.length){ return ''; }
    return interp($c.val());
  }
  function esc(t){
    return String(t === null || t === undefined ? '' : t)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function formatearRut(r){
    var s = String(r || '').replace(/[.\-\s]/g, '').toUpperCase();
    if(s.length < 2){ return s; }
    var dv = s.slice(-1), cuerpo = s.slice(0, -1);
    return cuerpo.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + '-' + dv;
  }

  var TRAMITE = interp('@!tramite_id');
  var RUT = interp('@!rut');
  var NOMBRES = interp('@!nombres');
  var APELLIDOS = interp('@!apellidos');
  var EMAIL = interp('@!email');

  function identidad(){
    return {
      rut: RUT || val('rut_firmante_cu'),
      nombres: NOMBRES || val('nombres_firmante'),
      apellidos: APELLIDOS || val('apellidos_firmante'),
      email: EMAIL || val('email_firmante')
    };
  }

  var DOCS = [
    { clave: 'religion', campo: 'opcion_religion', titulo: '1. Encuesta de religión',
      texto: 'De acuerdo al Decreto 924 de Educación, la asignatura de Religión es de carácter optativo. Indique la opción religiosa para su pupilo(a). Esta declaración podrá ser modificada anualmente.',
      opciones: [['catolica', 'Católica'], ['evangelica', 'Evangélica'], ['otra', 'Otra'], ['no_opta', 'No opta']] },
    { clave: 'acta', campo: 'acepta_acta', titulo: '2. Acta de Información y Compromiso del apoderado',
      texto: 'Como apoderado(a) declaro conocer y aceptar el Reglamento Interno, el Proyecto Educativo Institucional (PEI) y el Reglamento de Evaluación del establecimiento. Me comprometo a apoyar el proceso educativo de mi pupilo(a), respetar las normas de convivencia y mantener actualizados mis datos de contacto.',
      opciones: [['SI', 'He leído y acepto el Acta'], ['NO', 'No acepto']] },
    { clave: 'entrevista', campo: 'autoriza_entrevista', titulo: '3. Autorización de entrevistas al estudiante',
      texto: 'Autorizo que profesionales del establecimiento (dupla psicosocial, orientación, convivencia escolar) puedan realizar entrevistas de apoyo a mi pupilo(a) cuando sea necesario para su bienestar y desarrollo escolar.',
      opciones: [['SI', 'Sí, autorizo'], ['NO', 'No autorizo']] },
    { clave: 'imagenes', campo: 'autoriza_imagenes', titulo: '4. Autorización de uso de imágenes y testimonios',
      texto: 'Autorizo el uso de imágenes, fotografías, videos y testimonios de mi pupilo(a) en medios institucionales del establecimiento y del SLEP Valparaíso (sitio web, redes sociales, memorias y material de difusión educativa), sin fines comerciales.',
      opciones: [['SI', 'Sí, autorizo'], ['NO', 'No autorizo']] }
  ];

  var S = {
    paso: 1, cargando: true, errorCarga: '', estabs: [], anio: '',
    estab: null, alumno: null, resp: {}, declara: false,
    enviando: false, errorFirma: '', confirmado: false
  };

  // ---------------------------------------------------------------- API
  function api(body, cb){
    var intentos = 0;
    (function go(){
      intentos += 1;
      $.ajax({
        url: URL_FN, type: 'POST', contentType: 'application/json', dataType: 'text',
        headers: { 'apikey': ANON, 'Authorization': 'Bearer ' + ANON, 'x-simple-token': TOKEN },
        data: JSON.stringify(body), timeout: 15000
      }).done(function(txt){
        var r = null; try { r = JSON.parse(txt); } catch(e) { r = null; }
        cb(null, r);
      }).fail(function(xhr){
        var st = xhr ? xhr.status : 0, r = null;
        try { r = JSON.parse(xhr.responseText); } catch(e) { r = null; }
        if((st === 0 || st >= 500) && intentos < 2){ setTimeout(go, 1500); return; }
        cb({ status: st, body: r }, null);
      });
    })();
  }

  var MENSAJES = {
    firmante_no_corresponde: 'Su RUN no corresponde al apoderado (titular o suplente) de este estudiante. Comuníquese con el establecimiento.',
    ya_firmada: 'La matrícula de este estudiante ya fue firmada.',
    no_enviada_a_firma: 'El establecimiento aún no ha enviado esta matrícula a firma. Comuníquese con el establecimiento.',
    matricula_no_activa: 'La matrícula de este estudiante no está activa. Comuníquese con el establecimiento.',
    sin_apoderado: 'El estudiante no tiene apoderado registrado. Debe completarlo el establecimiento.',
    firmante_ausente: 'No pudimos identificarlo con Clave Única. Cierre sesión e ingrese nuevamente.',
    matricula_no_encontrada: 'No encontramos la matrícula seleccionada. Vuelva al paso 2 e inténtelo nuevamente.'
  };
  function mensajeError(err){
    var b = err && err.body;
    if(b && b.code && MENSAJES[b.code]){ return MENSAJES[b.code]; }
    if(err && err.status === 0){ return 'No pudimos conectar con el servidor. Revise su conexión e intente nuevamente.'; }
    return 'No pudimos registrar su firma. Intente nuevamente; si el problema continúa escriba a informatica@slepvalparaiso.cl indicando el folio ' + TRAMITE + '.';
  }

  // ---------------------------------------------------------------- campos reales de SIMPLE
  function contenedor($el){
    var $c = $el.closest('.form-group, .control-group, .campo').first();
    return $c.length ? $c : $el;
  }
  function ocultarCamposReales(){
    var nombres = ['sel_alumno', 'opcion_religion', 'acepta_acta', 'autoriza_entrevista', 'autoriza_imagenes',
      'declara_firma', 'rut_firmante_cu', 'nombres_firmante', 'apellidos_firmante', 'email_firmante', 'firmar_enviar'];
    for(var i = 0; i < nombres.length; i += 1){
      var $f = campo(nombres[i]).first();
      if($f.length){ contenedor($f).hide(); }
    }
  }
  function marcarRadio(name, valor){
    campo(name).filter('[type="radio"]').each(function(){
      this.checked = (String(this.value) === String(valor));
    });
    campo(name).filter('[type="radio"]:checked').trigger('change');
  }
  function marcarSelect(valor, texto){
    var $s = campo('sel_alumno').filter('select').first();
    if(!$s.length){ return; }
    $s.empty().append($('<option></option>').attr('value', valor).text(texto));
    $s.val(valor).trigger('change').trigger('chosen:updated');
  }
  function sincronizarCampos(){
    if(S.alumno){
      marcarSelect(S.alumno.valor, S.alumno.valor);
    }
    for(var i = 0; i < DOCS.length; i += 1){
      if(S.resp[DOCS[i].clave]){ marcarRadio(DOCS[i].campo, S.resp[DOCS[i].clave]); }
    }
    if(S.declara){ marcarRadio('declara_firma', 'SI'); }
  }

  // ---------------------------------------------------------------- estilos
  function inyectarEstilos(){
    if(document.getElementById('mx-estilos')){ return; }
    var css = '' +
      '#mx-app{font-family:Segoe UI,Roboto,Arial,sans-serif;color:#1f2937;max-width:860px;margin:0 auto;}' +
      '#mx-app *{box-sizing:border-box;}' +
      '#mx-app .mx-head{text-align:center;padding:18px 12px 6px;}' +
      '#mx-app .mx-head img{max-width:340px;width:80%;height:auto;}' +
      '#mx-app .mx-folio{display:inline-block;margin-top:6px;padding:3px 12px;border-radius:999px;background:#eef3f8;color:' + AZUL + ';font-size:13px;font-weight:600;}' +
      '#mx-app h2.mx-titulo{font-size:22px;color:' + AZUL + ';text-align:center;margin:14px 0 6px;font-weight:700;}' +
      '#mx-app .mx-sub{text-align:center;color:#4b5563;margin:0 auto 14px;max-width:680px;line-height:1.5;}' +
      '#mx-app .mx-pasos{display:flex;gap:6px;margin:18px 0 20px;padding:0;list-style:none;}' +
      '#mx-app .mx-pasos li{flex:1;text-align:center;font-size:12px;color:#6b7280;position:relative;}' +
      '#mx-app .mx-pasos li:before{content:attr(data-n);display:flex;align-items:center;justify-content:center;width:34px;height:34px;margin:0 auto 4px;border-radius:50%;background:#e5e7eb;color:#4b5563;font-weight:700;font-size:15px;}' +
      '#mx-app .mx-pasos li.act:before{background:' + AZUL + ';color:#fff;box-shadow:0 0 0 4px #dbeafe;}' +
      '#mx-app .mx-pasos li.act{color:' + AZUL + ';font-weight:700;}' +
      '#mx-app .mx-pasos li.ok:before{content:"\\2713";background:#16a34a;color:#fff;}' +
      '#mx-app .mx-pasos li.ok{color:#15803d;}' +
      '#mx-app .mx-card{background:#fff;border:1px solid #dbe4ee;border-radius:12px;padding:18px 20px;margin-bottom:14px;box-shadow:0 1px 3px rgba(15,76,129,.06);}' +
      '#mx-app .mx-card h3{font-size:17px;margin:0 0 6px;color:' + AZUL + ';font-weight:700;}' +
      '#mx-app .mx-card p{margin:0 0 8px;line-height:1.55;}' +
      '#mx-app .mx-info{border-left:5px solid #dc2626;background:#fef2f2;}' +
      '#mx-app .mx-reco{border-left:5px solid ' + AZUL + ';background:#eff6ff;}' +
      '#mx-app ul.mx-lista{margin:6px 0 0;padding:0;list-style:none;}' +
      '#mx-app ul.mx-lista li{padding:4px 0 4px 26px;position:relative;line-height:1.5;}' +
      '#mx-app ul.mx-lista li:before{content:"\\2714";position:absolute;left:0;color:#16a34a;}' +
      '#mx-app .mx-flujo{display:flex;gap:12px;align-items:flex-start;padding:10px 0;border-top:1px solid #eef2f7;}' +
      '#mx-app .mx-flujo:first-of-type{border-top:0;}' +
      '#mx-app .mx-flujo b.n{flex:0 0 30px;height:30px;border-radius:50%;background:' + AZUL + ';color:#fff;display:flex;align-items:center;justify-content:center;font-size:14px;}' +
      '#mx-app .mx-flujo span{display:block;color:#4b5563;font-size:14px;}' +
      '#mx-app .mx-idcard{display:flex;gap:14px;align-items:center;}' +
      '#mx-app .mx-avatar{flex:0 0 52px;height:52px;border-radius:50%;background:' + AZUL + ';color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:700;}' +
      '#mx-app .mx-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;}' +
      '#mx-app button.mx-opt,#mx-app label.mx-opt{display:block;width:100%;text-align:left;background:#fff;border:2px solid #d1d5db;border-radius:10px;padding:12px 14px;cursor:pointer;font:inherit;color:#1f2937;transition:border-color .15s,background .15s;}' +
      '#mx-app button.mx-opt:hover,#mx-app label.mx-opt:hover{border-color:' + AZUL + ';background:#f8fbff;}' +
      '#mx-app .mx-opt.sel{border-color:' + AZUL + ';background:#eff6ff;box-shadow:0 0 0 3px #dbeafe;}' +
      '#mx-app .mx-opt .t{display:block;font-weight:700;}' +
      '#mx-app .mx-opt .s{display:block;font-size:13px;color:#6b7280;margin-top:2px;}' +
      '#mx-app .mx-opt .tag{display:inline-block;margin-top:6px;padding:1px 8px;border-radius:999px;background:#fef3c7;color:#92400e;font-size:12px;font-weight:600;}' +
      '#mx-app label.mx-opt input{margin-right:8px;}' +
      '#mx-app .mx-opts{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;}' +
      '#mx-app .mx-opts label.mx-opt{width:auto;flex:1 1 180px;}' +
      '#mx-app .mx-nav{display:flex;justify-content:space-between;gap:10px;margin:18px 0 8px;}' +
      '#mx-app .mx-btn{border:0;border-radius:10px;padding:12px 24px;font:inherit;font-weight:700;cursor:pointer;}' +
      '#mx-app .mx-btn.pri{background:' + AZUL + ';color:#fff;}' +
      '#mx-app .mx-btn.sec{background:#e5e7eb;color:#1f2937;}' +
      '#mx-app .mx-btn[disabled]{opacity:.45;cursor:not-allowed;}' +
      '#mx-app .mx-btn:focus-visible,#mx-app .mx-opt:focus-visible{outline:3px solid #f59e0b;outline-offset:2px;}' +
      '#mx-app .mx-msg{padding:12px 14px;border-radius:10px;margin:10px 0;line-height:1.5;}' +
      '#mx-app .mx-msg.err{background:#fef2f2;color:#991b1b;border:1px solid #fecaca;}' +
      '#mx-app .mx-msg.war{background:#fffbeb;color:#92400e;border:1px solid #fde68a;}' +
      '#mx-app .mx-msg.ok{background:#f0fdf4;color:#166534;border:1px solid #bbf7d0;}' +
      '#mx-app .mx-spin{display:inline-block;width:20px;height:20px;border:3px solid #dbeafe;border-top-color:' + AZUL + ';border-radius:50%;animation:mxg 1s linear infinite;vertical-align:middle;margin-right:8px;}' +
      '@keyframes mxg{to{transform:rotate(360deg)}}' +
      '#mx-app table.mx-res{width:100%;border-collapse:collapse;font-size:14px;}' +
      '#mx-app table.mx-res td{padding:8px 6px;border-bottom:1px solid #eef2f7;vertical-align:top;}' +
      '#mx-app table.mx-res td:first-child{color:#6b7280;width:40%;}' +
      '#mx-app .mx-pie{text-align:center;color:#6b7280;font-size:13px;margin-top:14px;}' +
      '@media(max-width:560px){#mx-app .mx-pasos li{font-size:11px;}#mx-app .mx-nav{flex-direction:column-reverse;}#mx-app .mx-btn{width:100%;}}';
    var st = document.createElement('style');
    st.id = 'mx-estilos';
    st.appendChild(document.createTextNode(css));
    document.head.appendChild(st);
  }

  // ---------------------------------------------------------------- vistas
  var ETAPAS = ['Identificación', 'Estudiante', 'Documentos', 'Firma'];

  function vistaCabecera(){
    var h = '<div class="mx-head"><img src="' + LOGO + '" alt="Servicio Local de Educación Pública Valparaíso">';
    if(TRAMITE){ h += '<br><span class="mx-folio">Folio N° ' + esc(TRAMITE) + '</span>'; }
    h += '</div>';
    h += '<ol class="mx-pasos" aria-label="Avance">';
    for(var i = 0; i < ETAPAS.length; i += 1){
      var n = i + 1, c = n < S.paso ? 'ok' : (n === S.paso ? 'act' : '');
      h += '<li class="' + c + '" data-n="' + n + '"' + (n === S.paso ? ' aria-current="step"' : '') + '>' + ETAPAS[i] + '</li>';
    }
    return h + '</ol>';
  }

  function vistaPaso1(){
    var id = identidad();
    var nombre = [id.nombres, id.apellidos].join(' ').replace(/\s+/g, ' ').trim();
    var inicial = (nombre || id.rut || '?').charAt(0).toUpperCase();
    var h = '<h2 class="mx-titulo">Firma de Matrícula</h2>' +
      '<p class="mx-sub">Este trámite le permite <b>firmar la matrícula</b> de su estudiante en el establecimiento del SLEP Valparaíso que corresponda. Su identidad se verifica con Clave Única y la firma queda registrada en el sistema de matrículas.</p>';
    h += '<div class="mx-card"><div class="mx-idcard"><div class="mx-avatar">' + esc(inicial) + '</div><div>' +
      '<h3 style="margin:0">' + esc(nombre || 'Apoderado(a)') + '</h3>' +
      '<p style="margin:0;color:#4b5563">RUN ' + esc(formatearRut(id.rut)) + ' · identificado(a) con Clave Única</p></div></div></div>';
    h += '<div class="mx-card mx-info"><h3>Información importante</h3><ul class="mx-lista">' +
      '<li>Aparecen los estudiantes con <b>matrícula ya registrada por el establecimiento</b> y pendiente de firma.</li>' +
      '<li>Puede firmar tanto estudiantes nuevos como antiguos.</li>' +
      '<li>Debe estar registrado(a) como apoderado(a) titular o suplente del estudiante.</li>' +
      '<li>Se firma <b>un estudiante por trámite</b>. Si tiene más de uno, repita el trámite.</li></ul></div>';
    h += '<div class="mx-card mx-reco"><h3>Recomendaciones</h3><ul class="mx-lista">' +
      '<li>Lea cada documento antes de elegir su opción.</li>' +
      '<li>Verifique el estudiante y el establecimiento antes de firmar.</li>' +
      '<li>Al terminar recibirá una copia en su correo.</li></ul></div>';
    h += '<div class="mx-card"><h3>¿Qué vas a completar?</h3>' +
      '<div class="mx-flujo"><b class="n">1</b><div><b>Identificación</b><span>Confirma que tus datos de Clave Única son correctos.</span></div></div>' +
      '<div class="mx-flujo"><b class="n">2</b><div><b>Estudiante</b><span>Elige el establecimiento y el estudiante pendiente de firma.</span></div></div>' +
      '<div class="mx-flujo"><b class="n">3</b><div><b>Documentos</b><span>Lee y responde religión, acta, entrevistas e imágenes.</span></div></div>' +
      '<div class="mx-flujo"><b class="n">4</b><div><b>Firma</b><span>Revisa el resumen y firma la matrícula.</span></div></div></div>';
    return h;
  }

  function vistaPaso2(){
    var h = '<h2 class="mx-titulo">Elija al estudiante</h2>';
    if(S.cargando){
      return h + '<div class="mx-card"><span class="mx-spin"></span>Buscando matrículas pendientes de firma…</div>';
    }
    if(S.errorCarga){
      return h + '<div class="mx-msg err" role="alert">' + esc(S.errorCarga) + '</div>' +
        '<button type="button" class="mx-btn pri" data-act="recargar">Reintentar</button>';
    }
    if(!S.estabs.length){
      return h + '<div class="mx-msg war" role="alert"><b>No encontramos matrículas pendientes de firma.</b><br>' +
        'Si usted esperaba ver a su estudiante, comuníquese con el establecimiento para que registre o revise su matrícula y su condición de apoderado(a).</div>';
    }
    h += '<p class="mx-sub">Estos son los establecimientos donde usted tiene matrículas pendientes de firma' + (S.anio ? ' para el año ' + esc(S.anio) : '') + '.</p>';
    h += '<div class="mx-card"><h3>Establecimiento</h3><div class="mx-grid">';
    for(var i = 0; i < S.estabs.length; i += 1){
      var e = S.estabs[i], sel = S.estab && S.estab.id_establecimiento === e.id_establecimiento;
      h += '<button type="button" class="mx-opt' + (sel ? ' sel' : '') + '" data-act="estab" data-i="' + i + '" aria-pressed="' + (sel ? 'true' : 'false') + '">' +
        '<span class="t">' + esc(e.nombre) + '</span><span class="s">' + e.alumnos.length + (e.alumnos.length === 1 ? ' estudiante pendiente' : ' estudiantes pendientes') + '</span></button>';
    }
    h += '</div></div>';
    if(S.estab){
      h += '<div class="mx-card"><h3>Estudiante</h3><div class="mx-grid">';
      for(var j = 0; j < S.estab.alumnos.length; j += 1){
        var a = S.estab.alumnos[j], sa = S.alumno && S.alumno.id === a.id_matricula;
        h += '<button type="button" class="mx-opt' + (sa ? ' sel' : '') + '" data-act="alumno" data-j="' + j + '" aria-pressed="' + (sa ? 'true' : 'false') + '">' +
          '<span class="t">' + esc(a.alumno) + '</span><span class="s">' + esc(a.curso || 'Curso por confirmar') + '</span><span class="tag">Pendiente de firma</span></button>';
      }
      h += '</div></div>';
    }
    return h;
  }

  function vistaPaso3(){
    var h = '<h2 class="mx-titulo">Lea y responda los documentos</h2>' +
      '<p class="mx-sub">Estudiante: <b>' + esc(S.alumno ? S.alumno.alumno : '') + '</b> · ' + esc(S.estab ? S.estab.nombre : '') + '</p>';
    for(var i = 0; i < DOCS.length; i += 1){
      var d = DOCS[i];
      h += '<fieldset class="mx-card" style="border:1px solid #dbe4ee"><legend style="float:none;width:auto;padding:0;margin:0 0 6px;font-size:17px;font-weight:700;color:' + AZUL + '">' + esc(d.titulo) + '</legend>' +
        '<p>' + esc(d.texto) + '</p><div class="mx-opts" role="radiogroup">';
      for(var k = 0; k < d.opciones.length; k += 1){
        var o = d.opciones[k], on = S.resp[d.clave] === o[0];
        h += '<label class="mx-opt' + (on ? ' sel' : '') + '"><input type="radio" name="mx_' + d.clave + '" value="' + esc(o[0]) + '" data-doc="' + d.clave + '"' + (on ? ' checked' : '') + '>' + esc(o[1]) + '</label>';
      }
      h += '</div>';
      if(d.clave === 'acta' && S.resp.acta === 'NO'){
        h += '<div class="mx-msg war" role="alert">Sin aceptar el Acta, el establecimiento podría no confirmar la matrícula.</div>';
      }
      h += '</fieldset>';
    }
    return h;
  }

  function etiquetaResp(d){
    var v = S.resp[d.clave];
    for(var k = 0; k < d.opciones.length; k += 1){ if(d.opciones[k][0] === v){ return d.opciones[k][1]; } }
    return '-';
  }
  function vistaPaso4(){
    var id = identidad();
    var nombre = [id.nombres, id.apellidos].join(' ').replace(/\s+/g, ' ').trim();
    var h = '<h2 class="mx-titulo">Revise y firme</h2>' +
      '<div class="mx-card"><h3>Resumen</h3><table class="mx-res"><tbody>' +
      '<tr><td>Estudiante</td><td><b>' + esc(S.alumno.alumno) + '</b></td></tr>' +
      '<tr><td>RUN del estudiante</td><td>' + esc(formatearRut(S.alumno.run) || '-') + '</td></tr>' +
      '<tr><td>Curso</td><td>' + esc(S.alumno.curso || '-') + '</td></tr>' +
      '<tr><td>Establecimiento</td><td>' + esc(S.estab.nombre) + '</td></tr>' +
      '<tr><td>Apoderado(a) que firma</td><td>' + esc(nombre || '-') + ' · ' + esc(formatearRut(id.rut)) + '</td></tr>';
    for(var i = 0; i < DOCS.length; i += 1){
      h += '<tr><td>' + esc(DOCS[i].titulo.replace(/^\d+\.\s*/, '')) + '</td><td>' + esc(etiquetaResp(DOCS[i])) + '</td></tr>';
    }
    h += '</tbody></table></div>';
    h += '<div class="mx-card"><label style="display:flex;gap:10px;align-items:flex-start;cursor:pointer"><input type="checkbox" id="mx-declara"' + (S.declara ? ' checked' : '') + ' style="margin-top:4px">' +
      '<span><b>Firmo y acepto la matrícula</b> con la información entregada.</span></label></div>';
    if(S.errorFirma){ h += '<div class="mx-msg err" role="alert">' + esc(S.errorFirma) + '</div>'; }
    if(S.enviando){ h += '<div class="mx-msg ok" role="status"><span class="mx-spin"></span>Registrando su firma…</div>'; }
    if(S.confirmado){ h += '<div class="mx-msg ok" role="status"><span class="mx-spin"></span>Firma registrada. Finalizando el trámite…</div>'; }
    return h;
  }

  function pasoValido(p){
    if(p === 2){ return !!S.alumno; }
    if(p === 3){
      for(var i = 0; i < DOCS.length; i += 1){ if(!S.resp[DOCS[i].clave]){ return false; } }
      return true;
    }
    return true;
  }

  function vistaNav(){
    if(S.confirmado){ return ''; }
    var h = '<div class="mx-nav">';
    h += S.paso > 1 ? '<button type="button" class="mx-btn sec" data-act="atras"' + (S.enviando ? ' disabled' : '') + '>Atrás</button>' : '<span></span>';
    if(S.paso < 4){
      h += '<button type="button" class="mx-btn pri" data-act="siguiente"' + (pasoValido(S.paso) ? '' : ' disabled') + '>Continuar</button>';
    } else {
      h += '<button type="button" class="mx-btn pri" data-act="firmar"' + ((S.declara && !S.enviando) ? '' : ' disabled') + '>Firmar matrícula</button>';
    }
    return h + '</div>';
  }

  function render(){
    var $app = $('#mx-app');
    if(!$app.length){ return; }
    var cuerpo = S.paso === 1 ? vistaPaso1() : (S.paso === 2 ? vistaPaso2() : (S.paso === 3 ? vistaPaso3() : vistaPaso4()));
    var pie = '<div class="mx-pie">¿Dudas o problemas? Escriba a <a href="mailto:informatica@slepvalparaiso.cl">informatica@slepvalparaiso.cl</a> indicando su folio.</div>';
    $app.html(vistaCabecera() + cuerpo + vistaNav() + pie);
    if(S.focoDoc){
      $app.find('input[data-doc="' + S.focoDoc + '"]:checked').focus();
      S.focoDoc = '';
    }
    var top = $app.offset();
    if(top && S.scrollar){ $('html, body').scrollTop(Math.max(0, top.top - 10)); }
    S.scrollar = false;
  }

  // ---------------------------------------------------------------- carga de pendientes
  function cargarPendientes(){
    S.cargando = true; S.errorCarga = ''; render();
    var id = identidad();
    if(!id.rut){
      S.cargando = false;
      S.errorCarga = 'No pudimos identificarlo con Clave Única. Cierre sesión e ingrese nuevamente.';
      render(); return;
    }
    api({ evento: 'listar_pendientes', simple_tramite_id: TRAMITE, rut_firmante: id.rut }, function(err, r){
      S.cargando = false;
      if(err || !r || !r.ok){
        S.errorCarga = 'No pudimos consultar sus matrículas pendientes. Intente nuevamente.';
      } else {
        S.estabs = r.establecimientos || [];
        S.anio = r.anio_escolar || '';
        if(S.estabs.length === 1){ S.estab = S.estabs[0]; }
        if(S.estab && S.estab.alumnos.length === 1){ seleccionarAlumno(0); }
      }
      render();
    });
  }
  function seleccionarAlumno(j){
    var a = S.estab.alumnos[j];
    S.alumno = {
      id: a.id_matricula, alumno: a.alumno, curso: a.curso, run: a.run || '',
      valor: a.alumno + ' - RUN ' + formatearRut(a.run) + ' - ' + (a.curso || 's/curso') + ' - ' + S.estab.nombre + ' - Mat. N° ' + a.id_matricula
    };
    sincronizarCampos();
  }

  // ---------------------------------------------------------------- firma
  function firmar(){
    if(S.enviando || S.confirmado){ return; }
    var id = identidad();
    if(!S.alumno || !pasoValido(3) || !S.declara){ return; }
    if(!id.rut){ S.errorFirma = MENSAJES.firmante_ausente; render(); return; }
    S.enviando = true; S.errorFirma = ''; render();
    sincronizarCampos();
    api({
      evento: 'firma', simple_tramite_id: TRAMITE, id_matricula: S.alumno.id,
      rut_firmante: id.rut, nombres: id.nombres, apellidos: id.apellidos, email: id.email,
      religion: S.resp.religion, acepta_acta: S.resp.acta,
      autoriza_entrevista: S.resp.entrevista, autoriza_imagenes: S.resp.imagenes, url_pdf_firmado: ''
    }, function(err, r){
      S.enviando = false;
      if(err || !r || !r.ok){
        S.errorFirma = mensajeError(err);
        render(); return;
      }
      S.confirmado = true; render();
      enviarTramite();
    });
  }
  function botonReal(){
    var $b = campo('firmar_enviar').first();
    if(!$b.length){ $b = $('button[type="submit"], .btn-siguiente, #btn_siguiente').first(); }
    return $b;
  }
  function enviarTramite(){
    var $b = botonReal();
    if($b.length){ $b[0].click(); }
    // Respaldo: si la página no avanza, se muestra el botón original de SIMPLE.
    setTimeout(function(){
      if($b.length){
        contenedor($b).show();
        $('#mx-app').append('<div class="mx-msg war" role="alert">Su firma ya quedó registrada. Si la página no avanza, presione el botón <b>Firmar y enviar</b> que aparece más abajo.</div>');
      }
    }, 6000);
  }

  // ---------------------------------------------------------------- eventos
  function bloquearEnvioPrematuro(e){
    if(S.confirmado){ return; }
    var t = e.target && e.target.closest ? e.target.closest('[name="firmar_enviar"], button[type="submit"], .btn-siguiente, #btn_siguiente') : null;
    if(t && !$(t).closest('#mx-app').length){
      e.preventDefault(); e.stopImmediatePropagation();
      if(S.paso === 4){ firmar(); }
    }
  }
  function enlazar(){
    document.addEventListener('click', bloquearEnvioPrematuro, true);
    document.addEventListener('submit', function(e){
      if(!S.confirmado){ e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);

    $(document).off('click.mx').on('click.mx', '#mx-app [data-act]', function(){
      var act = $(this).attr('data-act');
      if(act === 'recargar'){ cargarPendientes(); return; }
      if(act === 'estab'){
        var e = S.estabs[parseInt($(this).attr('data-i'), 10)];
        if(!S.estab || S.estab.id_establecimiento !== e.id_establecimiento){ S.estab = e; S.alumno = null; }
        if(e.alumnos.length === 1){ seleccionarAlumno(0); }
        render(); return;
      }
      if(act === 'alumno'){ seleccionarAlumno(parseInt($(this).attr('data-j'), 10)); render(); return; }
      if(act === 'siguiente' && pasoValido(S.paso)){ S.paso += 1; S.scrollar = true; sincronizarCampos(); render(); return; }
      if(act === 'atras' && S.paso > 1){ S.paso -= 1; S.errorFirma = ''; S.scrollar = true; render(); return; }
      if(act === 'firmar'){ firmar(); }
    });
    $(document).off('change.mx').on('change.mx', '#mx-app input[data-doc]', function(){
      S.resp[$(this).attr('data-doc')] = $(this).val();
      S.focoDoc = $(this).attr('data-doc');
      sincronizarCampos(); render();
    });
    $(document).off('change.mxd').on('change.mxd', '#mx-declara', function(){
      S.declara = this.checked;
      if(S.declara){ marcarRadio('declara_firma', 'SI'); }
      render();
    });
  }

  // ---------------------------------------------------------------- inicio
  function iniciar(){
    inyectarEstilos();
    ocultarCamposReales();
    setTimeout(ocultarCamposReales, 400);
    setTimeout(ocultarCamposReales, 1500);
    enlazar();
    render();
    cargarPendientes();
  }
  $(function(){ iniciar(); });
})(jQuery);
