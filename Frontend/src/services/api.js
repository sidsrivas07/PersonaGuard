export const getToken = () => sessionStorage.getItem('pg_token');
export const setToken = (token) => token ? sessionStorage.setItem('pg_token', token) : sessionStorage.removeItem('pg_token');

export async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await window.fetch(url, { ...options, headers });
  if (response.status === 401 && !url.startsWith('/api/auth/')) {
    setToken(null);
    window.dispatchEvent(new Event('pg-auth-expired'));
  }
  return response;
}
