export type ErrorDetails = Record<string, unknown>;

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: ErrorDetails;

  constructor(
    code: string,
    message: string,
    status: number,
    details: ErrorDetails = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export function isErrorEnvelope(body: unknown): body is {
  error: { code: string; message: string; details?: ErrorDetails };
} {
  if (typeof body !== "object" || body === null) return false;
  const err = (body as Record<string, unknown>).error;
  if (typeof err !== "object" || err === null) return false;
  const rec = err as Record<string, unknown>;
  return typeof rec.code === "string" && typeof rec.message === "string";
}

export async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body: unknown = await response.json();
    if (isErrorEnvelope(body)) {
      return new ApiError(
        body.error.code,
        body.error.message,
        response.status,
        body.error.details ?? {},
      );
    }
  } catch {
    // Non-JSON gateway or proxy error
  }
  return new ApiError(
    "UNEXPECTED_RESPONSE",
    "Respons server tidak dapat dibaca. Coba lagi beberapa saat.",
    response.status,
  );
}

export function networkError(cause?: unknown): ApiError {
  const details = cause instanceof Error ? { reason: cause.message } : {};
  return new ApiError(
    "NETWORK_ERROR",
    "Tidak dapat terhubung ke server. Periksa koneksi Anda atau tunggu server bangun.",
    0,
    details,
  );
}
