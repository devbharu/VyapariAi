const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 });
const plain = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

export const money = (n) => inr.format(Number(n) || 0);
export const quantity = (n) => plain.format(Number(n) || 0);

const MONEY_WORDS = /price|total|amount|revenue|balance|profit|cost|sales|expense|owed|spent/i;

export function prettyHeader(name = '') {
  const words = String(name).replace(/_/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function formatCell(value, column = '') {
  if (value === null || value === undefined || value === '') return '';
  if (typeof value === 'number') return MONEY_WORDS.test(column) ? money(value) : quantity(value);
  return String(value);
}

export const isNumeric = (value) => typeof value === 'number';

export function timeOf(ms) {
  return new Date(ms).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
}

export function dayLabel(iso) {
  const d = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso.replace(' ', 'T'));
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

export function sqlTimeLabel(text = '') {
  const d = new Date(text.replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return text;
  const today = new Date().toDateString() === d.toDateString();
  const time = d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
  return today ? `Today, ${time}` : `${d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}, ${time}`;
}
