export async function checkHealth(signal: AbortSignal): Promise<boolean> {
  const response = await fetch("/health", { signal, cache: "no-store" });
  return response.ok && (await response.json()).status === "ok";
}

export const roles = { requester: "Solicitante", technician: "Técnico", admin: "Administrador" };
export type Account = {
  id: number;
  username: string;
  name: string;
  role: keyof typeof roles;
  active: boolean;
};
export type Session = { user: Account; token: string; expires: number };
export type Credentials = { access_token: string; expires_in: number };

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(status === 401 ? "Credenciais inválidas ou sessão expirada."
      : status === 403 ? "Você não tem permissão para esta ação."
      : status === 409 ? "Login já usado, último administrador ou técnico com chamado ativo."
      : status === 422 ? "Confira os campos informados." : "Serviço indisponível. Tente novamente.");
  }
}

export async function api<T>(path: string, token?: string, method = "GET", body?: object): Promise<T> {
  const response = await fetch("/api/v1/" + path, {
    method, cache: "no-store", redirect: "error",
    headers: {
      ...(token && { Authorization: "Bearer " + token }),
      ...(body && { "Content-Type": "application/json" }),
    },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new ApiError(503); });
  if (!response.ok) throw new ApiError(response.status);
  return response.json();
}
