import { api, token, storage } from './api.js';

export async function myRegistration(programId) {
  if(token()) {
    try {
      const data=await api(`registrations/?mine=1&program=${programId}`);
      return data.results.find(item => item.status !== 'cancelled') || null;
    } catch { return null; }
  }
  const id=storage.get(`program-registration:${programId}`);
  if(!id) return null;
  try {
    const result=await api(`registrations/${id}/`);
    return String(result.program)===String(programId) && result.status!=='cancelled' ? result : null;
  } catch { return null; }
}
