import { useEffect, useState } from 'react';
import { API_URL } from '../../../config/api';

/** ¿Debe mostrarse el menú "Carga SIGE"? Lo decide el servidor (lista de correos de TI autorizados). */
export const usePermisoCargaSige = (): boolean => {
  const [permitido, setPermitido] = useState(false);
  useEffect(() => {
    const token = localStorage.getItem('token');
    if (!token) return;
    fetch(`${API_URL}/carga-sige/permiso`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : { permitido: false }))
      .then((j) => setPermitido(!!j.permitido))
      .catch(() => setPermitido(false));
  }, []);
  return permitido;
};
