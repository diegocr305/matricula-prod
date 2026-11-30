import React, { useState } from 'react';
import { Copy, Check, QrCode, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { URL_FIRMA_SIMPLE } from './ModalExito';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  rutAlumno?: string;
  anioEscolar?: string | number;
  estudiante?: string;
}

// Reabre el código QR / enlace de firma de una matrícula con firma digital pendiente.
export const ModalQrFirma: React.FC<Props> = ({ isOpen, onClose, rutAlumno, anioEscolar, estudiante }) => {
  const [copiado, setCopiado] = useState(false);
  if (!isOpen) return null;

  const copiarLink = () => {
    navigator.clipboard.writeText(URL_FIRMA_SIMPLE).then(() => {
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    }).catch(() => { /* clipboard no disponible */ });
  };

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label="Firma pendiente del apoderado">
      <div className="bg-white shadow-2xl w-full max-w-md my-8">
        <div className="flex items-start justify-between bg-[#25306B] p-5 text-white">
          <div>
            <h3 className="text-lg font-bold">Firma pendiente del apoderado</h3>
            {estudiante && <p className="mt-0.5 text-sm text-blue-200">{estudiante}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="text-blue-200 hover:text-white"><X size={20} /></button>
        </div>
        <div className="space-y-4 p-6">
          <div className="border border-blue-200 bg-blue-50 p-4 text-center">
            <QrCode className="mx-auto mb-2 text-blue-600" size={24} aria-hidden="true" />
            <p className="text-sm font-bold text-blue-900">El apoderado debe firmar con su Clave Única</p>
            <p className="mt-1 text-xs text-blue-700">Pídale que escanee este código QR con su celular, o compártale el enlace. La firma es un acto personal.</p>
          </div>
          <div className="flex justify-center">
            <div className="border-2 border-gray-200 bg-white p-3">
              <QRCodeSVG value={URL_FIRMA_SIMPLE} size={180} level="M" includeMargin={false} />
            </div>
          </div>
          <div className="border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <p className="mb-1 font-bold">En el formulario de SIMPLE deberá ingresar:</p>
            <p>RUT del alumno: <span className="font-mono font-bold">{rutAlumno || '—'}</span></p>
            <p>Año escolar: <span className="font-mono font-bold">{anioEscolar || '—'}</span></p>
          </div>
          <button type="button" onClick={copiarLink} className="flex w-full items-center justify-center gap-2 bg-gray-100 py-2.5 text-xs font-bold text-gray-700 transition-colors hover:bg-gray-200">
            {copiado ? (<><Check size={16} className="text-emerald-600" /> Enlace copiado</>) : (<><Copy size={16} /> Copiar enlace de firma</>)}
          </button>
          <button type="button" onClick={onClose} className="w-full border border-gray-300 py-2.5 text-sm font-bold text-gray-700 hover:bg-gray-50">Cerrar</button>
        </div>
      </div>
    </div>
  );
};
