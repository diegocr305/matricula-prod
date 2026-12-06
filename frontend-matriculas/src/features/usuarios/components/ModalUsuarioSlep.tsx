import { useState } from 'react';
import ModalBase, { CLASE_INPUT, CLASE_PRIMARIO, CLASE_SECUNDARIO } from './ModalBase';
import type { Catalogo, UsuarioSlep } from '../api';

interface ModalUsuarioSlepProps {
  catalogo: Catalogo;
  usuario: UsuarioSlep | null;
  onCrear: (d: { correo: string; nombre: string; rol: string }) => Promise<boolean>;
  onActualizar: (id: number, d: { nombre?: string; rol?: string }) => Promise<boolean>;
  onCerrar: () => void;
}

const ETIQUETA_ROL: Record<string, string> = {
  admin_slep: 'Administrador SLEP (TI)',
  UATP: 'UATP',
  Visualizador_SLEP: 'Visualizador SLEP (solo lectura)',
  Planificacion_SLEP: 'Planificación SLEP (solo lectura)',
  Admision_SLEP: 'Admisión SLEP (matricula y carga SAE en cualquier colegio)',
};

/** Alta y edición de un usuario de nivel central (solo TI). */
export default function ModalUsuarioSlep({ catalogo, usuario, onCrear, onActualizar, onCerrar }: ModalUsuarioSlepProps) {
  const editando = usuario !== null;
  const dominio = catalogo.dominio_correo || '@slepvalparaiso.cl';
  const [correo, setCorreo] = useState(usuario?.correo ?? '');
  const [nombre, setNombre] = useState(usuario?.nombre ?? '');
  const [rol, setRol] = useState(usuario?.rol ?? '');
  const [guardando, setGuardando] = useState(false);

  const valido = nombre.trim().length >= 3 && !!rol && (editando || correo.trim().toLowerCase().endsWith(dominio.toLowerCase()));

  const guardar = async () => {
    setGuardando(true);
    const ok = editando && usuario
      ? await onActualizar(usuario.id_usuario, { nombre: nombre.trim(), rol })
      : await onCrear({ correo: correo.trim().toLowerCase(), nombre: nombre.trim(), rol });
    setGuardando(false);
    if (ok) onCerrar();
  };

  return (
    <ModalBase
      titulo={editando ? 'Editar usuario SLEP' : 'Nuevo usuario SLEP'}
      onCerrar={onCerrar}
      ancho="max-w-md"
      pie={
        <>
          <button type="button" onClick={onCerrar} className={CLASE_SECUNDARIO}>Cancelar</button>
          <button type="button" onClick={guardar} disabled={!valido || guardando} className={CLASE_PRIMARIO}>
            {guardando ? 'Guardando…' : 'Guardar'}
          </button>
        </>
      }
    >
      <div>
        <label htmlFor="us-correo" className="block text-xs font-bold text-gray-600 mb-1">Correo institucional</label>
        <input id="us-correo" type="email" value={correo} disabled={editando} onChange={e => setCorreo(e.target.value)} placeholder={`nombre.apellido${dominio}`} className={CLASE_INPUT} />
      </div>
      <div>
        <label htmlFor="us-nombre" className="block text-xs font-bold text-gray-600 mb-1">Nombre completo</label>
        <input id="us-nombre" type="text" value={nombre} onChange={e => setNombre(e.target.value)} className={CLASE_INPUT} />
      </div>
      <div>
        <label htmlFor="us-rol" className="block text-xs font-bold text-gray-600 mb-1">Perfil</label>
        <select id="us-rol" value={rol} onChange={e => setRol(e.target.value)} className={CLASE_INPUT}>
          <option value="">Seleccione…</option>
          {catalogo.roles_slep.map(r => <option key={r} value={r}>{ETIQUETA_ROL[r] ?? r}</option>)}
        </select>
      </div>
    </ModalBase>
  );
}
