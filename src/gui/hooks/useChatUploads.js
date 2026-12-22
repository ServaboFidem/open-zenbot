import { useRef, useState } from 'react';
import { addChips, chipRefused, chipUploaded, holdLine, PICTURE_TYPES, removeChip, toBase64, uploadName } from '../chat-files.js';
import { HarnessError } from '../api';

/**
 * Manages chat composer file attachments (chips, immediate upload, removal, paste).
 */
export function useChatUploads({ api }) {
  const [chips, setChips] = useState([]);
  const chipsRef = useRef(chips);
  const fileInput = useRef(null);
  const updateChips = fn => {
    chipsRef.current = fn(chipsRef.current);
    setChips(chipsRef.current);
  };
  const fileHold = holdLine(chips);

  async function uploadChip(key, file) {
    let r;
    try {
      r = await api.upload(uploadName(file), toBase64(await file.arrayBuffer()));
    } catch (e) {
      updateChips(c => chipRefused(c, key, e instanceof HarnessError ? e.message : 'That file could not be read.'));
      return;
    }
    if (!chipsRef.current.some(c => c.key === key)) {
      api.removeUpload(r.id).catch(() => {});
      return;
    }
    updateChips(c => chipUploaded(c, key, r));
  }

  function addFiles(list) {
    const files = Array.from(list || []);
    if (!files.length) return;
    const before = chipsRef.current.length;
    updateChips(c => addChips(c, files));
    chipsRef.current.slice(before).forEach((chip, i) => {
      if (chip.state === 'uploading') uploadChip(chip.key, files[i]);
    });
  }

  function dropChip(chip) {
    updateChips(c => removeChip(c, chip.key));
    if (chip.state === 'ready') api.removeUpload(chip.id).catch(() => {});
  }

  function discardChips() {
    chipsRef.current.filter(c => c.state === 'ready').forEach(c => api.removeUpload(c.id).catch(() => {}));
    updateChips(() => []);
  }

  function pasteFiles(e) {
    const files = Array.from(e.clipboardData?.files || []).filter(f => Object.hasOwn(PICTURE_TYPES, f.type));
    if (!files.length) return;
    e.preventDefault();
    addFiles(files);
  }

  return {
    chips,
    chipsRef,
    fileInput,
    fileHold,
    updateChips,
    addFiles,
    dropChip,
    discardChips,
    pasteFiles,
  };
}
