import { normalizeDigits } from './ui.js';

export function validNationalId(input) {
  const value=normalizeDigits(input.trim());
  if(!/^[0-9]{10}$/.test(value) || new Set(value).size===1) return false;
  const remainder=[...value.slice(0,9)].reduce((sum,digit,index)=>sum+Number(digit)*(10-index),0)%11;
  return Number(value[9])===(remainder<2 ? remainder : 11-remainder);
}
