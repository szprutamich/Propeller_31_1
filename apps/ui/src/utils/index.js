export const formatDate = (dateStr) =>
  new Date(dateStr).toLocaleDateString('en-GB', { year: 'numeric', month: 'short', day: 'numeric' });

export const capitalize = (str) =>
  str ? str.charAt(0).toUpperCase() + str.slice(1) : '';

export const truncate = (str, maxLength = 100) =>
  str && str.length > maxLength ? `${str.slice(0, maxLength)}...` : str;
